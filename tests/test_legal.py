"""v0.54.2: Einstellungen -> Rechtliches (Sam: "in jeder sprache mit einem neuen legal tab")."""

import unittest

from compago.features.settings import view
from compago.i18n import tr_in

LANGS = ("en", "es", "fr", "it", "pt", "tr")


class LegalTest(unittest.TestCase):
    def test_section_exists(self):
        self.assertIn("legal", [k for k, _ in view.SECTIONS])

    def test_every_language_has_the_notice(self):
        self.assertEqual(len(view.LEGAL), 4)
        for text in view.LEGAL + ["Rechtliches"]:
            for code in LANGS:
                self.assertNotEqual(tr_in(code, text), text, (code, text[:30]))

    def test_english_is_sams_wording(self):
        self.assertEqual(tr_in("en", view.LEGAL[0]), "© 2026 Compago. All rights reserved.")
        self.assertTrue(tr_in("en", view.LEGAL[3]).startswith("Compago is an independent software project."))


if __name__ == "__main__":
    unittest.main()
