"""v0.67.10: in the open sidebar, icon and name rise a little under the mouse (like Apple)."""

import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF                          # noqa: E402
from PySide6.QtGui import QEnterEvent                                # noqa: E402

from compago.features import FEATURES                                # noqa: E402
from compago.ui import motion, theme                                 # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from compago.ui.rail import LIFT_PX, WIDE_WIDTH, Rail                # noqa: E402

app = application()


def _enter(btn):
    btn.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))


def _leave(btn):
    btn.leaveEvent(QEvent(QEvent.Leave))


def _settle(btn, target, seconds=2.0):
    end = time.perf_counter() + seconds
    while abs(btn.lift - target) > 1e-6 and time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.005)


class RailLiftTest(unittest.TestCase):
    def setUp(self):
        self.rail = Rail(FEATURES)
        self.rail.setStyleSheet(theme.STYLESHEET)          # the real look (padding, left-aligned names)
        self.rail.arrange([], [f.id for f in FEATURES])
        self.rail.resize(WIDE_WIDTH, 800)
        self.rail.show()
        app.processEvents()
        self.btn = self.rail.buttons["tasks"]

    def tearDown(self):
        _settle(self.btn, 0.0)
        self.rail.hide()

    def test_small_lift(self):
        self.assertTrue(1.0 <= LIFT_PX <= 2.0)            # subtle: Apple moves a hair, not a hop

    def test_narrow_rail_does_not_lift(self):
        self.rail.set_peek(False)
        self.rail.peeking = False
        self.rail._apply_wide()
        _enter(self.btn)
        app.processEvents()
        self.assertEqual(self.btn.lift, 0.0)

    def test_open_rail_lifts_and_settles_back(self):
        if not motion.enabled() or theme.MOTION_AMOUNT <= 0:
            self.skipTest("motion is off")
        self.rail.set_expanded(True, animate=False)
        for _ in range(5):
            app.processEvents()
        place = (self.btn.x(), self.btn.y(), self.btn.height())
        _enter(self.btn)
        _settle(self.btn, 1.0)
        self.assertAlmostEqual(self.btn.lift, 1.0)
        self.assertEqual((self.btn.x(), self.btn.y(), self.btn.height()), place)      # only the drawing moves, never the layout
        _leave(self.btn)
        _settle(self.btn, 0.0)
        self.assertEqual(self.btn.lift, 0.0)

    def test_closing_the_rail_rests_at_once(self):
        self.rail.set_expanded(True, animate=False)
        self.btn.lift = 1.0
        self.rail.set_expanded(False, animate=False)
        self.assertEqual(self.btn.lift, 0.0)

    def test_at_rest_it_draws_like_a_plain_button(self):
        # the lifted path (background, then the raised label) matches the normal drawing at 0
        self.rail.set_expanded(True, animate=False)
        app.processEvents()
        self.btn.lift = 0.0
        plain = self.btn.grab().toImage()
        self.btn.lift = 1e-9
        split = self.btn.grab().toImage()
        self.btn.lift = 0.0
        self.assertEqual(plain, split)

    # ---- v0.67.11: hover feedback ----
    def test_hover_lights_narrow_and_open_rail(self):
        for wide in (False, True):
            self.rail.set_expanded(wide, animate=False)
            app.processEvents()
            _enter(self.btn)
            end = time.perf_counter() + 2
            while self.btn.hover < 1.0 and time.perf_counter() < end:
                app.processEvents()
                time.sleep(0.005)
            self.assertEqual(self.btn.hover, 1.0)
            lit = self.btn.grab().toImage()
            _leave(self.btn)
            end = time.perf_counter() + 2
            while self.btn.hover > 0.0 and time.perf_counter() < end:
                app.processEvents()
                time.sleep(0.005)
            self.assertEqual(self.btn.hover, 0.0)
            self.assertNotEqual(lit, self.btn.grab().toImage())   # something visible changed

    def test_hover_icon_brightens(self):
        from PySide6.QtGui import QIcon
        icon = self.btn.icon()
        normal = icon.pixmap(40, 40, QIcon.Normal, QIcon.Off).toImage()
        active = icon.pixmap(40, 40, QIcon.Active, QIcon.Off).toImage()
        self.assertNotEqual(normal, active)

    def test_no_hover_left_after_hide(self):
        self.btn.hover = 1.0
        self.btn.hide()
        self.assertEqual(self.btn.hover, 0.0)


    def test_cross_fade_never_dims_the_name(self):
        # the name is drawn twice while the icon brightens; it must stay fully opaque mid-way
        # (two half-transparent copies left it at alpha ~193 under Windows: a ghostly flicker)
        self.rail.set_expanded(True, animate=False)
        app.processEvents()

        def name_alpha(h):
            self.btn.hover = h
            img = self.btn.grab().toImage()
            self.btn.hover = 0.0
            return max(img.pixelColor(x, y).alpha() for x in range(38, 100) for y in range(10, 30))

        rest = name_alpha(0.0)
        for h in (0.25, 0.5, 0.75, 1.0):
            self.assertGreaterEqual(name_alpha(h), rest)


if __name__ == "__main__":
    unittest.main()
