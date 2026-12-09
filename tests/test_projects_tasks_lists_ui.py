"""Phase 2: Projekte, Aufgaben (views/edit) and Listen pages, headless, temporary database."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                    # noqa: E402

from compago.core import task_views                                 # noqa: E402
from compago.features.projects.dialog import ProjectDialog          # noqa: E402
from compago.features.tasks.dialog import TaskDialog                # noqa: E402
from compago.storage import (list_store, profile_store, project_store,  # noqa: E402
                             tag_store, task_store)
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()


class _Window(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "phase2.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell = self.window.shell

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()


class ProjectsPageTest(_Window):
    def test_create_open_workspace_add_task_progress(self):
        page = self.window.pages["projects"]
        self.shell.show_view("projects")
        self.assertIn("Noch keine Projekte", page.grid.itemAt(0).widget().text())

        dialog = ProjectDialog(None, self.db, page)
        dialog.name.setText("Solar Motor")
        dialog.deadline.set_value(TODAY)
        self.assertIsNotNone(dialog.save())
        page.refresh()
        pid = dialog.saved_id
        self.assertIn(pid, page.cards)
        self.assertEqual(page.info_label.text(), "1 aktives Projekt")

        QTest.mouseClick(page.cards[pid], __import__("PySide6.QtCore").QtCore.Qt.LeftButton)
        self.assertIs(page.stack.currentWidget(), page.workspace)
        ws = page.workspace
        self.assertEqual(ws.name.text(), "Solar Motor")
        QTest.keyClicks(ws.task_input, "Zelle loeten")  # QTest.keyClicks crashes on umlauts
        QTest.keyClick(ws.task_input, "\r")
        QTest.keyClicks(ws.task_input, "Gehaeuse")
        QTest.keyClick(ws.task_input, "\r")
        self.assertEqual(len(ws.task_rows), 2)
        first = task_store.list_tasks(self.db, project_id=pid)[0]["id"]
        ws.task_rows[first].checkbox.click()
        self.assertEqual(ws.progress.value(), 50)
        self.assertEqual(ws.progress_label.text(), "1 von 2 Aufgaben erledigt")

        ws.toggle_archive()
        self.assertTrue(project_store.get_project(pid, self.db)["archived"])
        ws.back_requested.emit()
        self.assertEqual(page.cards, {})                    # filter "Aktiv" hides it
        page.set_filter("archiv")
        self.assertIn(pid, page.cards)

    def test_open_item_from_shell(self):
        pid = project_store.add_project("Kanal", self.db)
        self.assertTrue(self.shell.open_item("project", pid))
        self.assertEqual(self.shell.current_key(), "projects")
        self.assertEqual(self.window.pages["projects"].workspace.name.text(), "Kanal")


class TasksPageTest(_Window):
    def test_views_search_sort_and_dialog(self):
        pid = project_store.add_project("Video", self.db)
        a = task_store.add_task("Heute schneiden", self.db, due_date=TODAY, priority=1)
        b = task_store.add_task("Gestern posten", self.db, due_date=YESTERDAY, priority=3)
        c = task_store.add_task("Thumbnail", self.db, project_id=pid)
        task_store.set_done(c, True, self.db)

        self.shell.show_view("tasks")
        card = self.window.pages["tasks"].card
        self.assertEqual(card.open_label.text(), "2 offen · 1 überfällig")
        card.set_view("heute")
        self.assertEqual(card.visible_ids(), [a])
        card.set_view("ueberfaellig")
        self.assertEqual(card.visible_ids(), [b])
        card.set_view("erledigt")
        self.assertEqual(card.visible_ids(), [c])
        card.set_view("prioritaet")
        self.assertEqual(card.visible_ids(), [b, a])          # highest first
        card.set_view("projekt")
        self.assertEqual(card.visible_ids(), [c])
        card.set_view("alle")
        card.search.setText("posten")
        self.assertEqual(card.visible_ids(), [b])
        card.search.clear()

        # adding in "Heute" sets today's date, so the task stays visible
        card.set_view("heute")
        new_id = card.add_task("Musik aussuchen")
        self.assertIn(new_id, card.visible_ids())

        dialog = TaskDialog(a, self.db, card)
        dialog.text.setText("Heute fertig schneiden")
        dialog.priority.setCurrentIndex(3)
        dialog.project.setCurrentIndex(dialog.project.findData(pid))
        dialog.tags.setText("schnitt, #video")
        dialog.save()
        t = task_store.get_task(a, self.db)
        self.assertEqual((t["text"], t["priority"], t["project_id"]), ("Heute fertig schneiden", 3, pid))
        self.assertEqual(tag_store.tags_for("task", a, self.db), ["schnitt", "video"])

        dup = card.duplicate(a)
        self.assertEqual(task_store.get_task(dup, self.db)["text"], "Heute fertig schneiden (Kopie)")

    def test_open_item_highlights(self):
        tid = task_store.add_task("Finde mich", self.db)
        self.shell.open_item("task", tid)
        card = self.window.pages["tasks"].card
        self.assertEqual(card.view, "alle")
        self.assertTrue(card.rows[tid].property("selected"))

    def test_pure_views(self):
        tasks = [{"id": 1, "text": "a", "done": False, "due_date": "2026-01-01", "priority": 0},
                 {"id": 2, "text": "b", "done": True, "due_date": "2026-01-01", "priority": 2}]
        self.assertEqual([t["id"] for t in task_views.filter_tasks(tasks, "ueberfaellig",
                                                                   today="2026-02-01")], [1])
        self.assertEqual(task_views.priority_mark(3), "!!!")


if __name__ == "__main__":
    unittest.main()
