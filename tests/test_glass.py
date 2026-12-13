"""Tests for the Liquid Glass system (ui/glass.py + theme)."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage, QPainter                  # noqa: E402

from compago.storage import profile_store                           # noqa: E402
from compago.ui import motion, theme                                # noqa: E402
from PySide6.QtTest import QTest                                    # noqa: E402
from compago.ui import appearance                                  # noqa: E402
from compago.ui.glass import Backdrop, GlassFrame, dot_sprite       # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


def _luminance(color):
    """WCAG relative luminance of a QColor."""
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * channel(color.red()) + 0.7152 * channel(color.green()) + 0.0722 * channel(color.blue())


def _contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class GlassTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "glass.db"
        profile_store.save_profile("Sam", "Kreativ", "Videos", self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def test_glass_renders_offscreen(self):
        window = MainWindow(db_path=self.db)
        window.resize(1440, 900)
        window.show()
        try:
            shot = window.grab()
            self.assertFalse(shot.isNull())
            self.assertEqual((shot.width(), shot.height()), (1440, 900))
            # a glass panel on its own (no backdrop, e.g. in a dialog) also paints
            lone = GlassFrame()
            lone.resize(200, 120)
            self.assertFalse(lone.grab().isNull())
        finally:
            window.close()

    def test_blur_is_computed_once_per_frame_not_per_panel(self):
        window = MainWindow(db_path=self.db)
        window.resize(1440, 900)
        window.show()
        try:
            backdrop = window.backdrop
            panels = window.findChildren(GlassFrame)
            self.assertGreater(len(panels), 8)                 # cards, rail-free glass …
            for _ in range(100):                               # the drift waits for running
                if not motion.busy():                          # transitions (Phase 32); real paints
                    break                                      # while waiting may blur, so count after
                QTest.qWait(20)
            window.grab()                                      # paints every panel
            before = backdrop.blur_renders
            self.assertGreaterEqual(before, 1)
            window.grab()                                      # same frame again
            self.assertEqual(backdrop.blur_renders, before)    # cached: no new blur
            backdrop._tick()                                   # next animation frame
            window.grab()                                      # all panels paint again …
            self.assertEqual(backdrop.blur_renders, before + 1)   # … but ONE blur
        finally:
            window.close()

    def test_backdrop_pauses_when_minimized_or_off_home(self):
        window = MainWindow(db_path=self.db)
        window.show()
        try:
            self.assertTrue(window.backdrop.is_running())       # Home: drifting
            home_interval = window.backdrop._timer.interval()
            window.shell.show_view("tasks")
            self.assertTrue(window.backdrop.is_running())       # Phase 33: pages drift too …
            self.assertGreater(window.backdrop._timer.interval(), home_interval)   # … but slower
            window.shell.show_view("home")
            self.assertTrue(window.backdrop.is_running())
            window.backdrop.pause()                             # what minimizing calls
            self.assertFalse(window.backdrop.is_running())
        finally:
            window.close()

    def test_theme_constants_exist(self):
        for name in ("GLASS_RADIUS", "GLASS_TINT", "GLASS_TINT_STRONG", "GLASS_TINT_ACTIVE",
                     "GLASS_EDGE_TOP", "GLASS_EDGE_BOTTOM", "GLASS_SPECULAR", "GLASS_SHADOW",
                     "BACKDROP_BLOBS", "BACKDROP_FPS", "BLUR_FACTOR", "FROSTED_WHITE"):
            self.assertTrue(hasattr(theme, name), name)
        self.assertEqual(theme.GLASS_RADIUS, 22)            # v0.66.0: 16 px × 135 % (P5, medium)
        self.assertLessEqual(theme.BACKDROP_FPS, 20)
        self.assertRegex(theme.ACCENT_HEX, r"^#[0-9A-Fa-f]{6}$")   # depends on the preset

    def test_main_text_contrast_on_brightest_glass(self):
        # Render the backdrop scene, take its BRIGHTEST spot, put the strongest glass
        # tint on top – the main text colour must still reach WCAG 4.5:1.
        scene = Backdrop()
        img = QImage(360, 225, QImage.Format_RGB32)
        p = QPainter(img)
        scene._paint_scene(p, 360, 225)
        p.end()
        brightest = max((QColor(img.pixel(x, y)) for x in range(0, 360, 6) for y in range(0, 225, 6)),
                        key=_luminance)
        a = theme.GLASS_TINT_ACTIVE.alpha() / 255
        glass = QColor(*(round(c * (1 - a) + 255 * a)
                         for c in (brightest.red(), brightest.green(), brightest.blue())))
        self.assertGreaterEqual(_contrast(theme.TEXT, glass), 4.5,
                                f"text on {glass.name()} too weak")


class SmoothBackdropTest(unittest.TestCase):
    """Phase 36 (Sam: the background looked "verpixelt")."""

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_no_block_grid_in_the_blurred_scene(self):
        # The scene is painted at 1/BLUR_FACTOR and scaled up. In 8 bits every brightness step
        # landed exactly halfway between two small pixels: a square grid. Now the steps follow
        # the gradient, so (almost) none sit on that grid.
        for preset in ("compago", "minimal_dark"):
            appearance.apply({"preset": preset})
            backdrop = Backdrop()
            backdrop.resize(1400, 900)
            img = backdrop.blurred().toImage()
            f = theme.BLUR_FACTOR
            on_grid = total = 0
            for y in range(100, 900, 100):
                row = [img.pixelColor(x, y).green() for x in range(1400)]
                steps = [x for x, (a, b) in enumerate(zip(row, row[1:])) if a != b]
                total += len(steps)
                on_grid += sum(1 for x in steps if (x + 1) % f in (f // 2, f // 2 + 1))
            with self.subTest(preset=preset):
                self.assertGreater(total, 10)
                self.assertLess(on_grid / total, 0.4)

    def test_dots_are_soft_round_points(self):
        appearance.apply({"preset": "compago"})
        dot = dot_sprite(theme.BACKDROP_DOT).toImage()
        alpha = [[dot.pixelColor(x, y).alpha() for x in range(5)] for y in range(5)]
        self.assertEqual(max(max(r) for r in alpha), alpha[2][2])           # brightest in the middle
        self.assertGreater(alpha[2][1], 0)                                   # soft edge, not one hard pixel
        self.assertLess(alpha[2][1], alpha[2][2])
        self.assertEqual(alpha[0][0], 0)                                     # round: corners empty
        appearance.apply({"preset": "minimal_dark"})                         # no dots in this style
        backdrop = Backdrop()
        backdrop.resize(200, 200)
        grid = backdrop._dot_grid().toImage()
        self.assertFalse(any(grid.pixelColor(x, y).alpha() for x in range(0, 200, 3) for y in range(0, 200, 3)))


if __name__ == "__main__":
    unittest.main()
