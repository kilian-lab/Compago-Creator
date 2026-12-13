"""Live motion (Phase 33): small, calm movements that make the whole app feel alive.

Everything here follows docs/research/smooth-animation.md (rules 9 and 10) and runs on the
shared frame clock of ui/motion.py; "Weniger Bewegung" turns all of it off.

- Magnet       (off since v0.67.5: FILLS and MOVES are False) a push button could fill from
               the bottom on hover and lean towards the mouse.
- shimmer      a slow light runs around the edge of the glass card under the mouse
               (always on for the cards of the start and lock screen).
- shake        a short "no" (wrong password, empty field).

All movement is drawn, never laid out: buttons are moved, not resized.
"""

import math
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (QAbstractScrollArea, QApplication, QPushButton, QStyle, QStyleOptionButton,
                               QStylePainter, QWidget)
from shiboken6 import isValid

from . import motion, smooth_scroll, theme

FILLS = False                # v0.67.5: no fill rising in buttons either ("gar nicht füllen")
MOVES = False                # v0.67.1: buttons stay where they are (no leaning towards the mouse)
MAGNET_SHARE = 0.22          # the button moves this share of the mouse's distance from its centre …
MAGNET_MAX = (7.0, 4.0)      # … but at most this far (x, y) – desktop: small
MAGNET_FOLLOW = 0.25
SPRING_MS = 420              # back to rest, with a small overshoot (rule 9)
FILL_MS = 260
NO_MAGNET = {"railButton", "avatar",
             "titleButton", "titleNav"}   # Phase 53d: – □ × and ‹ › paint their own square hover; the
                                          # rail and the avatar have their own motion
NO_FILL = set()                           # v0.67.2: every other button charges up on hover, text
                                          # buttons and the "next task" row included

SHIMMER_ROUND_S = 6.0        # one round of the light along the edge (rule 10: ≥ 4 s)
SHIMMER_FPS = 30
SHAKE_MS = 360
SHAKE_PX = 9


def on():
    return motion.enabled()


def _spring():
    curve = motion.QEasingCurve(motion.QEasingCurve.OutBack)
    curve.setOvershoot(1.6)
    return curve


# ========================================================================= magnet
class _Fill(QWidget):
    """The colour that rises from the bottom of a button under the mouse."""

    def __init__(self, button):
        super().__init__(button)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.amount = 0.0                    # 0..1 of the height
        self.press = 0.0
        self.setGeometry(button.rect())
        self.show()

    def set_amount(self, value):
        self.amount = value
        self.update()

    def set_press(self, value):
        self.press = value
        self.update()

    def paintEvent(self, event):
        if not FILLS or (self.amount <= 0.0 and self.press <= 0.0) or self.parentWidget().objectName() in NO_FILL:
            return
        button = self.parentWidget()
        self.setGeometry(button.rect())
        h = self.height()
        radius = button.property("pill_radius") or min(h / 2, {"chip": 14, "ghostButton": 14, "iconButton": 12}.get(button.objectName(), 19))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        p.setClipPath(shape)
        top = h * (1.0 - self.amount)
        color = QColor(theme.ACCENT)
        color.setAlpha(int(34 + 30 * self.press))
        p.fillRect(QRectF(0, top, self.width(), h - top + 1), color)


class Magnet(QObject):
    """Attached to one push button on the first hover."""

    def __init__(self, button):
        super().__init__(button)
        self.button = button
        self.offset = QPointF()
        self.target = QPointF()
        self.home = None
        self.fill = _Fill(button)
        self._following = False
        self._clock = None

    # --- following (on the shared frame clock) ---------------------------------
    def _advance(self, now):
        if not isValid(self.button):
            self._stop_follow()
            return
        self.offset += (self.target - self.offset) * MAGNET_FOLLOW
        if (abs(self.offset.x() - self.target.x()) + abs(self.offset.y() - self.target.y())) < 0.05:
            self.offset = QPointF(self.target)
        self._apply()

    def _start_follow(self):
        if not self._following:
            self._following = True
            motion._frame_clock().add(self)

    def _stop_follow(self):
        if self._following:
            self._following = False
            motion._frame_clock().remove(self)

    def _apply(self):
        if self.home is None:
            return
        self.button.move(self.home + QPoint(round(self.offset.x()), round(self.offset.y())))
        if isinstance(self.button, ParallaxButton):
            self.button.update()

    # --- events ------------------------------------------------------------------
    def enter(self):
        if self.offset.isNull() or self.home is None:
            self.home = self.button.pos()
        motion.animate(self.fill, "fill", self.fill.amount, 1.0, FILL_MS, self.fill.set_amount)
        motion.animate(self, "spring", 0.0, 0.0, 1, lambda v: None)      # cancel a running spring
        if MOVES:
            self._start_follow()

    def hover(self, local):
        if self.home is None or not MOVES:
            return
        center = QPointF(self.button.width() / 2, self.button.height() / 2)
        d = (QPointF(local) - self.offset) - center
        mx, my = MAGNET_MAX
        self.target = QPointF(max(-mx, min(mx, d.x() * MAGNET_SHARE)),
                              max(-my, min(my, d.y() * MAGNET_SHARE)))

    def leave(self):
        self._stop_follow()
        self.target = QPointF()
        start = QPointF(self.offset)

        def back(k):
            self.offset = start * (1.0 - k)
            self._apply()

        def rest():
            self.offset = QPointF()
            self._apply()
            self.home = None
        motion.animate(self, "spring", 0.0, 1.0, SPRING_MS, back, _spring(), rest)
        motion.animate(self.fill, "fill", self.fill.amount, 0.0, motion.LEAVE_MS * 2, self.fill.set_amount,
                       motion.EXIT)
        motion.animate(self.fill, "press", self.fill.press, 0.0, motion.PRESS_MS, self.fill.set_press)

    def press(self, down):
        motion.animate(self.fill, "press", self.fill.press, 1.0 if down else 0.0, motion.PRESS_MS,
                       self.fill.set_press)

    def isVisible(self):                     # motion.animate needs these two on its owner
        return self.button.isVisible()


