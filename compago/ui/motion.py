"""Animations, kept cheap. The rules (durations, curves, stagger) come from
docs/research/smooth-animation.md.
 "Weniger Bewegung" (Darstellung) turns all of them off.

- `animate` runs a value from a to b and belongs to its widget (it dies with it).
- Every animation is driven by ONE frame clock at the monitor's refresh rate. Qt's own
  animation timer is fixed at 16 ms (~60 fps), which looks choppy on a 100/144 Hz screen.
- `reveal` lets a whole page glide in. The page is drawn ONCE into a picture; only that
  picture moves, on an opaque cover. Fading the real page would redraw every glass panel
  on every frame – that is what made such effects stutter.
- v0.65.4 (Kilian: buttons only react after ~1 s on a new page): the cover hands every part
  back to the real page the moment it has arrived (no visible step left), so hover and press
  work there at once; a click, key or scroll ends the whole glide at once.
"""

import math
import re
import time

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap, QRegion
from shiboken6 import isValid
from PySide6.QtWidgets import QWidget

from . import theme

PRESS_MS, HOVER_MS, LEAVE_MS, SMALL_MS, DATA_MS = 70, 110, 140, 150, 500
PAGE_MS = 420                   # one part of a page (v0.64.4, Kilian: "langsamer wie bei Apple")
STAGGER_MS = 45                 # each further card starts this much later …
MAX_STAGGER = 4                 # … but never more than this many steps (v0.65.4: was 55 × 6)
HANDOVER = 0.985                # a part this far in is handed to the real page (< 0.5 px and 1.5 % left)
RISE_PX = 24


def _bezier(x1, y1, x2, y2):
    curve = QEasingCurve(QEasingCurve.BezierSpline)
    curve.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1, 1))
    return curve


ENTER = _bezier(0.16, 1.0, 0.3, 1.0)          # steep start, long glide
EXIT = QEasingCurve(QEasingCurve.InCubic)     # starts calm, then gets out of the way
NUDGE = QEasingCurve(QEasingCurve.OutBack)    # goes a hair too far and comes back
NUDGE.setOvershoot(0.7)


def _spring(t):
    """A damped spring like SwiftUI's default (v0.65.3, Kilian: "mehr Apple Motion"): it settles with
    about 3 % overshoot instead of stopping dead. Damping ratio ~0.75, starts with no speed."""
    if t >= 1.0:
        return 1.0
    return 1.0 - math.exp(-9.0 * t) * (math.cos(8.0 * t) + 9.0 / 8.0 * math.sin(8.0 * t))


SPRING = QEasingCurve(QEasingCurve.Custom)
SPRING.setCustomType(_spring)
SPRING_MS = 520
SCALE_FROM = 0.965              # a card grows into place from just under its size, like on iOS


def travel_ms(pixels):
    """Further = a little longer (150–300 ms)."""
    return round(min(300, 150 + abs(pixels) * 0.3))


def enabled():
    return not theme.REDUCED_MOTION


# ------------------------------------------------------------------ frame clock
def refresh_hz():
    """The primary monitor's refresh rate (60 when unknown), kept between 30 and 240."""
    screen = QGuiApplication.primaryScreen()
    hz = screen.refreshRate() if screen is not None else 60.0
    return min(240.0, max(30.0, hz or 60.0))


class _Clock(QObject):
    """One precise timer for all running tweens; it only runs while one is running."""

    def __init__(self):
        super().__init__(QGuiApplication.instance())
        self.tweens = []
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)

    def add(self, tween):
        if tween not in self.tweens:
            self.tweens.append(tween)
        if not self.timer.isActive():
            self.timer.setInterval(max(1, round(1000 / refresh_hz())))
            self.timer.start()

    def remove(self, tween):
        if tween in self.tweens:
            self.tweens.remove(tween)
        if not self.tweens:
            self.timer.stop()

    def _tick(self):
        now = time.perf_counter()
        for tween in list(self.tweens):
            if not isValid(tween):               # its widget is gone
                self.remove(tween)
                continue
            tween._advance(now)


_clock = None


def _frame_clock():
    global _clock
    if _clock is None or not isValid(_clock):
        _clock = _Clock()
    return _clock


