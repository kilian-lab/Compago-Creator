"""Phase 7: Kalender (rules, store, page), temporary databases."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import calendar as cal                            # noqa: E402
from compago.features.calendar.view import EventDialog              # noqa: E402
from compago.storage import (event_store, profile_store, project_store,  # noqa: E402
                             task_store)
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
D = date.fromisoformat


class CalendarRulesTest(unittest.TestCase):
    def test_recurrence(self):
        self.assertEqual(cal.occurrences({"start_date": "2026-01-31", "recurrence": "monthly"},
                                         "2026-02-01", "2026-04-30"),
                         [D("2026-02-28"), D("2026-03-31"), D("2026-04-30")])
        weekly = {"start_date": "2026-11-02", "recurrence": "weekly", "recur_until": "2026-11-25"}
        self.assertEqual(cal.occurrences(weekly, "2026-11-10", "2026-12-31"),
                         [D("2026-11-16"), D("2026-11-23")])
        self.assertEqual(len(cal.occurrences({"start_date": "2026-11-01", "recurrence": "daily"},
                                             "2026-11-01", "2026-11-07")), 7)
        self.assertEqual(cal.occurrences({"start_date": "2024-02-29", "recurrence": "yearly"},
                                         "2025-01-01", "2025-12-31"), [D("2025-02-28")])
        self.assertEqual(cal.occurrences({"start_date": "2026-11-05"}, "2026-11-06", "2026-11-30"), [])

    def test_entries_grid_titles(self):
        out = cal.entries("2026-11-01", "2026-11-30",
                          events=[{"id": 1, "title": "Dreh", "start_date": "2026-11-10", "start_time": "09:30"}],
                          tasks=[{"id": 2, "text": "Skript", "due_date": "2026-11-10", "done": False},
                                 {"id": 3, "text": "Alt", "due_date": "2026-11-10", "done": True}],
                          projects=[{"id": 4, "name": "Solar", "deadline": "2026-11-10", "status": "aktiv"}])
        self.assertEqual([e["kind"] for e in out[D("2026-11-10")]], ["project", "task", "event"])
        self.assertEqual(cal.label(out[D("2026-11-10")][2]), "09:30 Dreh")
        grid = cal.month_grid(2026, 11)
        self.assertEqual((len(grid), grid[0][0], grid[0][0].weekday()), (6, D("2026-10-26"), 0))
        self.assertEqual(cal.title_for("month", "2026-11-29"), "November 2026")
        self.assertEqual(cal.shift("month", D("2026-01-31"), 1), D("2026-02-01"))
        self.assertEqual(cal.shift("week", D("2026-11-29"), -1), D("2026-11-22"))


class EventStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "cal.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_crud_range_validation(self):
        pid = project_store.add_project("Kanal", self.db)
        a = event_store.add_event("Dreh", "2026-11-10", self.db, start_time="09:00", end_time="11:00",
                                  project_id=pid, reminder_minutes=30)
        b = event_store.add_event("Team-Call", "2026-10-01", self.db, recurrence="weekly")
        event_store.add_event("Alt", "2026-01-01", self.db)
        ids = [e["id"] for e in event_store.list_events(self.db, "2026-11-01", "2026-11-30")]
        self.assertEqual(sorted(ids), [a, b])                          # repeating one included
        self.assertEqual([e["id"] for e in event_store.list_events(self.db, project_id=pid)], [a])
        event_store.move_event(a, "2026-11-12", self.db)
        self.assertEqual(event_store.get_event(a, self.db)["start_date"], "2026-11-12")
        with self.assertRaises(ValueError):
            event_store.add_event("X", "2026-11-10", self.db, start_time="25:00")
        with self.assertRaises(ValueError):
            event_store.update_event(a, self.db, end_time="08:00")    # before start
        with self.assertRaises(ValueError):
            event_store.add_event(" ", "2026-11-10", self.db)
        project_store.delete_project(pid, self.db)
        self.assertIsNone(event_store.get_event(a, self.db)["project_id"])
        self.assertTrue(event_store.delete_event(b, self.db))


class CalendarPageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "cal-ui.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.today = date.today()
        self.task = task_store.add_task("Upload", self.db, due_date=self.today.isoformat())
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell, self.page = self.window.shell, self.window.pages["calendar"]

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def test_month_week_day_and_deadlines(self):
        self.shell.show_view("calendar")
        self.assertEqual(self.page.period.text(), cal.title_for("month", self.today))
        self.assertIn(self.today, self.page.cells)
        self.assertEqual(self.page.entries[self.today][0]["id"], self.task)      # task deadline shown
        self.page.go_to(self.today, "week")
        self.assertEqual(len(self.page.cells), 7)
        self.page.go_to(self.today, "day")
        self.assertEqual(list(self.page.cells), [self.today])

    def test_dialog_create_move_open(self):
        dialog = EventDialog(None, self.db, self.page, day=self.today)
        dialog.title.setText("Dreh Folge 3")
        dialog.repeat.setCurrentIndex(dialog.repeat.findData("daily"))
        dialog.until.set_value((self.today + timedelta(days=2)).isoformat())
        event_id = dialog.save()
        self.page.go_to(self.today, "week")
        days_with_event = [d for d, es in self.page.entries.items() if any(e["kind"] == "event" for e in es)]
        self.assertEqual(len(days_with_event), len([d for d in cal.week_days(self.today)
                                                    if self.today <= d <= self.today + timedelta(days=2)]))
        tomorrow = self.today + timedelta(days=1)
        self.page.move_entry("task", self.task, tomorrow)                       # drag & drop
        self.assertEqual(task_store.get_task(self.task, self.db)["due_date"], tomorrow.isoformat())
        self.shell.open_item("event", event_id)
        self.assertEqual((self.shell.current_key(), self.page.view), ("calendar", "day"))
        self.page.open_entry({"kind": "task", "id": self.task})
        self.assertEqual(self.shell.current_key(), "tasks")

    def test_home_shows_todays_events(self):
        event_store.add_event("Call", self.today.isoformat(), self.db, start_time="15:00")
        board = self.window.home.dashboard                     # Phase 55: "Creator" comes first; "Heute" is on Standard
        board.switch([b["name"] for b in board.state["boards"]].index("Standard"))
        self.shell.show_view("tasks")
        self.shell.show_view("home")
        rows = self.window.home.today_card.rows
        self.assertEqual((rows[0][0], rows[0][1], rows[0][2]), ("Call", "15:00", "event"))


if __name__ == "__main__":
    unittest.main()
