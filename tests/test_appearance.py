"""Phase 21: appearance engine (presets, tokens, live apply, persistence, import/export)."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.storage import profile_store                           # noqa: E402
from compago.ui import appearance                                   # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


def theme():
    from compago.ui import theme as t
    return t


class AppearanceRulesTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)                       # never leak into other tests

    def test_clean_resolve_contrast(self):
        s = appearance.clean({"glass": 9, "blur": 1, "font_scale": 3, "accent": "red", "preset": "?"})
        self.assertEqual((s["glass"], s["blur"], s["font_scale"], s["accent"], s["preset"]),
                         (2.5, 4, 1.35, None, "compago"))           # unknown -> the default
        self.assertEqual(appearance.resolve({"preset": "neon"})["accent"], "#7CF5FF")
        self.assertEqual(appearance.resolve({"preset": "neon", "accent": "#FFD36E"})["accent"], "#FFD36E")
        self.assertFalse(appearance.resolve({"reduced_motion": True})["animated"])
        self.assertAlmostEqual(appearance.contrast("#FFFFFF", "#000000"), 21.0, 1)
        self.assertEqual(appearance.import_json(appearance.export_json({"preset": "warm"}))["preset"], "warm")
        with self.assertRaises(ValueError):
            appearance.import_json('{"something": 1}')

    def test_default_is_compago_sage(self):
        # Phase 35: everyone who has not changed the look gets the Compago colours (Figma logo)
        self.assertEqual(appearance.clean({})["preset"], "compago")
        t = appearance.apply(appearance.DEFAULTS)
        self.assertEqual((t.ACCENT_HEX, t.BG_HEX, t.BLUR_FACTOR, t.GLASS_TINT.alpha()), ("#D5E3BE", "#0B0E0B", 10, 15))
        self.assertEqual(t.BACKDROP_DOT.name().upper(), "#B6CF98")
        self.assertIn("#F3F7EC", t.STYLESHEET)                     # bright = sage white, not pure white
        self.assertNotIn("rgba(24, 24, 28, 250)", t.STYLESHEET)     # menus follow the theme
        self.assertEqual(appearance.warnings(t), [])

    def test_liquid_glass_is_unchanged(self):
        t = appearance.apply({"preset": "liquid_glass"})
        self.assertEqual((t.ACCENT_HEX, t.BG_HEX, t.BLUR_FACTOR, t.GLASS_TINT.alpha()), ("#EDEDF0", "#020203", 10, 15))
        self.assertEqual(t.BRIGHT_HEX.upper(), "#FFFFFF")
        self.assertIn("rgba(24, 24, 28, 250)", t.STYLESHEET)
        self.assertEqual(appearance.warnings(t), [])

    def test_every_preset_is_readable(self):
        for key in appearance.PRESETS:
            with self.subTest(preset=key):
                self.assertEqual(appearance.warnings(appearance.apply({"preset": key})), [])

    def test_presets_change_tokens_and_stylesheet(self):
        t = appearance.apply({"preset": "high_contrast", "font_scale": 1.2})
        self.assertEqual(t.TEXT_HEX, "#FFFFFF")
        self.assertFalse(t.BACKDROP_ANIMATED)
        self.assertIn("font-size: 41px", t.STYLESHEET)              # 34 px page title * 1.2
        t = appearance.apply({"preset": "pure_black"})
        self.assertEqual(t.BG_HEX, "#000000")
        self.assertLess(t.GLASS_TINT.alpha(), 15)
        t = appearance.apply({"accent": "#101010"})
        self.assertTrue(any("Akzentfarbe" in w for w in appearance.warnings(t)))


class AppearancePageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "a.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)
        self._tmp.cleanup()

    def open(self):
        w = MainWindow(db_path=self.db)
        w.show()
        self.addCleanup(w.close)
        return w

    def test_live_change_persist_custom_reset(self):
        w = self.open()
        page = w.pages["appearance"]
        page.choose_preset("neon")
        self.assertEqual(theme().ACCENT_HEX, "#7CF5FF")
        self.assertIn("124, 245, 255", w.styleSheet())               # applied to the window, live
        page.set_value("reduced_motion", True)
        self.assertFalse(w.backdrop.is_running())
        page.save_custom("Mein Neon")
        self.assertEqual(page.settings["preset"], "custom:Mein Neon")
        w.close()
        appearance.apply(appearance.DEFAULTS)
        w2 = self.open()                                             # restored at start
        self.assertEqual(theme().ACCENT_HEX, "#7CF5FF")
        self.assertTrue(theme().REDUCED_MOTION)
        page2 = w2.pages["appearance"]
        out = page2.export_file(str(Path(self._tmp.name) / "look.json"))
        page2.reset()
        self.assertEqual(theme().ACCENT_HEX, "#D5E3BE")             # back to the default: Compago
        page2.import_file(out)
        self.assertEqual(theme().ACCENT_HEX, "#7CF5FF")
        page2.delete_custom("Mein Neon")
        self.assertEqual(page2.custom, {})


if __name__ == "__main__":
    unittest.main()
