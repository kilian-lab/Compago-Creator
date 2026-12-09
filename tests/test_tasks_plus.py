"""Phase 23: subtasks, repeating tasks, Kanban board; parallel database writes."""

import os
import tempfile
import threading
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                     # noqa: E402

from compago.core import task_views                                  # noqa: E402
from compago.features.tasks.dialog import TaskDialog                 # noqa: E402
from compago.features.tasks.view import TasksView                    # noqa: E402
from compago.storage import project_store, tag_store, task_store as ts  # noqa: E402
from compago.ui.qt import application                                # noqa: E402

app = application()


class _Db(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "t.db"

    def tearDown(self):
        self._tmp.cleanup()


class SubtaskTest(_Db):
    def test_project_progress_nesting_delete(self):
        pid = project_store.add_project("P", self.db)
        parent = ts.add_task("Video", self.db, project_id=pid)
        other = ts.add_task("Andere", self.db)
        a = ts.add_task("Schnitt", self.db, parent_id=parent)
        ts.add_task("Ton", self.db, parent_id=parent)
        self.assertEqual(ts.get_task(a, self.db)["project_id"], pid)
        with self.assertRaises(ValueError):
            ts.add_task("zu tief", self.db, parent_id=a)
        ts.set_done(a, True, self.db)
        row = ts.get_task(parent, self.db)
        self.assertEqual((row["sub_done"], row["sub_total"]), (1, 2))
        nested = task_views.nest(task_views.sort_tasks(ts.list_tasks(self.db)))
        self.assertEqual([t["text"] for t in nested], ["Video", "Ton", "Schnitt", "Andere"])
        ts.update_task(parent, self.db, project_id=None)                 # subtasks follow
        self.assertIsNone(ts.get_task(a, self.db)["project_id"])
        copy = ts.duplicate_task(parent, self.db)
        self.assertEqual(len(ts.subtasks(copy, self.db)), 2)
        tag_store.set_tags("task", a, "x", self.db)
        ts.delete_task(copy, self.db)
        ts.delete_task(parent, self.db)
        self.assertEqual([t["id"] for t in ts.list_tasks(self.db)], [other])
        self.assertEqual(tag_store.tags_for("task", a, self.db), [])


class RecurringTest(_Db):
    def test_next_dates(self):
        t = {"recurrence": "monthly", "due_date": "2027-01-31", "recur_anchor": None}
        self.assertEqual(ts.next_due(t, "2027-01-30"), "2027-02-28")
        t = {"recurrence": "monthly", "due_date": "2027-02-28", "recur_anchor": "2027-01-31"}
        self.assertEqual(ts.next_due(t, "2027-02-28"), "2027-03-31")     # the 31st comes back
        t = {"recurrence": "weekly", "due_date": "2027-01-04", "recur_anchor": None}
        self.assertEqual(ts.next_due(t, "2027-02-10"), "2027-02-15")     # late: next Monday ahead
        t = {"recurrence": "yearly", "due_date": "2028-02-29", "recur_anchor": None}
        self.assertEqual(ts.next_due(t, "2028-02-29"), "2029-02-28")
        t = {"recurrence": "daily", "due_date": None, "recur_anchor": None}
        self.assertEqual(ts.next_due(t, "2027-01-01"), "2027-01-02")

    def test_tick_creates_exactly_one_follow_up(self):
        due = date.today().isoformat()
        tid = ts.add_task("Backup", self.db, due_date=due, recurrence="weekly", priority=2)
        ts.add_task("Teil", self.db, parent_id=tid)
        tag_store.set_tags("task", tid, "pc", self.db)
        ts.set_done(tid, True, self.db)
        ts.set_done(tid, True, self.db)                                   # already done: nothing
        ts.set_done(tid, False, self.db)
        ts.set_done(tid, True, self.db)                                   # reopened, done again
        new = [t for t in ts.list_tasks(self.db) if t["text"] == "Backup" and not t["done"]]
        self.assertEqual(len(new), 1)
        self.assertEqual(new[0]["due_date"], (date.today() + timedelta(days=7)).isoformat())
        self.assertEqual((new[0]["priority"], new[0]["sub_total"], new[0]["sub_done"]), (2, 1, 0))
        self.assertEqual(tag_store.tags_for("task", new[0]["id"], self.db), ["pc"])
        once = ts.add_task("Einmal", self.db)
        ts.set_done(once, True, self.db)
        self.assertEqual(sum(t["text"] == "Einmal" for t in ts.list_tasks(self.db)), 1)

    def test_dialog_saves_repeat(self):
        tid = ts.add_task("A", self.db)
        dialog = TaskDialog(tid, self.db)
        dialog.repeat.setCurrentIndex(dialog.repeat.findData("daily"))
        dialog.save()
        self.assertEqual(ts.get_task(tid, self.db)["recurrence"], "daily")


class BoardTest(_Db):
    def test_board_moves_and_list_still_works(self):
        a, b = ts.add_task("A", self.db), ts.add_task("B", self.db)
        view = TasksView(self.db)
        card = view.card
        card.board_button.setChecked(True)
        self.assertEqual(card.board.ids("offen"), [a, b])
        card.board.columns["arbeit"].dropped.emit(a, "arbeit")            # what a drop does
        self.assertEqual(card.board.ids("arbeit"), [a])
        card.move_task(a, "erledigt")
        self.assertTrue(ts.get_task(a, self.db)["done"])
        card.move_task(a, "offen")
        self.assertFalse(ts.get_task(a, self.db)["done"])
        card.add_subtask(b, "Teil von B")
        self.assertEqual(len(card.board.ids("offen")), 3)
        view.open_item(b)                                                 # back to the list, b marked
        self.assertFalse(card.board_button.isChecked())
        self.assertEqual(len(card.visible_ids()), 3)
        view.deleteLater()


class ParallelWriteTest(_Db):
    def test_parallel_database_writes(self):
        ts.add_task("Start", self.db)
        errors = []

        def write(n):
            try:
                for i in range(15):
                    ts.add_task(f"{n}-{i}", self.db)
            except Exception as error:                                    # noqa: BLE001
                errors.append(error)
        threads = [threading.Thread(target=write, args=(n,)) for n in range(4)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        self.assertEqual(errors, [])
        self.assertEqual(len(ts.list_tasks(self.db)), 61)


if __name__ == "__main__":
    unittest.main()
