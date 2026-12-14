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
- v0.66.0 (Apple-Design-Recherche P3): springs instead of fixed curves. A spring is set by its
  `duration` (how long it feels) and `bounce` (0 = no overshoot, the default; 0.15 only where a
  gesture ends). `animate` runs one whenever no other curve is asked for, and a spring that is
  sent somewhere new while it moves keeps its speed (no jerk, Apple's "interruptible").
  "Weniger Bewegung" turns movement into cross-fades: pages fade instead of gliding.
"""

import math
import re
import time

from PySide6.QtCore import QCoreApplication, QEasingCurve, QEvent, QObject, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QPixmap, QRegion
from shiboken6 import isValid
from PySide6.QtWidgets import QWidget

from . import theme

GESTURE_BOUNCE = 0.15           # only at the end of a swipe or drag
FADE_MS = 200                   # "Weniger Bewegung": a page fades in instead
STAGGER_MS = 45                 # each further card starts this much later …
MAX_STAGGER = 4                 # … but never more than this many steps (v0.65.4: was 55 × 6)
HANDOVER = 0.97                 # a part this far in is handed to the real page (< 1 px left, v0.67.13)
POINTER_HANDOVER = 0.85         # … or already this far when the pointer is on it (hover shows at once)
RISE_PX = 24


def _bezier(x1, y1, x2, y2):
    curve = QEasingCurve(QEasingCurve.BezierSpline)
    curve.addCubicBezierSegment(QPointF(x1, y1), QPointF(x2, y2), QPointF(1, 1))
    return curve


# ------------------------------------------------------------------ springs
SETTLE = 0.001                  # a spring is at rest within 0.1 % of the way


def spring_step(t, duration, bounce=0.0):
    """Where a spring that starts at rest is after `t` seconds, from 0 to 1 (SwiftUI's model:
    stiffness (2π/duration)², damping ratio 1 - bounce)."""
    if t <= 0:
        return 0.0
    omega = 2 * math.pi / duration
    zeta = 1.0 - max(0.0, min(0.9, bounce))
    if zeta >= 1.0:
        return 1.0 - (1.0 + omega * t) * math.exp(-omega * t)
    wd = omega * math.sqrt(1 - zeta * zeta)
    return 1.0 - math.exp(-zeta * omega * t) * (math.cos(wd * t) + zeta * omega / wd * math.sin(wd * t))


def settle_ms(duration_ms, bounce=0.0):
    """How long a spring that feels like `duration_ms` takes until it is really at rest."""
    zeta = 1.0 - max(0.0, min(0.9, bounce))
    omega = 2 * math.pi / (duration_ms / 1000)
    t = -math.log(SETTLE) / (zeta * omega) if zeta < 1.0 else 9.23 / omega
    return round(t * 1000)


def feel_ms(settle, bounce=0.0):
    """The other way round: the duration a spring feels like that is at rest after `settle` ms."""
    zeta = 1.0 - max(0.0, min(0.9, bounce))
    omega = (-math.log(SETTLE) / zeta if zeta < 1.0 else 9.23) / (max(1.0, settle) / 1000)
    return 2 * math.pi / omega * 1000


# Every `ms` given to animate() is the time until things are at rest. The durations below are
# what each spring FEELS like (report: hover 150–200 ms, page 300–350 ms, dialogs 350–450 ms) –
# turned into the time it needs to come to rest.
PRESS_MS, HOVER_MS, LEAVE_MS, SMALL_MS = settle_ms(90), settle_ms(180), settle_ms(200), 150
DATA_MS = settle_ms(340)        # a number or bar that changes (≈ 500 ms until it is still)
DIALOG_MS = settle_ms(400)


def spring_curve(duration_ms, bounce=0.0):
    """The spring as an easing curve over its settle time (for one-way runs that need a curve)."""
    total = settle_ms(duration_ms, bounce) / 1000
    end = spring_step(total, duration_ms / 1000, bounce)
    curve = QEasingCurve()
    curve.setCustomType(lambda p: 1.0 if p >= 1.0 else spring_step(p * total, duration_ms / 1000, bounce) / end)
    curve.spring = (duration_ms, bounce)
    return curve


PAGE_FEEL_MS = 350              # a page change feels this long (report: 300–350 ms) …
PAGE_MS = settle_ms(PAGE_FEEL_MS)   # … and is really at rest after this long
ENTER = spring_curve(PAGE_FEEL_MS)            # arriving: a spring without bounce
EXIT = QEasingCurve(QEasingCurve.InCubic)     # leaving: starts calm, then gets out of the way
NUDGE = spring_curve(300, GESTURE_BOUNCE)     # goes a hair too far and comes back
SPRING = ENTER
SPRING_MS = PAGE_MS
SCALE_FROM = 0.965              # a card grows into place from just under its size, like on iOS


def travel_ms(pixels):
    """Further = a little longer (150–300 ms)."""
    return round(min(300, 150 + abs(pixels) * 0.3))


def enabled():
    return not theme.REDUCED_MOTION


def fades_only():
    """"Weniger Bewegung": nothing moves, but a page may still fade in."""
    return theme.REDUCED_MOTION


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
            try:
                tween._advance(now)
            except RuntimeError:                 # its widget died during the frame (v0.66.0): drop it,
                self.remove(tween)               # never let an exception out of a Qt timer slot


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


def _vector(value):
    if isinstance(value, (QPoint, QPointF)):
        return [float(value.x()), float(value.y())]
    if isinstance(value, (tuple, list)):
        return [float(v) for v in value]
    return [float(value)]


def _unvector(like, values):
    if isinstance(like, QPoint):
        return QPoint(round(values[0]), round(values[1]))
    if isinstance(like, QPointF):
        return QPointF(values[0], values[1])
    if isinstance(like, (tuple, list)):
        return type(like)(values)
    return values[0]


class Spring(QObject):
    """A value that follows its target like a spring, on the shared frame clock. `go()` while it
    moves keeps where it is and how fast it goes (interruptible). Signals like Tween."""

    valueChanged = Signal(object)
    finished = Signal()

    def __init__(self, owner, start, end, ms, bounce=0.0):
        super().__init__(owner)
        self._like = end
        self._x, self._v = _vector(start), [0.0] * len(_vector(start))
        self._target = _vector(end)
        self._span = max(1e-6, max(abs(a - b) for a, b in zip(self._x, self._target)))
        self.set_feel(ms, bounce)
        self._last = self._since = None

    def set_feel(self, ms, bounce=0.0):
        """`ms`: the time until the spring is at rest (it feels about two thirds as long)."""
        self._total, self._bounce = max(1.0, ms), bounce
        self._ms = feel_ms(self._total, bounce)
        duration = self._ms / 1000
        self._k = (2 * math.pi / duration) ** 2
        self._c = 4 * math.pi * (1 - max(0.0, min(0.9, bounce))) / duration

    def duration(self):
        return round(self._total)

    def velocity(self):
        return _unvector(self._like, self._v)

    def continues_from(self, start):
        """True when `start` is where the spring is now (the caller passed the shown value)."""
        values = _vector(start)
        return len(values) == len(self._x) and all(abs(a - b) <= max(0.5, 0.02 * self._span)
                                                     if self._span > 2 else abs(a - b) <= 0.02 * max(self._span, 1.0)
                                                     for a, b in zip(values, self._x))

    def go(self, end):
        """A new target; position and speed stay."""
        self._like = end
        target = _vector(end)
        self._span = max(1e-6, max(abs(a - b) for a, b in zip(self._x, target)), self._span * 0.25)
        self._target = target
        self._since = time.perf_counter()
        if not self.is_running():
            self.start()

    def start(self):
        self._last = self._since = time.perf_counter()
        _frame_clock().add(self)

    def stop(self):
        if self._last is not None:
            self._last = None
            _frame_clock().remove(self)

    def is_running(self):
        return self._last is not None

    def _advance(self, now):
        if self._last is None:
            return
        dt, self._last = min(1.0, now - self._last), now     # follows the wall clock, like a Tween
        # small steps keep a stiff spring stable (semi-implicit Euler needs h·ω well under 2)
        steps = max(1, math.ceil(dt / min(0.004, 0.25 / math.sqrt(self._k))))
        h = dt / steps
        for _ in range(steps):
            for i, target in enumerate(self._target):
                a = -self._k * (self._x[i] - target) - self._c * self._v[i]
                self._v[i] += a * h
                self._x[i] += self._v[i] * h
        rest = all(abs(x - t) <= SETTLE * self._span and abs(v) * (self._ms / 1000) <= SETTLE * 4 * self._span
                   for x, t, v in zip(self._x, self._target, self._v))
        rest = rest or (now - self._since) * 1000 > 2 * self._total     # never runs on and on
        if rest:
            self._x, self._v = list(self._target), [0.0] * len(self._target)
            self.valueChanged.emit(self._like)
            self.stop()
            self.finished.emit()
            return
        self.valueChanged.emit(_unvector(self._like, self._x))


def _is_spring(curve):
    return curve is None or hasattr(curve, "spring") or curve is ENTER or curve is NUDGE


def animate(owner, name, start, end, ms, on_value, curve=ENTER, on_done=None, bounce=None, force=False):
    """Animate start → end. Without another curve this is a spring that feels `ms` long; when one
    with the same `name` still runs it is sent to the new end and keeps its speed. A curve
    (EXIT, Linear …) runs a fixed tween instead, which a new one replaces.
    Without motion the end value is set at once."""
    running = owner.__dict__.setdefault("_animations", {})
    old = running.get(name)
    if (old is not None and isValid(old) and isinstance(old, Spring) and old.is_running() and _is_spring(curve)
            and enabled() and owner.isVisible() and old.continues_from(start)):
        old.valueChanged.disconnect()
        old.finished.disconnect()
        old.valueChanged.connect(on_value)
        old.set_feel(ms / theme.MOTION_SPEED, old._bounce if bounce is None else bounce)
        _when_done(owner, name, old, on_done)
        old.go(end)
        return old
    running.pop(name, None)
    if old is not None:
        old.stop()
        old.deleteLater()
    if not (enabled() or force) or not owner.isVisible() or start == end:
        on_value(end)
        if on_done:
            on_done()
        return None
    on_value(start)                          # otherwise the end state flashes for one frame
    if _is_spring(curve):
        if bounce is None:
            bounce = curve.spring[1] if hasattr(curve, "spring") and curve is not ENTER else 0.0
        anim = Spring(owner, start, end, ms / theme.MOTION_SPEED, bounce)
    else:
        anim = Tween(owner, start, end, ms / theme.MOTION_SPEED, curve)
    anim.valueChanged.connect(on_value)
    _when_done(owner, name, anim, on_done)
    running[name] = anim
    anim.start()
    return anim


def _when_done(owner, name, anim, on_done):
    running = owner.__dict__.setdefault("_animations", {})

    def finished():
        if running.get(name) is anim:
            del running[name]
            anim.deleteLater()
        if on_done:
            on_done()
    anim.finished.connect(finished)


class _Cover(QWidget):
    """Opaque sheet over a page: the scene, and the page's picture gliding in."""

    def __init__(self, target, backdrop, fade=False):
        super().__init__(target.parentWidget())
        self.fade = fade                       # "Weniger Bewegung": one cross-fade, nothing moves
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
        self.total = FADE_MS if fade else PAGE_MS + steps * STAGGER_MS
        self.handed, self.ended = set(), False             # steps the real page shows again
        QGuiApplication.instance().installEventFilter(self)  # a click, key or scroll ends the glide
        linear = QEasingCurve(QEasingCurve.Linear)           # the clock; every part has its own curve
        animate(self, "reveal", 0.0, 1.0, self.total, self._step, linear, self._end, force=fade)

    def _split(self):
        """Parts of the picture: everything that is not a card first, then card by card."""
        from .glass import GlassFrame
        whole = QRegion(self.target.rect())
        if self.fade:
            self.parts = [(whole, 0)]
            return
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
        if self.fade:
            return min(1.0, max(0.0, self.progress))
        t = (self.progress * self.total - step * STAGGER_MS) / PAGE_MS
        return ENTER.valueForProgress(min(1.0, max(0.0, t)))

    def _raw(self, step):
        return (self.progress * self.total - step * STAGGER_MS) / PAGE_MS

    def _step(self, value):
        self.progress = value
        arrived = {step for _, step in self.parts if self.part_progress(step) >= HANDOVER} | self.handed
        self._hand_over(arrived)
        if not self.ended:
            self.update()

    def _hand_over(self, arrived):
        """Let the real page show through where `arrived` parts are; all arrived: the cover goes."""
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

    def _pointer_on(self, global_pos):
        """The pointer is on a part that has nearly arrived: hand it over now, so its hover shows."""
        if self.fade:
            return
        pos = self.mapFromGlobal(global_pos)
        for region, step in self.parts:
            if step not in self.handed and region.contains(pos) and self.part_progress(step) >= POINTER_HANDOVER:
                self._hand_over(self.handed | {step})
                return

    def eventFilter(self, obj, event):
        try:
            kind = event.type()                    # look at the type first: other events may come
            if self.ended or (kind not in self._INPUT and kind != QEvent.MouseMove):   # from widgets
                return False                                                         # being destroyed
            if not isinstance(obj, QWidget) or obj.window() is not self.window():
                return False
            if kind in self._INPUT:
                self._end()                        # the user acts: show the real page now
            elif event.type() == QEvent.MouseMove:
                self._pointer_on(event.globalPosition().toPoint())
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
            shift = 0 if self.fade else RISE_PX * theme.MOTION_AMOUNT * (1 - done)
            p.save()
            p.setOpacity(done if self.fade else min(1.0, done * 1.4))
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

        def step(r):
            self._shown = r
            self.rect_now = QRect(round(r[0]), round(r[1]), round(r[2]), round(r[3]))
            self.update()
        shown = getattr(self, "_shown", None)
        if shown is None or QRect(*(round(v) for v in shown)) != start:
            shown = (start.x(), start.y(), start.width(), start.height())
        # a spring on the rectangle itself: a second click while it slides keeps its speed
        animate(self, "slide", shown, (end.x(), end.y(), end.width(), end.height()), SPRING_MS, step)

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
    fade = fades_only()
    if (not enabled() and not fade) or backdrop is None or not widget.isVisible() or widget.width() < 2 \
            or widget.height() < 2:
        return None
    parent = widget.parentWidget()
    for old in parent.findChildren(_Cover, "motionCover", Qt.FindDirectChildrenOnly):
        old._end()
    if widget.layout() is not None:
        widget.layout().activate()
    # v0.67.11: a page shown for the first time still has its inner layouts (scroll areas, grids)
    # waiting in the event queue. Without them every card sits at 0,0 and the picture below
    # paints all of them on top of each other – 150 project cards took 0.2 s. Settle them first.
    QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest)
    return _Cover(widget, backdrop, fade=fade)


_NUMBER = re.compile(r"\d[\d.,]*")


def count_to(label, text):
    """v0.65.6: show `text`; its first whole number counts from the one shown before, like Apple's
    numeric text transition. Decimals, hidden labels and "Bewegung: aus" just set the text."""
    if not label.property("tabular"):
        theme.tabular(label)              # v0.66.0 (P6): figures of equal width, nothing jitters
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
        if not isValid(label):
            return
        label.__dict__["_count_shown"] = value
        n = int(round(value))
        label.setText(head + (f"{n:,}".replace(",", sep) if sep else str(n)) + tail)

    running = label.__dict__.get("_animations", {}).get("count")
    start = label.__dict__.get("_count_shown", float(before)) if running is not None else float(before)
    # v0.66.0: a spring – a new number while it still counts keeps the counting speed
    animate(label, "count", float(start), float(target), DATA_MS, show, ENTER, lambda: label.setText(text))