def busy():
    """True while any animation runs (the backdrop then waits with its next drift step,
    so a page transition is never interrupted by a full window repaint)."""
    return _clock is not None and isValid(_clock) and bool(_clock.tweens)


def _mix(a, b, k):
    if isinstance(a, QPoint):
        return QPoint(round(a.x() + (b.x() - a.x()) * k), round(a.y() + (b.y() - a.y()) * k))
    if isinstance(a, QPointF):
        return QPointF(a.x() + (b.x() - a.x()) * k, a.y() + (b.y() - a.y()) * k)
    return a + (b - a) * k


class Tween(QObject):
    """start → end over `ms` with an easing curve, on the shared frame clock.
    Signals like QVariantAnimation: valueChanged(value), finished()."""

    valueChanged = Signal(object)
    finished = Signal()

    def __init__(self, owner, start, end, ms, curve=None):
        super().__init__(owner)
        self._start, self._end = start, end
        self._ms = max(1, round(ms))
        self._curve = QEasingCurve(curve) if curve is not None else QEasingCurve(QEasingCurve.Linear)
        self._t0 = None

    def duration(self):
        return self._ms

    def start(self):
        self._t0 = time.perf_counter()
        _frame_clock().add(self)

    def stop(self):
        if self._t0 is not None:
            self._t0 = None
            _frame_clock().remove(self)

    def is_running(self):
        return self._t0 is not None

    def _advance(self, now):
        if self._t0 is None:
            return
        p = min(1.0, (now - self._t0) * 1000 / self._ms)
        self.valueChanged.emit(_mix(self._start, self._end, self._curve.valueForProgress(p)))
        if p >= 1.0:
            self.stop()
            self.finished.emit()


def animate(owner, name, start, end, ms, on_value, curve=ENTER, on_done=None):
    """Animate start → end. A running animation with the same `name` on the owner is replaced.
    Without motion the end value is set at once."""
    running = owner.__dict__.setdefault("_animations", {})
    old = running.pop(name, None)
    if old is not None:
        old.stop()
        old.deleteLater()
    if not enabled() or not owner.isVisible() or start == end:
        on_value(end)
        if on_done:
            on_done()
        return None
    on_value(start)                          # otherwise the end state flashes for one frame
    anim = Tween(owner, start, end, ms / theme.MOTION_SPEED, curve)
    anim.valueChanged.connect(on_value)

    def finished():
        if running.get(name) is anim:
            del running[name]
        anim.deleteLater()
        if on_done:
            on_done()
    anim.finished.connect(finished)
    running[name] = anim
    anim.start()
    return anim


