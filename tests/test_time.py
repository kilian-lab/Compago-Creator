"""Phase 18: Time Tracker (store, report rules, page, Home chip)."""

import os
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import timetrack                                  # noqa: E402
from compago.storage import (database, focus_store, profile_store,  # noqa: E402
                             project_store, task_store, time_store)
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class TimeRulesTest(unittest.TestCase):
    def test_parse_duration(self):
        self.assertEqual(timetrack.parse_duration("1:30"), 5400)
        self.assertEqual(timetrack.parse_duration("90"), 5400)
        self.assertEqual(timetrack.parse_duration("1,5h"), 5400)
        with self.assertRaises(ValueError):
            timetrack.parse_duration("")
        with self.assertRaises(ValueError):
            timetrack.parse_duration("lang")

    def test_week_and_report(self):
        start, end = timetrack.week_of(date(2026, 11, 29))          # a Sunday
        self.assertEqual((start.date(), end.date()), (date(2026, 11, 23), date(2026, 11, 30)))
        mon = datetime(2026, 11, 23, 10).astimezone()
        entries = [{"started_at": mon.isoformat(), "seconds": 3600, "project_name": "A"},
                   {"started_at": (mon + timedelta(days=1)).isoformat(), "seconds": 1800, "project_name": None},
                   {"started_at": (mon - timedelta(days=1)).isoformat(), "seconds": 999, "project_name": "A"}]
        rep = timetrack.report(entries, date(2026, 11, 23))
        self.assertEqual(rep["total"], 5400)                        # last week's entry not counted
        self.assertEqual(rep["projects"], [("A", 3600), ("Ohne Projekt", 1800)])
        self.assertEqual(rep["days"][0], ("Mo 23.11.", 3600))
        self.assertIn("1,0", timetrack.to_csv([dict(entries[0], ended_at=None, source="timer")]))


class TimeStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "t.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_timer_manual_focus(self):
        pid = project_store.add_project("Solar", self.db)
        a = time_store.start(pid, None, "Löten", self.db)
        b = time_store.start(None, None, "", self.db)                  # stops a
        self.assertIsNotNone(time_store.get(a, self.db)["ended_at"])
        self.assertEqual(time_store.running(self.db)["id"], b)
        time_store.stop(self.db)
        self.assertIsNone(time_store.running(self.db))
        start = datetime.now().replace(microsecond=0) - timedelta(hours=3)
        m = time_store.add_manual(start, start + timedelta(minutes=45), self.db, project_id=pid)
        self.assertEqual(time_store.get(m, self.db)["seconds"], 2700)
        with self.assertRaises(ValueError):
            time_store.add_manual(start, start, self.db)
        with self.assertRaises(ValueError):
            time_store.add_manual(start, start + timedelta(hours=30), self.db)
        focus_store.start(pid, 25, self.db)
        focus_store.stop(db_path=self.db)
        since = datetime.now() - timedelta(days=1)
        entries = time_store.entries(self.db, since=since, project_id=pid)
        self.assertEqual(sorted(e["source"] for e in entries), ["focus", "manual", "timer"])
        self.assertEqual(len(time_store.entries(self.db, since=since, include_focus=False)), 3)


class TimePageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "t-ui.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.pid = project_store.add_project("Kanal", self.db)
        self.tid = task_store.add_task("Schnitt", self.db, project_id=self.pid)
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell, self.page = self.window.shell, self.window.pages["time"]
        self.shell.show_view("time")

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def test_timer_manual_report(self):
        self.page.project.setCurrentIndex(self.page.project.findData(self.pid))
        self.assertGreaterEqual(self.page.task.findData(self.tid), 0)            # tasks of that project
        self.page.task.setCurrentIndex(self.page.task.findData(self.tid))
        self.page.toggle_timer()
        self.assertEqual(self.page.toggle.text(), "Stopp")
        with closing(database.connect(self.db)) as conn, conn:                  # pretend 10 minutes passed
            conn.execute("UPDATE time_entries SET started_at = ?",
                         ((datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(timespec="seconds"),))
        self.page._tick()
        self.assertTrue(self.window.home.timer_button.text().startswith("Zeit 0:10"))
        self.page.toggle_timer()
        self.assertFalse(self.window.home.timer_button.isVisibleTo(self.window.home))
        start = datetime.combine(date.today(), datetime.min.time()).replace(hour=7)
        self.assertIsNotNone(self.page.add_manual(start, 3600, self.pid, None, "Skript"))
        self.assertEqual(self.page.report["projects"][0][0], "Kanal")
        self.assertGreaterEqual(self.page.report["total"], 3600 + 600)
        out = self.page.export_csv(str(Path(self._tmp.name) / "z.csv"))
        self.assertIn("Kanal", Path(out).read_text(encoding="utf-8-sig"))
        self.page.set_week(date.today() - timedelta(days=14))
        self.assertEqual(self.page.report["total"], 0)


if __name__ == "__main__":
    unittest.main()
