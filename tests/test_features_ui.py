"""Headless tests for the small features that used to live in the Studio view
(Aufgaben, Schnellstart) plus shared helpers. The YouTube-Pipeline has its own file."""

import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                    # noqa: E402
from PySide6.QtWidgets import QApplication                          # noqa: E402

from compago.core.timetext import format_date, greeting_for         # noqa: E402
from compago.features import FEATURES, RAIL_FEATURES                               # noqa: E402
from compago.features.quickstart.view import monogram               # noqa: E402
from compago.storage import launcher_store, profile_store, task_store  # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402

from compago.ui.qt import application              # noqa: E402

app = application()      # creates the QApplication with a clean shutdown


class FeaturePagesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "features.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window.show()

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def test_rail_has_home_plus_one_button_per_feature(self):
        rail = self.window.shell.rail
        self.assertEqual(list(rail.buttons), ["home"] + [f.id for f in RAIL_FEATURES])
        for f in RAIL_FEATURES:
            self.assertEqual(rail.buttons[f.id].accessibleName(), f.title)
        self.assertNotIn("studio", rail.buttons)                # the Studio view is gone

    def test_tasks_add_and_tick(self):
        self.window.shell.show_view("tasks")
        tasks = self.window.pages["tasks"].card
        QTest.keyClicks(tasks.input, "Thumbnail machen")
        QTest.keyClick(tasks.input, "\r")
        saved = task_store.list_tasks(self.db)
        self.assertEqual(saved[0]["text"], "Thumbnail machen")
        self.assertFalse(saved[0]["done"])
        self.assertEqual(tasks.open_label.text(), "1 offen")

        tasks.checkboxes[saved[0]["id"]].click()          # a real click on the checkbox
        self.assertTrue(task_store.list_tasks(self.db)[0]["done"])
        self.assertEqual(tasks.open_label.text(), "0 offen")

    def test_quickstart_add_and_remove(self):
        self.window.shell.show_view("quickstart")
        qs = self.window.pages["quickstart"].card
        qs.add_launcher("DaVinci Resolve", r"C:\nirgendwo\Resolve.exe")
        self.assertEqual(qs.grid.count(), 1)
        self.assertTrue(qs.empty_label.isHidden())
        lid = launcher_store.list_launchers(self.db)[0]["id"]
        qs.remove(lid)
        self.assertEqual(launcher_store.list_launchers(self.db), [])

    def test_helpers(self):
        self.assertEqual(monogram("DaVinci Resolve"), "DR")
        self.assertEqual(monogram("obs64"), "OB")
        self.assertEqual(greeting_for(8), "Guten Morgen")
        self.assertEqual(greeting_for(14), "Guten Tag")
        self.assertEqual(greeting_for(21), "Guten Abend")
        self.assertEqual(format_date(datetime(2026, 11, 28, 19, 54)),
                         "Samstag, 28. November 2026 · 19:54")


if __name__ == "__main__":
    unittest.main()