class _Cover(QWidget):
    """Opaque sheet over a page: the scene, and the page's picture gliding in."""

    def __init__(self, target, backdrop):
        super().__init__(target.parentWidget())
        self.setObjectName("motionCover")
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.target, self.backdrop, self.progress = target, backdrop, 0.0
        dpr = target.devicePixelRatioF()
        self.picture = QPixmap(target.size() * dpr)
        self.picture.setDevicePixelRatio(dpr)
        self.picture.fill(Qt.transparent)
        # Qt draws a widget with a graphics effect at twice its offset in render(): off meanwhile
        effects = [w.graphicsEffect() for w in target.findChildren(QWidget)
                   if w.graphicsEffect() is not None and w.graphicsEffect().isEnabled()]
        for effect in effects:
            effect.setEnabled(False)
        target.render(self.picture, QPoint(), QRegion(), QWidget.DrawChildren)
        for effect in effects:
            effect.setEnabled(True)
        self._split()
        self.setGeometry(target.geometry())
        self.show()
        self.raise_()
        steps = max(step for _, step in self.parts)
        self.total = PAGE_MS + steps * STAGGER_MS
        self.handed, self.ended = set(), False             # steps the real page shows again
        QGuiApplication.instance().installEventFilter(self)  # a click, key or scroll ends the glide
        linear = QEasingCurve(QEasingCurve.Linear)           # the clock; every part has its own curve
        animate(self, "reveal", 0.0, 1.0, self.total, self._step, linear, self._end)

    def _split(self):
        """Parts of the picture: everything that is not a card first, then card by card."""
        from .glass import GlassFrame
        whole = QRegion(self.target.rect())
        cards = []
        frames = self.target.findChildren(GlassFrame)
        frames.sort(key=lambda f: f.graphicsEffect() is None)       # floating cards stay in one piece
        for frame in frames:
            if not frame.isVisibleTo(self.target):
                continue
            box = QRect(frame.mapTo(self.target, QPoint(0, 0)), frame.size()).intersected(self.target.rect())
            if box.isEmpty() or any(box.intersects(c) for c in cards):      # nested or overlapping: one part
                continue
            cards.append(box)
        cards.sort(key=lambda r: (r.y() // 40, r.x()))
        self.parts = []
        for i, box in enumerate(cards):
            whole -= QRegion(box)
            self.parts.append((QRegion(box), min(i + 1, MAX_STAGGER)))
        self.parts.insert(0, (whole, 0))

    def part_progress(self, step):
        """0..1 of one part at the current moment (it starts `step` × STAGGER_MS later)."""
        t = (self.progress * self.total - step * STAGGER_MS) / PAGE_MS
        return ENTER.valueForProgress(min(1.0, max(0.0, t)))

    def _raw(self, step):
        return (self.progress * self.total - step * STAGGER_MS) / PAGE_MS

    def _step(self, value):
        self.progress = value
        arrived = {step for _, step in self.parts if self.part_progress(step) >= HANDOVER}
        if arrived != self.handed:
            self.handed = arrived
            waiting = QRegion()
            for region, step in self.parts:
                if step not in arrived:
                    waiting += region
            if waiting.isEmpty():                  # everything arrived: the page is fully live
                self._end()
                return
            self.setMask(waiting)                  # arrived parts: the real page shows through
        self.update()

    def eventFilter(self, obj, event):
        try:
            if (not self.ended and event.type() in self._INPUT and isinstance(obj, QWidget)
                    and obj.window() is self.window()):
                self._end()                        # the user acts: show the real page now
        except RuntimeError:                       # never let an exception out of a Qt override
            pass
        return False

    _INPUT = (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.Wheel, QEvent.KeyPress)

    def _end(self):
        if self.ended:
            return
        self.ended = True
        app = QGuiApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        anim = self.__dict__.get("_animations", {}).pop("reveal", None)
        if anim is not None and isValid(anim):
            anim.stop()                            # off the frame clock at once (busy() is False)
            anim.deleteLater()
        self.hide()
        self.deleteLater()

    def paintEvent(self, event):
        p = QPainter(self)
        offset = self.mapTo(self.backdrop, QPoint(0, 0))
        area = QRect(offset, self.size())
        p.drawPixmap(self.rect(), self.backdrop.still(), area)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        for region, step in self.parts:
            done = self.part_progress(step)
            if done <= 0.0 or step in self.handed:
                continue
            shift = RISE_PX * theme.MOTION_AMOUNT * (1 - done)
            p.save()
            p.setOpacity(min(1.0, done * 1.4))
            if step:                                        # a card: rise and grow from its centre
                springy = SPRING.valueForProgress(min(1.0, max(0.0, self._raw(step))))
                scale = SCALE_FROM + (1 - SCALE_FROM) * springy
                c = region.boundingRect().center()
                p.translate(c.x(), c.y() + shift)
                p.scale(scale, scale)
                p.translate(-c.x(), -c.y())
            else:
                p.translate(0, shift)
            p.setClipRegion(region)
            p.drawPixmap(QPointF(0, 0), self.picture)
            p.restore()


class Glider(QWidget):
    """The lit pill of a segmented control that slides to the chosen button (like a UISegmentedControl)
    instead of jumping. It sits under the buttons; their own checked look is turned off."""

    def __init__(self, buttons, radius):
        parent = buttons[0].parentWidget()
        super().__init__(parent)
        self.setObjectName("glider")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.buttons, self.radius = buttons, radius
        self.rect_now = None
        for b in buttons:
            b.setProperty("glide", True)
            b.style().unpolish(b)
            b.style().polish(b)
            b.toggled.connect(lambda on, b=b: on and self.go(b))
            b.installEventFilter(self)
        self.lower()
        self.show()
        QTimer.singleShot(0, lambda: self.go(None, jump=True))

    def target(self):
        self.buttons = [b for b in self.buttons if isValid(b)]       # a refilled row deletes its buttons
        b = next((b for b in self.buttons if b.isChecked() and b.isVisible()), None)
        return QRect(b.geometry()) if b is not None else None

    def eventFilter(self, obj, event):
        if event.type() in (event.Type.Move, event.Type.Resize, event.Type.Show, event.Type.Hide):
            QTimer.singleShot(0, lambda: self.go(None, jump=True))
        return False

    def go(self, _button, jump=False):
        if not isValid(self):
            return
        end = self.target()
        if end is None:
            self.rect_now = None
            self.update()
            return
        self.setGeometry(self.parentWidget().rect())
        self.lower()
        start = self.rect_now
        if jump or start is None or not enabled():
            self.rect_now = end
            self.update()
            return

        def step(k):
            self.rect_now = QRect(round(start.x() + (end.x() - start.x()) * k),
                                  round(start.y() + (end.y() - start.y()) * k),
                                  round(start.width() + (end.width() - start.width()) * k),
                                  round(start.height() + (end.height() - start.height()) * k))
            self.update()
        animate(self, "slide", 0.0, 1.0, SPRING_MS, step, SPRING)

    def paintEvent(self, event):
        if self.rect_now is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect_now).adjusted(0.5, 0.5, -0.5, -0.5)
        radius = min(self.radius, r.height() / 2)
        fill = QColor(theme.ACCENT_HEX)
        fill.setAlpha(46)
        line = QColor(theme.ACCENT_HEX)
        line.setAlpha(200)
        p.setBrush(fill)
        p.setPen(QPen(line, 1))
        p.drawRoundedRect(r, radius, radius)


def glide_groups(page):
    """Give every exclusive group of chips (or settings sections) on `page` a sliding pill."""
    from PySide6.QtWidgets import QButtonGroup
    for group in page.findChildren(QButtonGroup):
        buttons = [b for b in group.buttons() if b.objectName() in ("chip", "settingsNav")]
        if (len(buttons) < 2 or not group.exclusive() or getattr(group, "_glider", None) is not None
                or len({b.parentWidget() for b in buttons}) != 1):
            continue
        group._glider = Glider(buttons, 14)


def reveal(widget):
    """Let `widget` (already in place and laid out) glide in. Does nothing without motion."""
    from .glass import find_backdrop
    backdrop = find_backdrop(widget)
    if not enabled() or backdrop is None or not widget.isVisible() or widget.width() < 2 or widget.height() < 2:
        return None
    parent = widget.parentWidget()
    for old in parent.findChildren(_Cover, "motionCover", Qt.FindDirectChildrenOnly):
        old._end()
    if widget.layout() is not None:
        widget.layout().activate()
    return _Cover(widget, backdrop)


_NUMBER = re.compile(r"\d[\d.,]*")


def count_to(label, text):
    """v0.65.6: show `text`; its first whole number counts from the one shown before, like Apple's
    numeric text transition. Decimals, hidden labels and "Bewegung: aus" just set the text."""
    found = _NUMBER.search(text)
    groups = re.split(r"[.,]", found.group()) if found else []
    whole = found and all(len(g) == 3 for g in groups[1:])          # 1.234 or 1,234 – not 1,5
    if not whole or not label.isVisible() or theme.MOTION_AMOUNT <= 0:
        label.setProperty("countValue", int("".join(groups)) if whole else None)
        label.setText(text)
        return
    target = int("".join(groups))
    before = label.property("countValue")
    label.setProperty("countValue", target)
    if before is None or before == target:
        before = 0 if before is None else before
        if before == target:
            label.setText(text)
            return
    sep = "." if "." in found.group() else ("," if "," in found.group() else "")
    head, tail = text[:found.start()], text[found.end():]

    def show(value):
        n = int(round(value))
        label.setText(head + (f"{n:,}".replace(",", sep) if sep else str(n)) + tail)

    animate(label, "count", float(before), float(target), DATA_MS, show, ENTER, lambda: label.setText(text))
