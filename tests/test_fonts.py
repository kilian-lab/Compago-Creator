"""v0.62.4: bundled fonts (Monocraft) are registered and offered first in Appearance → Font."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import io
import re
import tokenize

from PySide6.QtGui import QFontDatabase, QFontInfo, QFont, QRawFont
from PySide6.QtWidgets import QComboBox

from compago.ui import appearance_options as options
from compago.ui import fonts
from compago.ui.qt import application

app = application()


class BundledFontTest(unittest.TestCase):
    def test_monocraft_ships_with_its_licence(self):
        self.assertTrue((fonts.FOLDER / "Monocraft.ttf").exists())
        self.assertTrue((fonts.FOLDER / "Monocraft-OFL.txt").exists())

    def test_registered_at_start(self):
        self.assertIn("Monocraft", fonts.load())
        self.assertIn("Monocraft", QFontDatabase.families())
        self.assertEqual(QFontInfo(QFont("Monocraft")).family(), "Monocraft")

    def test_load_is_done_once(self):
        self.assertEqual(fonts.load(), fonts.load())

    def test_valid_setting_value(self):
        font = next(o for o in options.OPTIONS if o.key == "font")
        self.assertEqual(options.clean_value(font, "Monocraft"), "Monocraft")

    def test_offered_first_in_the_font_list(self):
        from compago.features.appearance.view import AppearanceView
        with tempfile.TemporaryDirectory() as tmp:
            page = AppearanceView(Path(tmp) / "t.db")
            combos = [c for c in page.findChildren(QComboBox) if c.findData("Monocraft") >= 0]
            self.assertTrue(combos)
            for combo in combos:                       # v0.65.1: Geist, Monocraft, Unbounded; v0.68: + Geist Mono
                bundled = [combo.itemData(i) for i in (1, 2, 3, 4)]
                self.assertEqual(sorted(bundled), ["Geist", "Geist Mono", "Monocraft", "Unbounded"])
                i = combo.findData("Monocraft")
                self.assertEqual(combo.itemText(i), "Monocraft (Minecraft)")
                self.assertEqual([combo.itemData(k) for k in range(combo.count())].count("Monocraft"), 1)
            page.deleteLater()


# Symbols Monocraft does not draw; Qt takes them from the next font of the stack (Segoe UI /
# Segoe UI Symbol). A new character outside this list needs a decision: stand-in or fallback.
FALLBACK_OK = set("↗↘↕↳↺↻≤⋯─└■▴▸▾◂☐☑⚙⚠✓✕⠿⧉")


class PixelGridTest(unittest.TestCase):
    """v0.63.2: Monocraft stays sharp – sizes on its 9 px grid, real bold, no tiny ⋯."""

    def tearDown(self):
        from compago.ui import appearance
        appearance.apply(dict(appearance.DEFAULTS))

    def theme_with(self, **settings):
        from compago.ui import appearance
        return appearance.apply({**appearance.DEFAULTS, **settings})

    def test_snap_on_the_grid(self):
        self.assertEqual([fonts.snap(px, 9) for px in (9, 11, 13, 15, 16, 20, 28, 34, 44, 76)],
                         [9, 9, 9, 9, 18, 18, 27, 36, 45, 72])
        self.assertEqual(fonts.snap(13, 0), 13)                       # normal fonts: unchanged
        for ratio in (1.0, 1.25, 1.5, 2.0):                           # scaled screens: close to the grid
            for px in range(9, 80):
                k = fonts.snap(px, 9, ratio) * ratio / 9
                self.assertGreaterEqual(round(k), 1)
                self.assertLess(abs(k - round(k)), 0.07, (ratio, px))
                self.assertLessEqual(fonts.snap(px, 9, ratio), px + 2)

    def test_bold_is_the_real_bold_file(self):
        self.assertEqual(sorted(QFontDatabase.styles("Monocraft")), ["Bold", "Regular"])
        for weight in (QFont.DemiBold, QFont.Bold):                  # 600 in the style sheet = the Bold file
            font = QFont("Monocraft")
            font.setPixelSize(18)
            font.setWeight(weight)
            self.assertEqual(QFontInfo(font).styleName(), "Bold")

    def test_stylesheet_sizes_on_the_grid(self):
        theme = self.theme_with(font="Monocraft")
        self.assertEqual(theme.PIXEL_GRID, 9)
        self.assertEqual(theme.font_px(13), fonts.snap(13, 9, theme.SCREEN_RATIO))
        for selector, body in re.findall(r"([^{}]+)\{([^}]*)\}", theme.STYLESHEET):
            family = re.search(r"font-family: \"?([^\",;]+)", body)
            if family and family.group(1) != "Monocraft":
                continue                                               # wordmark, code font
            for size in re.findall(r"font-size: (\d+)px", body):
                self.assertEqual(int(size), fonts.snap(int(size), 9, theme.SCREEN_RATIO), selector.strip())
            for spacing in re.findall(r"letter-spacing: ([\d.]+)px", body):
                self.assertEqual(float(spacing), round(float(spacing)), selector.strip())
        self.assertTrue(theme.STYLESHEET.startswith("QWidget { font-size:"))   # dialogs, tooltips too
        self.assertEqual(theme.glyph("⋯"), "•••")

    def test_text_size_slider_still_matters(self):
        small = self.theme_with(font="Monocraft").STYLESHEET
        big = self.theme_with(font="Monocraft", font_scale=1.3).STYLESHEET
        self.assertIn("QLabel#rowTitle", small)
        size = lambda css: int(re.search(r"QLabel#rowTitle \{[^}]*?font-size: (\d+)px", css).group(1))
        self.assertGreater(size(big), size(small))

    def test_default_font_untouched(self):
        theme = self.theme_with()
        self.assertEqual(theme.PIXEL_GRID, 0)
        self.assertEqual([theme.font_px(px) for px in (10, 13, 28)], [10, 13, 28])
        self.assertEqual(theme.glyph("⋯"), "⋯")
        self.assertNotIn("QPushButton#moreButton { font-size", theme.STYLESHEET)
        self.assertTrue(theme.STYLESHEET.lstrip().startswith("QWidget {\n    font-family:"))

    def test_heading_font_alone(self):
        theme = self.theme_with(heading_font="Monocraft")
        self.assertEqual(theme.PIXEL_GRID, 0)                          # body text keeps its sizes
        title = re.findall(r"QLabel#pageTitle \{ font-size: (\d+)px; font-family: \"Monocraft\"", theme.STYLESHEET)
        self.assertTrue(title)
        self.assertEqual(int(title[-1]) % 9 if theme.SCREEN_RATIO == 1.0 else 0, 0)

    def test_every_character_has_a_glyph_or_a_planned_fallback(self):
        raw = QRawFont(str(fonts.FOLDER / "Monocraft.ttf"), 18)
        kinds = {tokenize.STRING, getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING)}
        missing = set()
        for path in Path(fonts.FOLDER).parent.parent.rglob("*.py"):
            source = io.StringIO(path.read_text(encoding="utf-8"))
            for token in tokenize.generate_tokens(source.readline):
                if token.type in kinds:
                    missing |= {c for c in token.string if ord(c) > 126 and not raw.supportsCharacter(ord(c))}
        self.assertEqual(missing - FALLBACK_OK, set())
        for c in "äöüÄÖÜß€…—–·•→←×„“”":                             # the everyday ones are Monocraft's own
            self.assertTrue(raw.supportsCharacter(ord(c)), c)


if __name__ == "__main__":
    unittest.main()
