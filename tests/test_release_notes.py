"""v0.67.7: every version ships its update note in all seven languages (developer, 13.12.2026)."""

import json
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import release_notes                                                 # noqa: E402
from compago import __version__                                      # noqa: E402
from compago import i18n                                             # noqa: E402
from compago.integrations import updater                             # noqa: E402


class ReleaseNotesTest(unittest.TestCase):
    def test_current_version_has_all_seven_languages(self):
        notes = release_notes.notes_for(__version__)
        self.assertEqual(set(notes), set(i18n.LANGUAGES),
                         f"write docs/release-notes/v{__version__}.json with de, en, es, fr, it, pt, tr")

    def test_github_body_has_a_section_per_language_german_first(self):
        body = release_notes.github_body(__version__)
        self.assertTrue(body.startswith("## ⬇ Download"))
        self.assertIn("/releases/download/v" + __version__ + "-beta/Compago-Creator-Setup.exe", body)
        heads = [line[4:] for line in body.splitlines() if line.startswith("### ")]
        self.assertEqual(heads, list(i18n.LANGUAGES.values()))
        self.assertEqual(heads[0], "Deutsch")
        self.assertNotRegex(body, r"(?i)apple|macos|\bios\b|swiftui|liquid glass")

    def test_feed_has_german_notes_and_all_languages(self):
        fields = release_notes.feed_fields(__version__)
        self.assertEqual(fields["notes"], fields["notes_i18n"]["de"])
        json.dumps(fields)


class UpdaterLanguageTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("de")

    def test_shows_the_note_in_the_app_language(self):
        info = {"notes": "Deutsch alt", "notes_i18n": {"de": "Hallo", "en": "Hello", "tr": "Merhaba"}}
        i18n.set_language("en")
        self.assertEqual(updater._notes(info), "Hello")
        i18n.set_language("tr")
        self.assertEqual(updater._notes(info), "Merhaba")
        i18n.set_language("fr")                     # missing -> German
        self.assertEqual(updater._notes(info), "Hallo")

    def test_old_feeds_still_work(self):
        i18n.set_language("en")
        self.assertEqual(updater._notes({"notes": "Nur Deutsch"}), "Nur Deutsch")


if __name__ == "__main__":
    unittest.main()
