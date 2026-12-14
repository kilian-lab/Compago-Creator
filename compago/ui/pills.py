"""Phase 53b (developer: "the buttons needs to be rounded"): every button as a real pill.

Qt stylesheets cannot say "half the height", and a radius larger than half the height makes
Qt draw NO rounding at all. So each button gets its own small rule with exactly
height / 2 (× "Ecken der Knöpfe"), renewed when its height changes or the look changes.
Tiles and list rows keep their own corners (see KEEP).
"""

import weakref

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QPushButton

from . import theme

KEEP = {"linkRow", "launcher", "newWorkspace", "colorDot", "avatar"}   # tiles, rows, already round
MAX_HEIGHT = 64                        # taller ones are tiles, not buttons
_BUTTONS = weakref.WeakSet()


def radius_for(button):
    """The pill radius for this button now, or None to leave it alone."""
    if button.objectName() in KEEP or button.height() > MAX_HEIGHT or button.height() < 8:
        return None
    if theme.ROUND < 1.0:                  # the user wants sharper corners: no pills
        return None
    return max(2, int(button.height() / 2 * theme.opt("button_radius")))


def _apply(button):
    r = radius_for(button)
    if r == button.property("pill_radius"):
        return
    button.setProperty("pill_radius", r)
    button.setStyleSheet("" if r is None else f"QPushButton {{ border-radius: {r}px; }}")


class _Filter(QObject):
    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Resize, QEvent.Show):
            _apply(obj)
        return False


_FILTER = None


def make_pill(button):
    """Called for every button the app makes (widgets.common.button)."""
    global _FILTER
    if not isinstance(button, QPushButton) or button in _BUTTONS:
        return button
    if _FILTER is None:
        _FILTER = _Filter()
    button.installEventFilter(_FILTER)
    _BUTTONS.add(button)
    return button


def refresh_all():
    """The look changed (Darstellung): renew every pill."""
    for button in list(_BUTTONS):
        try:
            button.setProperty("pill_radius", -1)
            _apply(button)
        except RuntimeError:               # already deleted on the C++ side
            pass


def apply_within(widget):
    """Give the buttons inside `widget` their pill now (a page built ahead while hidden): their
    first show then finds nothing to restyle – a restyle is a slow setStyleSheet each."""
    for button in widget.findChildren(QPushButton):
        if button in _BUTTONS:
            try:
                _apply(button)
            except RuntimeError:
                pass
