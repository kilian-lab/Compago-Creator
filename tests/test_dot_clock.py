"""v0.63.2: dot-matrix clock on the lock and start screen (Darstellung → Schrift → Uhr)."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage

from compago.ui import appearance
from compago.ui import appearance_options as options
from compago.ui.dot_clock import GLYPHS, ClockBlock, DotClock, dots
from compago.ui.qt import application

app = application()


class DotClockTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(dict(appearance.DEFAULTS))

    def test_glyphs_are_5_by_7(self):
        for ch, glyph in GLYPHS.items():
            self.assertEqual(len(glyph), 7, ch)
            self.assertEqual({len(row) for row in glyph}, {1 if ch == ":" else 5}, ch)
            self.assertTrue(any("#" in row for row in glyph), ch)
        self.assertEqual(len({GLYPHS[d] for d in "0123456789"}), 10)        # every digit its own shape

    def test_layout_of_hh_mm(self):
        lit, cols = dots("05:24")
        self.assertEqual(cols, 5 + 1 + 5 + 1 + 1 + 1 + 5 + 1 + 5)          # gaps of one column
        self.assertIn((12, 2), lit)                                         # the two colon dots
        self.assertIn((12, 4), lit)
        self.assertEqual(dots("1x")[1], 5)                                  # unknown characters are skipped

    def test_size_follows_the_step(self):
        clock = DotClock(step=10)
        clock.set_time("12:34")
        self.assertEqual(clock.sizeHint().width(), 25 * 10 + 20)
        self.assertEqual(clock.sizeHint().height(), 7 * 10 + 20)
        self.assertEqual(clock.accessibleName(), "12:34")

    def test_paints_only_lit_dots(self):
        clock = DotClock(step=12)
        clock.set_time("11:11")
        clock.resize(clock.sizeHint())
        image = QImage(clock.size(), QImage.Format_ARGB32)
        image.fill(QColor(0, 0, 0, 0))
        clock.render(image)
        lit = sum(1 for x in range(image.width()) for y in range(image.height())
                  if image.pixelColor(x, y).alpha() > 200)
        self.assertGreater(lit, 0)
        # the left column of a "1" (column 0) is dark in every row
        step, top = 12, (image.height() - 7 * 12) / 2
        x = round((image.width() - 25 * step) / 2 + 0.5 * step)
        self.assertLess(max(image.pixelColor(x, round(top + (r + 0.5) * step)).alpha() for r in range(7)), 200)

    def test_option_default_is_dots(self):
        option = next(o for o in options.OPTIONS if o.key == "clock_style")
        self.assertEqual(option.default, "dots")
        self.assertEqual(options.clean_value(option, "classic"), "classic")
        self.assertEqual(options.clean_value(option, "nonsense"), "dots")

    def test_block_switches_style(self):
        block = ClockBlock()
        block.show()
        self.assertFalse(block.dots.isHidden())
        self.assertTrue(block.classic.isHidden())
        self.assertTrue(block.caption.text())
        appearance.apply({**appearance.DEFAULTS, "clock_style": "classic"})
        block.tick()
        self.assertTrue(block.dots.isHidden())
        self.assertRegex(block.classic.text(), r"^\d\d:\d\d$")
        block.close()

    def test_lock_screen_uses_it(self):
        from compago.ui.lock_screen import LockScreen
        with tempfile.TemporaryDirectory() as tmp:
            lock = LockScreen(Path(tmp) / "t.db")
            lock.show()
            self.assertFalse(lock.clock_block.dots.isHidden())
            self.assertRegex(lock.clock_block.dots.text, r"^\d\d:\d\d$")
            lock.close()
            lock.deleteLater()

    def test_works_with_monocraft(self):
        theme = appearance.apply({**appearance.DEFAULTS, "font": "Monocraft"})
        self.assertIn('QLabel#lockDate[dots="true"]', theme.STYLESHEET)
        block = ClockBlock()
        block.show()
        self.assertFalse(block.dots.isHidden())
        block.close()


if __name__ == "__main__":
    unittest.main()
