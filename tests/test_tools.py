"""Phase 55: Werkzeuge - text check, title templates, description, hashtag sets."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QGuiApplication                                  # noqa: E402

from compago.core import creator_tools as tools                           # noqa: E402
from compago.features.writing.view import ToolsView                         # noqa: E402
from compago.ui.qt import application                                     # noqa: E402

app = application()


class CreatorToolsTest(unittest.TestCase):
    def test_titles_and_hashtags(self):
        self.assertEqual(tools.title_ideas("  "), [])
        ideas = tools.title_ideas("Licht  für YouTube")
        self.assertEqual(len(ideas), len(tools.TITLE_TEMPLATES))
        self.assertTrue(all("Licht für YouTube" in i for i in ideas))
        self.assertEqual(tools.extract_hashtags("#a text #B, #b und #c_d"), ["#a", "#B", "#c_d"])

    def test_fit_report(self):
        report = dict((p.id, rows) for p, rows in tools.fit_report("t" * 120, "x" * 300, ["#a"] * 31))
        self.assertNotIn("other", report)
        x = report["x"]
        self.assertEqual(x, [("Text", 300, 280, False)])
        yt = {r[0]: r[3] for r in report["youtube"]}
        self.assertEqual(yt, {"Titel": False, "Text": True})
        self.assertFalse(dict((r[0], r[3]) for r in report["instagram"])["Hashtags"])

    def test_chapters_and_description(self):
        chapters = tools.parse_chapters("0:00 Intro\nkein Kapitel\n1:02:03 Ende\n0:45 Teil")
        self.assertEqual(chapters, [(0, "Intro"), (45, "Teil"), (3723, "Ende")])
        self.assertEqual(tools.chapter_problems(chapters), [])
        problems = tools.chapter_problems([(5, "a"), (10, "b")])
        self.assertEqual(len(problems), 3)                       # not at 0:00, too few, too short
        text = tools.build_description("Hook", "", "0:00 A\n1:00 B", "a.de\n\n b.de ", "x, #y")
        self.assertEqual(text, "Hook\n\nKapitel:\n0:00 A\n1:00 B\n\na.de\nb.de\n\n#x #y")
        self.assertEqual(tools.stamp(3723), "1:02:03")

    def test_hashtag_sets(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            self.assertEqual(tools.load_sets(db), {})
            tools.save_set(" Setup ", "setup, #desk", db)
            self.assertEqual(tools.load_sets(db), {"Setup": "#setup #desk"})
            tools.save_set("Setup", "", db)                       # empty set = removed
            self.assertEqual(tools.load_sets(db), {})
            with self.assertRaises(ValueError):
                tools.save_set("  ", "#a", db)


class ToolsViewTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "t.db"
        self.page = ToolsView(self.db)

    def tearDown(self):
        self.page.deleteLater()
        self._tmp.cleanup()

    def test_live_check_and_copy(self):
        self.page.check_text.setPlainText("y" * 281)
        self.assertFalse(self.page.fits["x"])
        self.assertTrue(self.page.fits["youtube"])
        self.page.show_mode("titles")
        self.page.topic.setText("Kamera")
        self.assertEqual(self.page.title_rows.count() - 1, len(tools.TITLE_TEMPLATES))
        self.page.show_mode("description")
        self.page.d_hook.setPlainText("Hallo")
        self.page.d_chapters.setPlainText("0:05 Start")
        self.assertEqual(self.page.d_result.toPlainText(), "Hallo\n\nKapitel:\n0:05 Start")
        self.assertIn("0:00", self.page.d_problems.text())

    def test_sets_in_page(self):
        self.page.show_mode("hashtags")
        self.page.set_name.setText("Shorts")
        self.page.set_tags.setPlainText("#shorts tipps")
        self.page.save_set()
        self.assertEqual(self.page.info_label.text(), "1 Hashtag-Sets")
        QGuiApplication.clipboard().clear()
        row = self.page.set_rows.itemAt(0).widget()
        copy_button = [b for b in row.findChildren(type(self.page.mode_buttons["check"])) if b.text() == "Kopieren"][0]
        copy_button.click()
        self.assertEqual(QGuiApplication.clipboard().text(), "#shorts #tipps")


if __name__ == "__main__":
    unittest.main()
