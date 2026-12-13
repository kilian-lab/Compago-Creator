"""Phase 53: rounder corners everywhere and the Matt-Glas style."""

import os
import re
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.storage import profile_store               # noqa: E402
from compago.ui import appearance, glass, theme, titlebar   # noqa: E402
from compago.ui.main_window import MainWindow           # noqa: E402
from compago.ui.qt import application                   # noqa: E402

app = application()


def radius_of(selector_part):
    for match in re.finditer(r"([^{}]+)\{([^}]*)\}", theme.STYLESHEET):
        if selector_part in match.group(1):
            found = re.search(r"border-radius: (\d+)px", match.group(2))
            if found:
                return int(found.group(1))
    return None


class RoundTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_rounder_but_pills_stay_pills(self):
        appearance.apply({**appearance.DEFAULTS, "round": 1.0})
        old = {k: radius_of(k) for k in ("QFrame#item", "QMenu::item", "QPushButton#ghostButton",
                                         "QLineEdit#commandBar", "QPushButton#newWorkspace", "QCheckBox::indicator")}
        old_cards = theme.GLASS_RADIUS
        appearance.apply(appearance.DEFAULTS)                       # the new default: 135 %
        self.assertEqual(appearance.DEFAULTS["round"], 1.35)
        self.assertGreater(theme.GLASS_RADIUS, old_cards)
        self.assertGreater(radius_of("QFrame#item"), old["QFrame#item"])
        self.assertGreater(radius_of("QMenu::item"), old["QMenu::item"])
        self.assertGreater(radius_of("QPushButton#newWorkspace"), old["QPushButton#newWorkspace"])
        # more than half the height would make Qt draw square corners: these stay
        for key in ("QPushButton#ghostButton", "QLineEdit#commandBar", "QCheckBox::indicator"):
            self.assertEqual(radius_of(key), old[key], key)

    def test_round_is_a_normal_option(self):
        self.assertEqual(appearance.clean({"round": 9})["round"], 2.0)
        self.assertEqual(appearance.clean({"round": 0.1})["round"], 0.5)


class MattGlassTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)
        glass.WINDOW_SEE_THROUGH = False

    def test_preset_tokens_and_user_values_win(self):
        self.assertIn("matt_glass", appearance.PRESETS)
        appearance.apply({**appearance.DEFAULTS, "preset": "matt_glass"})
        self.assertTrue(theme.SEE_THROUGH)
        self.assertAlmostEqual(theme.opt("highlight"), 0.15)                # matte: hardly any shine
        self.assertEqual(theme.BLUR_FACTOR, 20)
        appearance.apply({**appearance.DEFAULTS, "preset": "matt_glass", "highlight": 2.0})
        self.assertAlmostEqual(theme.opt("highlight"), 2.0)                 # the user's own value wins
        appearance.apply(appearance.DEFAULTS)
        self.assertFalse(theme.SEE_THROUGH)

    def test_scene_keeps_holes_only_in_a_see_through_window(self):
        appearance.apply({**appearance.DEFAULTS, "preset": "matt_glass"})
        backdrop = glass.Backdrop()
        backdrop.resize(200, 120)
        glass.WINDOW_SEE_THROUGH = False
        self.assertEqual(backdrop.blurred().toImage().pixelColor(100, 60).alpha(), 255)
        glass.WINDOW_SEE_THROUGH = True
        backdrop._frame += 1                                                # a new frame: painted again
        alpha = backdrop.blurred().toImage().pixelColor(100, 60).alpha()
        self.assertLess(alpha, 230)
        self.assertGreater(alpha, 100)                                      # matt, not clear
        backdrop.deleteLater()

    def test_window_without_windows_blur_stays_solid(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "m.db"
            profile_store.save_profile("Sam", "Creator", "Videos", db)
            appearance.save({**appearance.DEFAULTS, "preset": "matt_glass"}, db)
            w = MainWindow(db_path=db)
            self.assertFalse(titlebar.see_through_supported())             # offscreen: no DWM
            self.assertFalse(w.see_through)
            self.assertFalse(glass.WINDOW_SEE_THROUGH)
            w.close()


class PillTest(unittest.TestCase):
    """Phase 53b: buttons are real pills (radius = half the height)."""

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_buttons_become_pills_and_follow_the_look(self):
        from PySide6.QtWidgets import QWidget
        from compago.ui import pills
        from compago.ui.widgets.common import button
        host = QWidget()
        b = button("Einrichten", "ghostButton")
        b.setParent(host)
        b.resize(120, 30)
        host.show()
        app.processEvents()
        self.assertEqual(b.property("pill_radius"), 15)
        b.resize(120, 40)
        app.processEvents()
        self.assertEqual(b.property("pill_radius"), 20)
        tile = button("Tile", "launcher")
        tile.setParent(host)
        tile.resize(100, 40)
        tile.show()
        app.processEvents()
        self.assertIsNone(tile.property("pill_radius"))                    # tiles keep their corners
        appearance.apply({**appearance.DEFAULTS, "round": 0.6})            # sharper look: no pills
        self.assertIsNone(b.property("pill_radius"))
        self.assertEqual(b.styleSheet(), "")
        appearance.apply(appearance.DEFAULTS)
        self.assertEqual(b.property("pill_radius"), 20)
        host.deleteLater()


class WindowCornerTest(unittest.TestCase):
    """Phase 53c: the window itself is cut round (not when maximized)."""

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)
        glass.WINDOW_ROUNDED = False

    def test_radius_follows_the_look_and_the_window_state(self):
        from PySide6.QtWidgets import QWidget
        self.assertEqual(theme.WINDOW_RADIUS, 16)                           # v0.66.0: 12 px × 135 % (medium)
        top = QWidget()
        top.resize(300, 200)
        self.assertEqual(glass.window_radius(top), 0)                       # not a rounded window
        glass.WINDOW_ROUNDED = True
        self.assertEqual(glass.window_radius(top), 16)
        top.showMaximized()
        app.processEvents()
        self.assertEqual(glass.window_radius(top), 0)                       # maximized: square, as Windows does
        appearance.apply({**appearance.DEFAULTS, "round": 0.7})
        top.showNormal()
        app.processEvents()
        self.assertEqual(glass.window_radius(top), 0)                       # sharp look chosen
        top.close()

    def test_backdrop_cuts_transparent_corners(self):
        from PySide6.QtCore import Qt
        backdrop = glass.Backdrop()
        backdrop.setAttribute(Qt.WA_TranslucentBackground)       # as the main window is made
        backdrop.resize(200, 120)
        glass.WINDOW_ROUNDED = True
        img = backdrop.grab().toImage()
        self.assertEqual(img.pixelColor(1, 1).alpha(), 0)
        self.assertEqual(img.pixelColor(100, 60).alpha(), 255)
        backdrop.deleteLater()

    def test_own_corners_only_without_windows_glass(self):
        """v0.54.1 (Sam: "was sind das für ecken"): our round corners or Windows' corner, never both."""
        from unittest import mock
        for preset, see_through, rounded in (("compago", False, True), ("matt_glass", True, False)):
            with tempfile.TemporaryDirectory() as tmp, \
                    mock.patch.object(titlebar, "native_frames", lambda: True), \
                    mock.patch.object(titlebar, "see_through_supported", lambda: True):
                db = Path(tmp) / "c.db"
                profile_store.save_profile("Sam", "Creator", "Videos", db)
                appearance.save({**appearance.DEFAULTS, "preset": preset}, db)
                w = MainWindow(db_path=db)                       # never shown: no real DWM calls
                self.assertEqual((w.see_through, w.rounded), (see_through, rounded), preset)
                self.assertEqual(glass.WINDOW_ROUNDED, rounded)
                w.close()
        glass.WINDOW_ROUNDED = glass.WINDOW_SEE_THROUGH = False
        appearance.apply(appearance.DEFAULTS)


class TitleButtonTest(unittest.TestCase):
    def test_window_buttons_keep_their_square_hover(self):
        """Phase 53d: – □ × and ‹ › get no round moving glow (Sam: "normal squares again")."""
        from compago.ui import live
        self.assertTrue({"titleButton", "titleNav"} <= live.NO_MAGNET)


class VersionTagTest(unittest.TestCase):
    def test_version_shows_bottom_right(self):
        """v0.54.2 (Sam: "ein kleines v.- unten in die ecke")."""
        import compago
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "v.db"
            profile_store.save_profile("Sam", "Creator", "Videos", db)
            w = MainWindow(db_path=db)
            w.resize(1000, 700)
            w.show()
            app.processEvents()
            tag = w.version_tag
            self.assertEqual(tag.text(), f"v{compago.__version__} Beta")
            self.assertTrue(tag.isVisible())
            self.assertGreater(tag.x(), w.backdrop.width() - 160)            # right
            self.assertGreater(tag.y(), w.backdrop.height() - 40)            # bottom
            self.assertLessEqual(tag.geometry().right(), w.backdrop.width())
            w.close()


if __name__ == "__main__":
    unittest.main()
