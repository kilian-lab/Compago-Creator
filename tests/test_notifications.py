"""Phase 8: notifications (reminder rules, store, notifier, toast, page)."""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import reminders                                  # noqa: E402
from compago.storage import (event_store, notification_store,      # noqa: E402
                             profile_store, project_store, task_store)
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class ReminderRulesTest(unittest.TestCase):
    NOW = datetime(2026, 11, 29, 9, 45)

    def test_event_reminders(self):
        events = [{"id": 1, "title": "Dreh", "start_date": "2026-11-29", "start_time": "10:00",
                   "reminder_minutes": 30},
                  {"id": 2, "title": "Später", "start_date": "2026-11-29", "start_time": "12:00",
                   "reminder_minutes": 10},
                  {"id": 3, "title": "Ganztag", "start_date": "2026-11-29", "reminder_minutes": 0},
                  {"id": 4, "title": "Ohne", "start_date": "2026-11-29", "start_time": "09:50"},
                  {"id": 5, "title": "Serie", "start_date": "2026-11-22", "start_time": "09:40",
                   "recurrence": "weekly", "reminder_minutes": 0}]
        keys = [c["key"] for c in reminders.due(self.NOW, events)]
        self.assertEqual(keys, ["event:1:2026-11-29", "event:3:2026-11-29", "event:5:2026-11-29"])
        late = reminders.due(datetime(2026, 11, 30, 9, 0), events[:1])
        self.assertEqual(late, [])                                         # > 12 h late: dropped

    def test_tasks_projects_disk(self):
        tasks = [{"id": 1, "text": "Heute", "done": False, "due_date": "2026-11-29"},
                 {"id": 2, "text": "Alt", "done": False, "due_date": "2026-11-20"},
                 {"id": 3, "text": "Fertig", "done": True, "due_date": "2026-11-29"}]
        projects = [{"id": 7, "name": "Solar", "deadline": "2026-12-01", "status": "aktiv"},
                    {"id": 8, "name": "Weit", "deadline": "2027-01-01", "status": "aktiv"},
                    {"id": 9, "name": "Vorbei", "deadline": "2026-11-01", "status": "aktiv"}]
        out = reminders.due(self.NOW, tasks=tasks, projects=projects, free_gb=4)
        self.assertEqual([(c["category"], c["body"]) for c in out], [
            ("aufgabe", "Heute fällig"), ("aufgabe", "Überfällig seit 20.11."),
            ("projekt", "Deadline in 2 Tagen"), ("projekt", "Deadline überschritten"),
            ("system", "Nur noch 4 GB frei auf dem Systemlaufwerk")])


class NotificationStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "n.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_dedupe_read_clear_prefs(self):
        a = notification_store.add("aufgabe", "X", self.db, dedupe_key="k1")
        self.assertIsNone(notification_store.add("aufgabe", "X", self.db, dedupe_key="k1"))
        notification_store.add("system", "Y", self.db)
        self.assertEqual(notification_store.unread_count(self.db), 2)
        notification_store.mark_read(a, self.db)
        self.assertEqual([n["title"] for n in notification_store.list_notifications(self.db, True)], ["Y"])
        self.assertEqual(notification_store.clear_read(self.db), 1)
        self.assertEqual(len(notification_store.list_notifications(self.db)), 1)
        self.assertIsNone(notification_store.add("aufgabe", "X", self.db, dedupe_key="k1"))   # still used
        notification_store.set_pref("system", False, self.db)
        self.assertIsNone(notification_store.add("system", "Z", self.db))                  # switched off
        self.assertEqual(notification_store.mark_all_read(self.db), 1)
        with self.assertRaises(ValueError):
            notification_store.add("party", "?", self.db)


class NotifierUiTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "n-ui.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.task = task_store.add_task("Upload", self.db, due_date=date.today().isoformat())
        soon = (datetime.now() + timedelta(minutes=5)).strftime("%H:%M")
        self.event = None
        if soon > datetime.now().strftime("%H:%M"):                       # not across midnight
            self.event = event_store.add_event("Call", date.today().isoformat(), self.db,
                                               start_time=soon, reminder_minutes=10)
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell = self.window.shell

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def test_check_toast_page_and_open(self):
        new = self.shell.notifier.check()
        kinds = sorted(r["item_type"] for r in new if r["item_type"])
        self.assertIn("task", kinds)
        if self.event:
            self.assertIn("event", kinds)
        self.assertEqual(self.shell.notifier.check(), [])                   # nothing twice
        self.assertTrue(self.shell.toast.isVisible())
        self.assertTrue(self.window.home.unread_button.isVisible())

        page = self.window.pages["notifications"]
        self.shell.show_view("notifications")
        self.assertEqual(len(page.rows), len(new))
        task_row = next(r for r in new if r["item_type"] == "task")
        page.activate(task_row)
        self.assertEqual(self.shell.current_key(), "tasks")
        self.assertIsNotNone(notification_store.get(task_row["id"], self.db)["read_at"])

        self.shell._toast_clicked(new[-1])
        page.mark_all_read()
        self.assertFalse(self.window.home.unread_button.isVisible())

    def test_toast_can_be_switched_off(self):
        notification_store.set_pref("toast", False, self.db)
        self.shell.notifier.check()
        self.assertIsNone(self.shell.toast)


if __name__ == "__main__":
    unittest.main()
