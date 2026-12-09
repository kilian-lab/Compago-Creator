"""Phase 54: the light Grau-Weiß style (Sam: "add an grey/white design choice too")."""

import os
import re
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor                       # noqa: E402

from compago.ui import appearance, theme               # noqa: E402
from compago.ui.qt import application                  # noqa: E402

app = application()


class GreyWhiteTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_dark_styles_keep_white_ink(self):
        appearance.apply(appearance.DEFAULTS)
        self.assertFalse(theme.LIGHT)
        self.assertEqual(theme.ink(40), QColor(255, 255, 255, 40))

    def test_grey_white_is_light_with_dark_ink(self):
        self.assertIn("grey_white", appearance.PRESETS)
        appearance.apply({**appearance.DEFAULTS, "preset": "grey_white"})
        self.assertTrue(theme.LIGHT)
        line = theme.ink(40)
        self.assertLess(line.lightnessF(), 0.2)                 # a faint DARK line on the light base
        self.assertEqual(line.alpha(), 24)
        self.assertLess(QColor(theme.TEXT_HEX).lightnessF(), 0.2)

    def test_stylesheet_lines_dark_but_white_controls_stay_white(self):
        appearance.apply({**appearance.DEFAULTS, "preset": "grey_white"})
        sheet = theme.STYLESHEET
        whites = set(re.findall(r"rgba\(255, 255, 255, \d+\)", sheet))
        self.assertEqual(whites, {theme.GLASS_CTRL, theme.GLASS_CTRL_HOVER})   # only the white glass buttons
        self.assertIn("rgba(22, 24, 28, ", sheet)                             # the faint lines are dark now

    def test_readable(self):
        appearance.apply({**appearance.DEFAULTS, "preset": "grey_white"})
        self.assertEqual(appearance.warnings(theme), [])


if __name__ == "__main__":
    unittest.main()
