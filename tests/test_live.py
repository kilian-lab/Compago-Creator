"""Phase 33 live motion: magnetic buttons, shimmer, shake, lock screen extras."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QEventLoop, QPoint, QPointF, QRectF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap, QRegion         # noqa: E402
from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget      # noqa: E402

from compago.storage import auth_store, profile_store                # noqa: E402
from compago.ui import live, motion, theme                           # noqa: E402
from compago.ui.glass import GlassFrame                              # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402

app = application()


def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def settle(timeout_ms=2000):
    waited = 0
    while motion.busy() and waited < timeout_ms:
        spin(20)
        waited += 20


class MagnetTest(unittest.TestCase):
    def setUp(self):
        live.install()
        self.host = QWidget()
        self.host.resize(300, 200)
        layout = QVBoxLayout(self.host)
        self.button = QPushButton("Speichern")
        self.button.setFixedSize(140, 40)
        layout.addWidget(self.button)
        self.host.show()
        spin(30)
        self.rest = self.button.pos()

    def tearDown(self):
        theme.REDUCED_MOTION = False
        self.host.close()
        spin(20)

    def test_stays_in_place_but_fills(self):
        # v0.67.1: buttons no longer lean towards the mouse
        magnet = live.Magnet(self.button)
        self.button.__dict__["_magnet"] = magnet
        magnet.enter()
        magnet.hover(QPointF(140, 40).toPoint())
        for _ in range(40):
            spin(10)
        self.assertEqual(self.button.pos(), self.rest)
        self.assertGreater(magnet.fill.amount, 0.0)
        magnet.leave()
        settle()
        self.assertEqual(magnet.fill.amount, 0.0)

    def test_leans_towards_the_mouse_and_springs_back(self):
        live.MOVES = True
        self.addCleanup(setattr, live, "MOVES", False)
        magnet = live.Magnet(self.button)
        self.button.__dict__["_magnet"] = magnet
        magnet.enter()
        magnet.hover(QPointF(140, 40).toPoint())          # bottom-right corner
        for _ in range(40):
            spin(10)
        moved = self.button.pos() - self.rest
        self.assertGreater(moved.x(), 0)
        self.assertGreater(moved.y(), 0)
        self.assertLessEqual(moved.x(), live.MAGNET_MAX[0] + 0.5)
        self.assertLessEqual(moved.y(), live.MAGNET_MAX[1] + 0.5)
        self.assertGreater(magnet.fill.amount, 0.0)          # filling from the bottom
        magnet.leave()
        settle()
        self.assertEqual(self.button.pos(), self.rest)       # exactly back in place
        self.assertEqual(magnet.fill.amount, 0.0)

    def test_app_filter_attaches_on_hover(self):
        live.FILLS = True                       # v0.67.5: off in the app, the mechanism stays
        self.addCleanup(setattr, live, "FILLS", False)
        filt = live.install()
        filt.eventFilter(self.button, QEvent(QEvent.HoverEnter))
        self.assertIsNotNone(self.button.__dict__.get("_magnet"))

    def test_attach_all_reaches_every_button_once(self):
        live.attach_all(self.host)
        live.attach_all(self.host)                      # twice is harmless
        self.assertTrue(self.button.__dict__.get("_live"))

    def test_rail_buttons_keep_their_own_motion(self):
        self.button.setObjectName("railButton")
        live.install().eventFilter(self.button, QEvent(QEvent.HoverEnter))
        self.assertIsNone(self.button.__dict__.get("_magnet"))

    def test_reduced_motion_means_no_magnet(self):
        theme.REDUCED_MOTION = True
        live.install().eventFilter(self.button, QEvent(QEvent.HoverEnter))
        self.assertIsNone(self.button.__dict__.get("_magnet"))

    def test_shake_returns_home(self):
        live.shake(self.button)
        settle()
        self.assertEqual(self.button.pos(), self.rest)


class LightAndShimmerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "live.db"
        profile_store.save_profile("Test", "Schule", "Lernen", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window._greeting_handled = True
        self.window.resize(1200, 800)
        self.window.show()
        spin(50)

    def tearDown(self):
        self.window.close()
        spin(50)
        self._tmp.cleanup()

    def test_no_mouse_light_anywhere(self):
        self.assertFalse(hasattr(self.window.backdrop, "light"))    # Sam, 03.12.2026: gone
        self.assertFalse(hasattr(live, "CursorLight"))

    def test_buttons_never_fill(self):
        # v0.67.5: the developer wants no hover fill in any button
        button = QPushButton("Passwort vergessen?", self.window)
        button.setObjectName("textButton")
        magnet = live.Magnet(button)
        magnet.fill.set_amount(1.0)
        pix = QPixmap(magnet.fill.size())
        pix.fill(QColor(0, 0, 0, 0))
        magnet.fill.render(pix, QPoint(), QRegion(), QWidget.DrawChildren)   # no window background
        self.assertEqual(pix.toImage().pixelColor(pix.width() // 2, pix.height() // 2).alpha(), 0)
        live.install().eventFilter(button, QEvent(QEvent.HoverEnter))
        self.assertIsNone(button.__dict__.get("_magnet"))     # nothing is attached at all

    def test_shimmer_only_on_the_innermost_card(self):
        outer = GlassFrame()
        inner = GlassFrame(outer)
        outer.show()
        live.hover_enter(outer)
        live.hover_enter(inner)
        settle()
        self.assertEqual(live.shimmer_strength(outer), 0.0)
        self.assertEqual(live.shimmer_strength(inner), 1.0)
        live.hover_leave(inner)
        settle()
        self.assertEqual(live.shimmer_strength(inner), 0.0)
        outer.close()

    def test_paint_shimmer_draws_something(self):
        pix = QPixmap(200, 120)
        pix.fill(theme.BG)
        p = QPainter(pix)
        live.paint_shimmer(p, QRectF(pix.rect()), 20, 1.0)
        p.end()
        image = pix.toImage()
        edge = [(x, y) for x in range(200) for y in (0, 1, 118, 119)] +                [(x, y) for x in (0, 1, 198, 199) for y in range(120)]    # the arc may be on any side
        bright = max(image.pixelColor(x, y).lightness() for x, y in edge)
        self.assertGreater(bright, theme.BG.lightness() + 20)


class LockScreenLifeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "lock.db"
        profile_store.save_profile("Test", "Schule", "Lernen", self.db)
        auth_store.set_password("test-pass-1", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        spin(50)
        self.screen = self.window.lock_screen

    def tearDown(self):
        self.window.close()
        spin(50)
        self._tmp.cleanup()

    def test_clock_and_date_are_shown(self):
        self.assertRegex(self.screen.clock.text(), r"^\d\d:\d\d$")
        self.assertIn(",", self.screen.date.text())
        self.assertTrue(self.screen.card.shimmer_always)
        self.assertEqual(live.shimmer_strength(self.screen.card), 1.0)

    def test_right_password_floats_away_then_unlocks(self):
        rest = self.screen.card.pos()
        self.screen.field.setText("test-pass-1")
        self.screen.submit()
        self.assertTrue(self.window.is_locked())          # still floating …
        settle()
        self.assertFalse(self.window.is_locked())         # … then open
        self.assertEqual(self.screen.card.pos(), rest)    # ready for the next lock

    def test_forgot_password_button_stays_still(self):
        button = self.screen.switch_button
        rest = button.pos()
        live.install().eventFilter(button, QEvent(QEvent.HoverEnter))
        self.assertIsNone(button.__dict__.get("_magnet"))     # v0.67.5: no fill, no movement
        settle()
        self.assertEqual(button.pos(), rest)
        self.assertFalse(button.focusPolicy() & Qt.TabFocus and button.hasFocus())

    def test_typing_flashes_the_field(self):
        self.screen.field.textEdited.emit("a")
        self.assertGreater(self.screen.pulse.level, 0.0)


if __name__ == "__main__":
    unittest.main()