class ParallaxButton(QPushButton):
    """A magnetic button whose label travels half as far again as the button (depth)."""

    def paintEvent(self, event):
        magnet = self.__dict__.get("_magnet")
        shift = magnet.offset * 0.5 if magnet is not None else QPointF()
        if shift.isNull():
            super().paintEvent(event)
            return
        painter = QStylePainter(self)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        text, option.text = option.text, ""
        painter.drawControl(QStyle.CE_PushButton, option)
        painter.setPen(self.palette().color(QPalette.ButtonText))
        painter.drawText(QRectF(self.rect()).translated(shift), Qt.AlignCenter, text)


class _AppFilter(QObject):
    """One filter object, installed on each push button (and scroll area) separately – an
    app-wide filter would run Python for every event of every widget (measured: +1.5 ms
    per full window repaint)."""

    def eventFilter(self, obj, event):
        global _last_scroll
        kind = event.type()
        if kind == QEvent.Wheel:
            _last_scroll = time.monotonic()
            area = obj.parent()
            return isinstance(area, QAbstractScrollArea) and smooth_scroll.wheel(area, event)
        if kind in (QEvent.HoverMove, QEvent.HoverEnter, QEvent.HoverLeave,
                    QEvent.MouseButtonPress, QEvent.MouseButtonRelease) and isinstance(obj, QPushButton):
            if not (FILLS or MOVES) or obj.objectName() in NO_MAGNET or not on() or not obj.isEnabled():
                return False
            magnet = obj.__dict__.get("_magnet")
            if magnet is None:
                if kind == QEvent.HoverLeave:
                    return False
                magnet = obj.__dict__["_magnet"] = Magnet(obj)
                magnet.enter()
            if kind == QEvent.HoverEnter:
                magnet.enter()
            elif kind == QEvent.HoverMove:
                magnet.hover(event.position().toPoint())
            elif kind == QEvent.HoverLeave:
                magnet.leave()
            elif kind == QEvent.MouseButtonPress:
                magnet.press(True)
            elif kind == QEvent.MouseButtonRelease:
                magnet.press(False)
        return False


_filter = None
_last_scroll = 0.0
SCROLL_QUIET_S = 0.35


def scrolling():
    """True right after a mouse-wheel turn: the backdrop then skips its drift step, so a
    full window repaint never lands in the middle of smooth scrolling."""
    return time.monotonic() - _last_scroll < SCROLL_QUIET_S


def install(app=None):
    """The shared filter (created once)."""
    global _filter
    if _filter is None or not isValid(_filter):
        _filter = _AppFilter(app or QApplication.instance())
    return _filter


def attach_all(root):
    """Give every push button under `root` its magnet, and let scroll areas report the
    mouse wheel. Cheap and safe to call again (each widget is attached once). Called when a
    window, page, dialog or card appears or the mouse enters a card."""
    if root is None or not isValid(root):
        return
    filt = install()
    for button in root.findChildren(QPushButton) + ([root] if isinstance(root, QPushButton) else []):
        if not button.__dict__.get("_live") and button.objectName() not in NO_MAGNET:
            button.__dict__["_live"] = True
            button.setAttribute(Qt.WA_Hover)
            button.installEventFilter(filt)
    for area in root.findChildren(QAbstractScrollArea) + ([root] if isinstance(root, QAbstractScrollArea) else []):
        viewport = area.viewport()
        if not viewport.__dict__.get("_live"):
            viewport.__dict__["_live"] = True
            viewport.installEventFilter(filt)
            area.__dict__["_smooth"] = smooth_scroll.prepare(area)     # Phase 37


