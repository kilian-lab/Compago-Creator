"""Phase 10: Focus Mode (rules, store, page, shell integration)."""

import os
import tempfile
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import focus                                       # noqa: E402
from compago.storage import (database, focus_store, note_store,     # noqa: E402
                             notification_store, profile_store, project_store, task_store)
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402

app = application()


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


class FocusRulesTest(unittest.TestCase):
    def test_clock_duration_timer(self):
        self.assertEqual(focus.clock(754), "12:34")
        self.assertEqual(focus.clock(3725), "1:02:05")
        self.assertEqual(focus.clock(-5), "00:00")
        self.assertEqual(focus.duration(7500), "2 Std. 5 Min.")
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        started = iso(now - timedelta(minutes=20))
        self.assertEqual(focus.timer_state({"started_at": started, "planned_minutes": 25}, now), ("05:00", False))
        self.assertEqual(focus.timer_state({"started_at": started, "planned_minutes": 10}, now)[1], True)
        self.assertEqual(focus.timer_state({"started_at": started, "planned_minutes": None}, now), ("20:00", False))

    def test_stats(self):
        today = date.today()
        at = datetime.combine(today, datetime.min.time()).replace(hour=10).astimezone()
        sessions = [{"started_at": iso(at), "seconds": 1800, "project_name": "Solar"},
                    {"started_at": iso(at - timedelta(days=30)), "seconds": 999, "project_name": "Alt"}]
        s = focus.stats(sessions, today)
        self.assertEqual((s["today"], s["week"], s["projects"]), (1800, 1800, {"Solar": 1800}))
        self.assertEqual(s["days"][today], 1800)


class FocusStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "f.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_one_running_session(self):
        pid = project_store.add_project("Solar", self.db)
        a = focus_store.start(pid, 25, self.db)
        self.assertEqual(focus_store.active(self.db)["project_name"], "Solar")
        b = focus_store.start(None, None, self.db)                      # ends a
        self.assertIsNotNone(focus_store.get(a, self.db)["ended_at"])
        done = focus_store.stop(db_path=self.db)
        self.assertEqual(done["id"], b)
        self.assertIsNone(focus_store.active(self.db))
        self.assertIsNone(focus_store.stop(db_path=self.db))
        self.assertEqual(len(focus_store.sessions(self.db, project_id=pid)), 1)


class FocusPageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "f-ui.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.pid = project_store.add_project("Solar", self.db, deadline=date.today().isoformat())
        self.task = task_store.add_task("Zelle loeten", self.db, project_id=self.pid)
        self.note = note_store.add_note("Messwerte", "", self.db, project_id=self.pid)
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell, self.page = self.window.shell, self.window.pages["focus"]

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def test_session_shows_project_and_restores(self):
        self.shell.show_view("projects")
        self.shell.show_view("focus")
        self.page.start(self.pid, 25, distraction_free=True)
        self.assertEqual(self.page.stack.currentIndex(), 1)
        self.assertEqual(self.page.session_project.text(), "Solar")
        self.assertIn(self.task, self.page.task_rows)
        self.assertGreaterEqual(self.page.deadlines.count, 1)
        self.assertFalse(self.shell.rail.buttons["tasks"].isVisibleTo(self.shell.rail))   # distraction-free
        self.assertTrue(self.shell.rail.buttons["focus"].isVisibleTo(self.shell.rail))
        self.assertTrue(self.window.home.focus_button.text().startswith("Fokus "))

        self.page.task_rows[self.task].checkbox.click()                  # tick off while focusing
        self.assertTrue(task_store.get_task(self.task, self.db)["done"])

        self.page.stop()
        self.assertEqual(self.shell.current_key(), "projects")           # back where you were
        self.assertTrue(self.shell.rail.buttons["tasks"].isVisibleTo(self.shell.rail))
        self.assertFalse(self.window.home.focus_button.isVisibleTo(self.window.home))
        self.assertIn("Heute:", self.page.stats_today.text())
        self.assertEqual(self.page.history.count, 1)

    def test_timer_end_creates_notification(self):
        self.page.start(self.pid, 1)
        with closing(database.connect(self.db)) as conn, conn:           # pretend 2 minutes passed
            conn.execute("UPDATE focus_sessions SET started_at = ?",
                         (iso(datetime.now(timezone.utc) - timedelta(minutes=2)),))
        self.page._tick()
        self.page._tick()                                                 # only once
        titles = [n["title"] for n in notification_store.list_notifications(self.db)]
        self.assertEqual(titles.count("Fokus-Zeit vorbei"), 1)
        self.assertTrue(self.shell.toast.isVisible())


if __name__ == "__main__":
    unittest.main()
