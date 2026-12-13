"""v0.67.5: the narrow sidebar opens over the page while the mouse is on it."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.features import FEATURES                                # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from compago.ui.rail import WIDE_WIDTH, Rail                         # noqa: E402

app = application()


class RailPeekTest(unittest.TestCase):
    def setUp(self):
        self.rail = Rail(FEATURES)
        self.rail.arrange([], [f.id for f in FEATURES])
        self.rail.underMouse = lambda: True
        self.docked = []
        self.rail.docked_width_changed.connect(self.docked.append)
        self.narrow = self.rail.width()

    def test_peek_opens_with_names_without_moving_the_page(self):
        self.rail.set_peek(True)
        self.assertTrue(self.rail.peeking)
        self.assertEqual(self.rail.width(), WIDE_WIDTH)
        self.assertIn(self.rail.names["tasks"], self.rail.buttons["tasks"].text())
        self.assertEqual(self.docked, [])                 # the page keeps its place
        self.assertFalse(self.rail.expanded)              # nothing saved as "names on"
        self.rail.set_peek(False)
        self.assertFalse(self.rail.peeking)
        self.assertEqual(self.rail.width(), self.narrow)
        self.assertEqual(self.rail.buttons["tasks"].text(), "")

    def test_icons_keep_their_place(self):
        # v0.67.6: nothing jumps sideways or up and down when the rail opens
        self.rail.resize(self.rail.width(), 800)
        self.rail.show()
        app.processEvents()
        before = {k: b.pos() for k, b in self.rail.buttons.items() if b.isVisible()}
        self.rail.set_peek(True)
        app.processEvents()
        after = {k: self.rail.buttons[k].pos() for k in before}
        self.assertEqual(before, after)

    def test_no_tooltip_doubles_the_name(self):
        # v0.67.8: the open rail shows the name; a black tooltip with the same text is gone
        for key, btn in self.rail.buttons.items():
            self.assertEqual(btn.toolTip(), "")
            self.assertTrue(btn.accessibleName())

    def test_opens_at_once_on_enter(self):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QEnterEvent
        self.rail.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        self.assertTrue(self.rail.peeking)

    def test_pinning_while_peeking_makes_room(self):
        self.rail.set_peek(True)
        self.rail.set_expanded(True, animate=False)
        self.assertFalse(self.rail.peeking)
        self.assertEqual(self.docked[-1], WIDE_WIDTH)

    def test_no_peek_when_already_wide(self):
        self.rail.set_expanded(True, animate=False)
        self.rail.set_peek(True)
        self.assertFalse(self.rail.peeking)


if __name__ == "__main__":
    unittest.main()