# ======================================================================== shimmer
class _Shimmer(QObject):
    """Repaints the shimmering cards ~30 times a second, only while there are any."""

    def __init__(self):
        super().__init__(QApplication.instance())
        self.frames = {}                       # frame -> strength 0..1
        self.timer = QTimer(self)
        self.timer.setInterval(int(1000 / SHIMMER_FPS))
        self.timer.timeout.connect(self._tick)

    def set(self, frame, strength):
        if getattr(frame, "shimmer_always", False) and frame.isVisible():
            strength = 1.0
        if strength > 0 and on():
            self.frames[frame] = strength
        else:
            self.frames.pop(frame, None)
        _update_edge(frame)
        self._sync()

    def _sync(self):
        if self.frames and not self.timer.isActive():
            self.timer.start()
        elif not self.frames and self.timer.isActive():
            self.timer.stop()

    def _tick(self):
        for frame in list(self.frames):
            if not isValid(frame):
                self.frames.pop(frame, None)
            elif frame.isVisible() and frame.window().isActiveWindow() and not frame.window().isMinimized():
                _update_edge(frame)
        self._sync()


_shimmer = None
_hovered = []                                  # glass frames under the mouse, innermost last


def _update_edge(frame):
    """Repaint only the strip along the edge (a big card's content stays untouched)."""
    rect = frame.rect()
    ring = max(4, int(getattr(frame, "_radius", 12) * 0.35) + 3 + theme.GLASS_SHADOW_PX)
    frame.update(QRegion(rect) - QRegion(rect.adjusted(ring, ring, -ring, -ring)))


def shimmer_strength(frame):
    if _shimmer is None or not isValid(_shimmer):
        return 0.0
    return _shimmer.frames.get(frame, 0.0)


def _fade_shimmer(frame, target):
    if not isValid(frame):
        return
    motion.animate(frame, "shimmer", shimmer_strength(frame), target, 300 if target else 220,
                   lambda v: shimmer().set(frame, v))


def hover_enter(frame):
    """The mouse entered a glass card: its edge starts to shimmer (only the innermost card)."""
    if not on():
        return
    attach_all(frame)                          # rows added since the page was built
    _hovered[:] = [f for f in _hovered if isValid(f) and f is not frame]
    if _hovered:
        _fade_shimmer(_hovered[-1], 0.0)
    _hovered.append(frame)
    _fade_shimmer(frame, 1.0)


def hover_leave(frame):
    was_top = bool(_hovered) and _hovered[-1] is frame
    _hovered[:] = [f for f in _hovered if isValid(f) and f is not frame]
    _fade_shimmer(frame, 0.0)
    if was_top and _hovered and _hovered[-1].underMouse():
        _fade_shimmer(_hovered[-1], 1.0)


def shimmer():
    global _shimmer
    if _shimmer is None or not isValid(_shimmer):
        _shimmer = _Shimmer()
    return _shimmer


def paint_shimmer(painter, rect, radius, strength):
    """A bright arc running around the rounded rect (time-based, one round per 6 s)."""
    if strength <= 0:
        return
    angle = (time.monotonic() / SHIMMER_ROUND_S * 360.0) % 360.0
    grad = QConicalGradient(rect.center(), -angle)
    bright = QColor(theme.ACCENT)
    clear = QColor(bright)
    clear.setAlpha(0)
    bright.setAlpha(int(190 * strength))
    grad.setColorAt(0.0, bright)
    grad.setColorAt(0.09, clear)
    grad.setColorAt(0.91, clear)
    grad.setColorAt(1.0, bright)
    painter.setPen(QPen(grad, 1.4))
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(rect.adjusted(0.7, 0.7, -0.7, -0.7), radius, radius)


# ========================================================================== shake
def shake(widget):
    """A short horizontal "no". The widget returns exactly to where it was."""
    if not on() or widget is None or not widget.isVisible():
        return
    home = widget.__dict__.get("_shake_home")
    if home is None:
        home = widget.__dict__["_shake_home"] = widget.pos()

    def step(t):
        dx = math.sin(t * math.pi * 6) * (1.0 - t) * SHAKE_PX
        widget.move(home + QPoint(round(dx), 0))

    def done():
        widget.move(home)
        widget.__dict__.pop("_shake_home", None)
    motion.animate(widget, "shake", 0.0, 1.0, SHAKE_MS, step, motion.QEasingCurve(motion.QEasingCurve.Linear),
                   done)
