"""Smooth scrolling everywhere (Phase 37, user wish: "das Scrollen ist irgendwie doof").

Qt jumps a whole wheel step (3 lines) at once. Here a wheel step only moves a *target*;
the scroll bar glides towards it on the shared frame clock (monitor refresh rate,
ui/motion.py). Several quick steps add up to one longer, faster glide, like a browser.

How it is wired: live.attach_all() installs its filter on every scroll area's viewport;
the filter hands wheel events to `wheel()`. Left native (Qt's own behaviour):
- "Weniger Bewegung" (theme.REDUCED_MOTION),
- Ctrl + wheel (zoom) and views with their own wheel handling (the graph canvas zooms),
- QPlainTextEdit: its scroll bar counts lines, not pixels – gliding would jump anyway,
- touchpads that already send pixel deltas (they scroll smoothly by themselves).
At the end of a list the step is passed on, so an inner list scrolls the page around it.
"""

import math
import time

from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QAbstractItemView, QApplication, QGraphicsView, QPlainTextEdit
from shiboken6 import isValid

from . import motion, theme

GLIDE_TAU_S = 0.075        # how fast the bar catches up (63 % after 75 ms, done in ~250 ms)
STEP_PX = 100              # pixels per wheel notch (Qt: 3 lines ≈ 60 px – felt too short)
MAX_AHEAD_PX = 1600        # the target never runs further ahead than this
NATIVE = (QGraphicsView, QPlainTextEdit)


def prepare(area):
    """Called once per scroll area. False = leave this one native."""
    if isinstance(area, NATIVE) or getattr(area, "native_wheel", False):
        return False
    if isinstance(area, QAbstractItemView):            # item steps → pixels, else it jumps per row
        area.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        area.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        area.verticalScrollBar().setSingleStep(20)
    return True


class Glide(QObject):
    """Moves one scroll bar towards its target, frame by frame (on motion's frame clock)."""

    def __init__(self, bar):
        super().__init__(bar)
        self.bar = bar
        self.pos = float(bar.value())
        self.target = self.pos
        self._last = None
        bar.valueChanged.connect(self._outside_change)

    def _outside_change(self, value):
        # dragged, keyboard, scrollTo(), new range: follow it instead of fighting it
        if value != round(self.pos):
            self.stop()
            self.pos = self.target = float(value)

    def add(self, pixels):
        bar = self.bar
        if self._last is None:                          # not gliding: start from where it is
            self.pos = self.target = float(bar.value())
        base = self.target
        self.target = max(bar.minimum(), min(bar.maximum(), base + pixels))
        self.target = max(self.pos - MAX_AHEAD_PX, min(self.pos + MAX_AHEAD_PX, self.target))
        if abs(self.target - self.pos) < 0.5:
            return False                                # nothing to scroll (at the end)
        if self._last is None:
            self._last = time.perf_counter()
            motion._frame_clock().add(self)
        return True

    def stop(self):
        if self._last is not None:
            self._last = None
            motion._frame_clock().remove(self)

    def _advance(self, now):
        if self._last is None or not isValid(self.bar):
            self.stop()
            return
        dt = min(0.05, max(0.0, now - self._last))      # a stalled frame doesn't jump
        self._last = now
        self.pos += (self.target - self.pos) * (1.0 - math.exp(-dt / GLIDE_TAU_S))
        if abs(self.target - self.pos) < 0.5:
            self.pos = self.target
        self.bar.setValue(round(self.pos))
        if self.pos == self.target:
            self.stop()


def _glide(bar):
    glide = bar.__dict__.get("_glide")
    if glide is None or not isValid(glide):
        glide = bar.__dict__["_glide"] = Glide(bar)
    return glide


def wheel(area, event):
    """Handle a wheel event on `area`'s viewport. True = done (eaten), False = Qt's turn."""
    if theme.REDUCED_MOTION or not area.__dict__.get("_smooth"):
        return False
    if event.modifiers() & Qt.ControlModifier:
        return False
    if not event.pixelDelta().isNull() and event.phase() != Qt.NoScrollPhase:
        return False                                    # precise touchpad: already smooth
    angle = event.angleDelta()
    horizontal = abs(angle.x()) > abs(angle.y()) or bool(event.modifiers() & Qt.ShiftModifier)
    notches = (angle.x() or angle.y()) if horizontal else angle.y()
    if event.inverted():
        notches = -notches
    if not notches:
        return False
    bar = area.horizontalScrollBar() if horizontal else area.verticalScrollBar()
    if bar is None or bar.maximum() <= bar.minimum():
        return False                                    # nothing to scroll: the parent may
    lines = max(1, QApplication.wheelScrollLines())
    pixels = -notches / 120.0 * STEP_PX * lines / 3
    return _glide(bar).add(pixels)                      # at the end: False → passed on
