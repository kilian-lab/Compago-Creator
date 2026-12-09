"""v0.62.4: bundled fonts (Monocraft) are registered and offered first in Appearance → Font."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFontDatabase, QFontInfo, QFont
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
            for combo in combos:
                self.assertEqual(combo.itemData(1), "Monocraft")
                self.assertEqual(combo.itemText(1), "Monocraft (Minecraft)")
                self.assertEqual(combo.findData("Monocraft"), 1)        # not listed twice
            page.deleteLater()


if __name__ == "__main__":
    unittest.main()
