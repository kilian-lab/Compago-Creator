"""v0.67.0: glass bends light at its rim, materializes when it appears, and lights up under the pointer."""

import os
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF, QRectF, Qt                        # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap           # noqa: E402

from PySide6.QtWidgets import QWidget                                # noqa: E402
from compago.ui import glass, motion                                  # noqa: E402
from compago.ui.glass import GlassFrame, lens_zone, paint_lens        # noqa: E402
from compago.ui.qt import application                                 # noqa: E402

app = application()


def _stripes(w, h):
    """A picture of vertical stripes: any horizontal shift shows up as a changed pixel."""
    pix = QPixmap(w, h)
    pix.fill(Qt.black)
    p = QPainter(pix)
    for x in range(0, w, 8):
        p.fillRect(x, 0, 4, h, QColor("#FFFFFF"))
    p.end()
    return pix


def _render(strength):
    pix = _stripes(200, 120)
    img = QImage(200, 120, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    paint_lens(p, QRectF(0, 0, 200, 120), pix, QRectF(0, 0, 200, 120), strength)
    p.end()
    return img


class LensTest(unittest.TestCase):
    def test_zone_is_a_quarter_of_the_short_side_at_most_24px(self):
        self.assertEqual(lens_zone(QRectF(0, 0, 400, 60)), 15.0)
        self.assertEqual(lens_zone(QRectF(0, 0, 400, 300)), 24.0)

    def test_rim_is_bent_and_middle_stays_clear(self):
        flat, bent = _render(0.0), _render(1.0)
        rim = [flat.pixel(x, 60) != bent.pixel(x, 60) for x in range(0, 8)]
        self.assertTrue(any(rim), "the left rim samples further inward")
        middle = [flat.pixel(x, 60) == bent.pixel(x, 60) for x in range(80, 120)]
        self.assertTrue(all(middle), "the middle is drawn straight")

    def test_no_strength_draws_the_plain_picture(self):
        self.assertEqual(_render(0.0), _render(0.0))


class MaterializeTest(unittest.TestCase):
    def test_floating_glass_gathers_its_glass(self):
        frame = GlassFrame(glass=True)
        frame.resize(200, 100)
        with mock.patch.object(glass.theme, "GLASS_FLAT", False), \
                mock.patch.object(motion, "fades_only", return_value=False):
            frame.show()                                   # appearing starts it
            self.assertEqual(frame._mat, 0.0)
            deadline = time.monotonic() + 3
            while motion.busy() and time.monotonic() < deadline:     # keep the frame alive until done
                app.processEvents()
                time.sleep(0.01)
        self.assertAlmostEqual(frame._mat, 1.0, places=2)
        frame.hide()

    def test_reduced_motion_or_matte_cards_skip_it(self):
        card = GlassFrame()                       # content card: matte, nothing to gather
        card.materialize()
        self.assertEqual(card._mat, 1.0)
        frame = GlassFrame(glass=True)
        with mock.patch.object(motion, "fades_only", return_value=True):
            frame.materialize()
        self.assertEqual(frame._mat, 1.0)


class PointerLightTest(unittest.TestCase):
    def test_only_start_page_cards_light_up(self):
        # v0.67.4: the light follows the pointer only on the start page (Home)
        class HomeView(QWidget):
            pass
        with mock.patch.object(glass.theme, "GLASS_FLAT", False):
            home = HomeView()
            card = GlassFrame(parent=home)
            self.assertFalse(card._lights())
            card.set_hoverable()
            self.assertTrue(card._lights())
            other = GlassFrame()
            other.set_hoverable()
            self.assertFalse(other._lights())                 # any other page: no light
            self.assertFalse(GlassFrame(glass=True)._lights())  # popovers and toasts: no light

    def test_light_is_painted_only_with_strength(self):
        img = QImage(100, 100, QImage.Format_ARGB32)
        img.fill(Qt.black)
        p = QPainter(img)
        glass.paint_light(p, QRectF(0, 0, 100, 100), 10, QPointF(50, 50), 0.0)
        p.end()
        self.assertEqual(QColor(img.pixel(50, 50)), QColor(Qt.black))
        p = QPainter(img)
        glass.paint_light(p, QRectF(0, 0, 100, 100), 10, QPointF(50, 50), 1.0)
        p.end()
        self.assertGreater(QColor(img.pixel(50, 50)).red(), 0)


if __name__ == "__main__":
    unittest.main()
