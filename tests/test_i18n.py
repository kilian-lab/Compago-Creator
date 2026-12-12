"""Phase 39: languages. German is the source; the other languages are lookup tables."""

import ast
import os
import string
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago import i18n                                            # noqa: E402
from compago.storage import profile_store                           # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
ROOT = Path(__file__).resolve().parents[1] / "compago"


def _fields(text):
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


def _wrapped_literals():
    """Every tr("…") literal in the code: (file, line, text)."""
    for path in ROOT.rglob("*.py"):                          # v0.59.2: YouTube-Studio (creator/) is checked too
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "tr"
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                yield path.name, node.lineno, node.args[0].value


class TablesTest(unittest.TestCase):
    def test_every_row_has_all_languages_and_the_same_placeholders(self):
        self.assertEqual(list(i18n.LANGUAGES)[1:], list(i18n.ORDER))
        for table in i18n.TABLES:
            for german, row in table.items():
                self.assertEqual(len(row), len(i18n.ORDER), german)
                for text in row:
                    self.assertTrue(text.strip(), german)
                    self.assertEqual(_fields(text), _fields(german), (german, text))

    def test_every_wrapped_text_is_translated(self):
        known = {k for table in i18n.TABLES for k in table}
        missing = [f"{f}:{line} {text!r}" for f, line, text in _wrapped_literals() if text not in known]
        self.assertEqual(missing, [], "tr() texts without a translation")

    def test_no_placeholder_is_called_text(self):
        """tr(text, **values): a {text} placeholder would clash with tr's own first argument."""
        for table in i18n.TABLES:
            for german in table:
                self.assertNotIn("text", _fields(german), german)

    def test_no_text_is_in_two_tables(self):
        seen = {}
        for n, table in enumerate(i18n.TABLES):
            for german in table:
                self.assertNotIn(german, seen, german)
                seen[german] = n


class LookupTest(unittest.TestCase):
    def tearDown(self):
        i18n.set_language("de")

    def test_german_is_the_source_and_unknown_texts_stay(self):
        self.assertEqual(i18n.tr("Einstellungen"), "Einstellungen")
        i18n.set_language("en")
        self.assertEqual(i18n.tr("Einstellungen"), "Settings")
        self.assertEqual(i18n.tr("Noch {n} Versuche ohne Wartezeit.", n=3), "3 more tries without waiting.")
        self.assertEqual(i18n.tr("Gibt es nicht"), "Gibt es nicht")
        self.assertEqual(i18n.set_language("xx"), "de")                  # unknown code -> German
        self.assertEqual(i18n.tr_in("tr", "Jetzt neu starten"), "Şimdi yeniden başlat")

    def test_saved_language_in_the_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "l.db"
            self.assertEqual(i18n.saved(db), "en")                       # a new install starts in English
            from compago.storage import profile_store
            profile_store.save_profile("Alt", "", "", db)
            self.assertEqual(i18n.saved(db), "de")                       # set up earlier, no choice: German stays
            i18n.save("es", db)
            self.assertEqual(i18n.use_saved(db), "es")
            self.assertEqual(i18n.tr("Sprache"), "Idioma")
            with self.assertRaises(ValueError):
                i18n.save("xx", db)


class LanguageSettingTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "s.db"
        profile_store.save_profile("Sam", "", "", self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def test_choosing_a_language_saves_it_and_offers_a_restart(self):
        w = MainWindow(db_path=self.db)
        w.show()
        self.addCleanup(w.close)
        w.shell.show_view("settings")
        page = w.pages["settings"]
        page.show_section("general", animate=False)
        self.assertEqual(page.language_box.currentData(), "de")
        self.assertEqual([page.language_box.itemText(i) for i in range(page.language_box.count())],
                         list(i18n.LANGUAGES.values()))
        page.language_box.setCurrentIndex(page.language_box.findData("en"))
        page.language_box.activated.emit(page.language_box.currentIndex())
        self.assertEqual(i18n.saved(self.db), "en")
        self.assertFalse(page.restart_button.isHidden())
        self.assertEqual(page.restart_button.text(), "Restart now")       # already in the new language
        with mock.patch("compago.ui.main_window.QProcess.startDetached", return_value=(True, 1)) as start, \
                mock.patch.object(w, "quit_app") as quit_app:
            page.restart_button.click()
        self.assertTrue(start.called)
        self.assertTrue(str(start.call_args[0][1][0]).endswith("main.py"))
        quit_app.assert_called_once()
        page.choose_language("de")                                         # back to the running language
        self.assertTrue(page.restart_button.isHidden())


if __name__ == "__main__":
    unittest.main()
