"""v0.67.11: the app stuttered "here and there", most of all on the calendar (temporary databases).

- every drift step of the backdrop repaints the whole window; where that costs too much the
  drift slows down or stands still (measured per page)
- calendar days are painted pictures (no styled frame + label per entry), made once
- a page shown for the first time has its layouts settled before its picture is taken
- the project grid is built once per refresh, removed widgets are never painted again
"""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QPoint, Qt, QTimer              # noqa: E402
from PySide6.QtTest import QTest                                       # noqa: E402
from PySide6.QtWidgets import QLabel                                   # noqa: E402

from compago.storage import event_store, profile_store, project_store, task_store   # noqa: E402
from compago.ui import glass                                           # noqa: E402
from compago.ui.main_window import MainWindow                          # noqa: E402
from compago.ui.qt import application                                  # noqa: E402

app = application()


def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class SpeedTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "speed.db"
        profile_store.save_profile("Test", "Kreativ", "Mehr Videos", self.db)
        self.today = date.today()
        self.event = event_store.add_event("Dreh", self.today.isoformat(), self.db, start_time="09:00",
                                           end_time="10:00")
        self.task = task_store.add_task("Upload", self.db, due_date=self.today.isoformat())
        task_store.add_task("Weit weg", self.db, due_date=(self.today + timedelta(days=400)).isoformat())
        self.window = MainWindow(db_path=self.db)
        self.window._greeting_handled = True
        self.window.resize(1400, 900)
        self.window.show()
        self.shell = self.window.shell

    def tearDown(self):
        self.window.close()
        spin(50)
        self._tmp.cleanup()

    # --- backdrop drift ------------------------------------------------------------------
    def test_drift_slows_down_or_stands_still_where_it_costs_too_much(self):
        backdrop = self.window.backdrop
        backdrop.set_fps(8, "cheap")
        for ms in (5, 6, 5):
            backdrop._measured(ms)
        self.assertIsNone(backdrop.drift_verdict())               # cheap: drifts as asked
        self.assertEqual(backdrop._timer.interval(), 125)
        backdrop.set_fps(8, "medium")
        for ms in (24, 200, 24):                                   # one hiccup is no verdict
            backdrop._measured(ms)
        self.assertEqual(backdrop.drift_verdict(), int(24 / glass.DRIFT_SHARE))
        self.assertEqual(backdrop._timer.interval(), 200)          # slower: ~12 % of the time
        self.assertTrue(backdrop.is_running())
        backdrop.set_fps(8, "heavy")
        for ms in (50, 45, 60):
            backdrop._measured(ms)
        self.assertEqual(backdrop.drift_verdict(), "still")
        self.assertFalse(backdrop.is_running())                    # the scene stands still
        backdrop.set_fps(8, "cheap")                               # back on a cheap page: drifts again
        backdrop.set_animated(True)
        self.assertTrue(backdrop.is_running())
        backdrop.set_fps(8, "heavy")                               # remembered, not measured again
        self.assertFalse(backdrop.is_running())
        backdrop.refresh_theme()                                   # new look: measured again
        self.assertIsNone(backdrop.drift_verdict())

    def test_a_drift_step_is_measured(self):
        backdrop = self.window.backdrop
        backdrop.set_fps(8, "probe")
        from compago.ui import motion
        for _ in range(100):
            if not motion.busy():
                break
            spin(20)
        backdrop._costs.clear()          # the drift timer may already have stepped while we waited
        backdrop._tick()
        self.assertEqual(len(backdrop._costs), 1)
        self.assertGreater(backdrop._costs[0], 0)

    # --- calendar ------------------------------------------------------------------------
    def test_calendar_days_are_painted_once(self):
        self.shell.show_view("calendar")
        page = self.shell.pages["calendar"]
        spin(50)
        cell = page.cells[self.today]
        self.assertEqual(cell.findChildren(QLabel), [])            # no frame + label per entry
        self.assertEqual([e["id"] for e in cell.entries], [self.task, self.event])
        cell.grab()                                                # paints it (a transition may cover it)
        picture = cell._picture
        cell.grab()
        self.assertIs(cell._picture, picture)                      # nothing changed: same picture
        cell.set_selected(True)
        cell.grab()
        self.assertIsNot(cell._picture, picture)                   # selected: painted again

    def test_calendar_click_opens_and_drag_target_moves(self):
        self.shell.show_view("calendar")
        page = self.shell.pages["calendar"]
        spin(50)
        cell = page.cells[self.today]
        opened = []
        page.open_requested.connect(lambda kind, item_id: opened.append((kind, item_id)))
        rect = next(r for r, i in cell._layout() if i == 0)        # the task deadline
        QTest.mouseClick(cell, Qt.LeftButton, pos=rect.center())
        self.assertEqual(opened, [("task", self.task)])
        self.assertEqual(cell._entry_at(QPoint(2, 2)), None)
        QTest.mouseClick(cell, Qt.LeftButton, pos=QPoint(cell.width() - 4, cell.height() - 4))
        self.assertEqual(page.current, self.today)                 # empty part: selects the day
        self.assertTrue(cell.property("selected"))
        page.move_entry("task", self.task, self.today + timedelta(days=1))
        self.assertEqual(task_store.get_task(self.task, self.db)["due_date"],
                         (self.today + timedelta(days=1)).isoformat())

    def test_calendar_loads_only_tasks_due_in_view(self):
        due = task_store.list_tasks(self.db, due_from=self.today.isoformat(),
                                    due_to=self.today.isoformat())
        self.assertEqual([t["id"] for t in due], [self.task])
        self.assertEqual(len(task_store.list_tasks(self.db)), 2)

    def test_day_view_hint_when_empty(self):
        self.shell.show_view("calendar")
        page = self.shell.pages["calendar"]
        empty = self.today + timedelta(days=3)
        page.go_to(empty, "day")
        self.assertTrue(page.cells[empty].empty_text)

    # --- first open, rebuilds --------------------------------------------------------------
    def test_project_grid_is_built_once_per_refresh(self):
        for i in range(6):
            project_store.add_project(f"Projekt {i}", self.db)
        page = self.shell.pages["projects"]
        calls = []
        original = page._fill_grid
        page._fill_grid = lambda: (calls.append(1), original())
        page.refresh()
        self.assertEqual(calls, [1])
        old = list(page.cards.values())
        page.refresh()
        self.assertTrue(all(not card.isVisible() for card in old))   # never painted again

    def test_first_open_lays_out_before_the_picture(self):
        for i in range(12):
            project_store.add_project(f"Projekt {i}", self.db)
        from compago.ui import motion
        seen = []
        original = motion._Cover.__init__

        def spy(cover, target, backdrop, fade=False):
            cards = list(target.cards.values()) if hasattr(target, "cards") else []
            seen.extend(card.geometry().topLeft() for card in cards)
            original(cover, target, backdrop, fade)
        motion._Cover.__init__ = spy
        try:
            self.shell.show_view("projects")
        finally:
            motion._Cover.__init__ = original
        if seen:                                                   # motion may be off in the test run
            self.assertGreater(len(set((p.x(), p.y()) for p in seen)), 1)   # not all at 0,0


if __name__ == "__main__":
    unittest.main()
