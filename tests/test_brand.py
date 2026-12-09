"""Phase 35: the Compago mark (from Sam's Figma logo) and where it appears."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QRectF                                   # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter                  # noqa: E402

from compago.storage import profile_store                           # noqa: E402
from compago.ui import appearance, brand, brand_shapes              # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


def render(size=200, accent=None):
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    brand.paint_mark(p, QRectF(0, 0, size, size), accent)
    p.end()
    return img


class MarkTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_shapes_from_figma(self):
        self.assertEqual(len(brand_shapes.DOTS), 1540)
        light, dark = brand._paths()
        self.assertFalse(light.isEmpty())
        self.assertFalse(dark.isEmpty())
        # the two links overlap a little and fill the mark's box together
        self.assertTrue(light.boundingRect().intersects(dark.boundingRect()))
        both = light.boundingRect().united(dark.boundingRect())
        self.assertAlmostEqual(both.width(), brand.BOX.width(), delta=1)
        self.assertAlmostEqual(both.height(), brand.BOX.height(), delta=1)

    def test_path_parser(self):
        path = brand.path_from_svg("M0 0 H10 V10 L0 10 Z")
        self.assertEqual(path.boundingRect(), QRectF(0, 0, 10, 10))
        curve = brand.path_from_svg("M0 0 C0 10 10 10 10 0 Z")
        self.assertGreater(curve.boundingRect().height(), 5)
        with self.assertRaises(ValueError):
            brand.path_from_svg("M0 0 Q 1 1 2 2")

    def test_colors_figma_for_sage_derived_otherwise(self):
        light, base, dots = brand.colors(brand.SAGE)
        self.assertEqual((light.name().upper(), base.name().upper(), dots.name().upper()),
                         ("#D5E3BE", "#303C29", "#B6CF98"))
        light, base, dots = brand.colors("#7CF5FF", "#000000")
        self.assertEqual(light.name().upper(), "#7CF5FF")
        self.assertLess(base.lightness(), dots.lightness())          # dark link stays the darker one
        self.assertLess(dots.lightness(), light.lightness() + 1)

    def test_mark_paints_and_stays_inside_its_rect(self):
        img = render(200)
        opaque = [(x, y) for x in range(0, 200, 2) for y in range(0, 200, 2) if QColor(img.pixelColor(x, y)).alpha() > 0]
        self.assertGreater(len(opaque), 2000)
        # centred: about as much ink left of the middle as right of it
        left = sum(1 for x, _ in opaque if x < 100)
        self.assertLess(abs(left - (len(opaque) - left)) / len(opaque), 0.25)
        # the light link really is the Figma sage somewhere
        self.assertTrue(any(img.pixelColor(x, y).name().upper() == "#D5E3BE" for x, y in opaque))

    def test_pixmaps_and_icon(self):
        for size in (16, 40, 96):
            pix = brand.mark_pixmap(size, ratio=2.0)
            self.assertFalse(pix.isNull())
            self.assertEqual(pix.deviceIndependentSize().width(), size)
        self.assertIs(brand.mark_pixmap(40), brand.mark_pixmap(40))  # cached
        icon = brand.app_icon()
        self.assertFalse(icon.isNull())
        self.assertGreaterEqual(len(icon.availableSizes()), 5)

    def test_mark_follows_another_accent(self):
        appearance.apply({"preset": "neon"})
        img = render(160)
        colors = {img.pixelColor(x, y).name().upper() for x in range(0, 160, 3) for y in range(0, 160, 3)
                  if img.pixelColor(x, y).alpha() == 255}
        self.assertIn("#7CF5FF", colors)
        self.assertNotIn("#D5E3BE", colors)


class PlacesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "b.db"

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)
        self._tmp.cleanup()

    def open(self):
        w = MainWindow(db_path=self.db)
        w.show()
        self.addCleanup(w.close)
        return w

    def test_welcome_shows_the_wordmark_and_window_has_the_icon(self):
        w = self.open()
        self.assertIsInstance(w.wordmark, brand.Wordmark)
        self.assertEqual(w.wordmark.text.text(), "Compago Creator")
        self.assertFalse(w.windowIcon().isNull())

    def test_rail_and_lock_screen_show_the_mark(self):
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        w = self.open()
        self.assertIsInstance(w.shell.rail.logo, brand.MarkLabel)
        self.assertIsInstance(w.lock_screen.wordmark, brand.Wordmark)
        img = w.shell.rail.logo.grab().toImage()
        self.assertTrue(any(img.pixelColor(x, y).alpha() > 0 for x in range(0, img.width(), 2)
                            for y in range(0, img.height(), 2)))


if __name__ == "__main__":
    unittest.main()
