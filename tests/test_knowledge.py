"""Phase 28: ideas, links between modules, history, task extras."""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import reminders                                    # noqa: E402
from compago.features.ideas.view import IdeaDialog                   # noqa: E402
from compago.features.tasks.dialog import TaskDialog                 # noqa: E402
from compago.storage import (activity_store, content_store as cs, event_store, file_store,  # noqa: E402
                             inbox_store, link_store, note_store as ns, profile_store, project_store,
                             tag_store, task_store as ts)
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from compago.ui.widgets.linking import SOURCES, HistoryDialog, LinkPicker, LinksDialog   # noqa: E402
from tools.load_data import fill                                     # noqa: E402

app = application()


class _Db(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "k.db"
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)

    def tearDown(self):
        self._tmp.cleanup()


class _Window(_Db):
    def setUp(self):
        super().setUp()
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell = self.window.shell

    def tearDown(self):
        self.window.close()
        app.processEvents()
        super().tearDown()


class IdeasTest(_Db):
    def test_general_ideas_stay_out_of_the_pipeline(self):
        v = cs.add_item("Video", db_path=self.db)
        i = cs.add_idea(self.db, title="Solarhut", category="Technik", priority=2)
        self.assertEqual([x["id"] for x in cs.list_items(self.db)], [v])
        self.assertEqual({x["id"] for x in cs.list_ideas(self.db)}, {v, i})
        cs.move_item(v, +1, self.db)
        self.assertEqual([x["id"] for x in cs.list_ideas(self.db)], [i])
        self.assertEqual(cs.idea_categories(self.db), ["Technik"])
        for bad in ({"title": " "}, {"priority": 9}, {"kind": "x"}):
            with self.assertRaises(ValueError):
                cs.update_item(i, self.db, **bad)

    def test_convert_keeps_links_and_does_not_double(self):
        i = cs.add_idea(self.db, title="Solarhut", description="Text", category="Technik", priority=3)
        p = cs.convert_idea(i, "project", self.db)
        self.assertEqual(cs.convert_idea(i, "project", self.db), p)
        row = project_store.get_project(p, self.db)
        self.assertEqual((row["name"], row["description"], row["category"], row["status"]),
                         ("Solarhut", "Text", "Technik", "idee"))
        self.assertTrue(cs.get_item(i, self.db)["archived"])
        self.assertEqual(link_store.connected("project", p, self.db)[0]["type"], "idea")
        t = cs.convert_idea(cs.add_idea(self.db, title="Kurz"), "task", self.db)
        self.assertEqual(ts.get_task(t, self.db)["text"], "Kurz")

    def test_delete_forgets_links_and_tags(self):
        i = cs.add_idea(self.db, title="Weg")
        n = ns.add_note("N", "", self.db)
        link_store.add_link("idea", i, "note", n, db_path=self.db)
        tag_store.set_tags("idea", i, "x", self.db)
        cs.delete_item(i, self.db)
        self.assertEqual(link_store.all_links(self.db), [])
        self.assertEqual(tag_store.tags_for("idea", i, self.db), [])


class LinkTest(_Db):
    def test_every_type_can_be_picked(self):
        fill(self.db, "small", file_dir=self.dir / "files")
        cs.add_idea(self.db, title="Idee")
        picker = LinkPicker(self.db)
        for i, kind in enumerate(SOURCES):
            picker.kind.setCurrentIndex(i)
            self.assertIsNotNone(picker.chosen(), kind)
            self.assertEqual(picker.chosen()[0], kind)
        picker.search.setText("gibt es nicht xyz")
        self.assertIsNone(picker.chosen())

    def test_task_with_note_and_file(self):
        t = ts.add_task("Schneiden", self.db)
        n = ns.add_note("Ablauf", "", self.db)
        path = self.dir / "clip.mp4"
        path.write_bytes(b"x")
        dialog = LinksDialog("task", t, self.db)
        dialog.add(("note", n))
        picker = LinkPicker(self.db, types=("file",))
        picker.pick_file(str(path))
        dialog.add(picker.chosen())
        self.assertEqual({e["type"] for e in dialog.entries}, {"note", "file"})
        self.assertEqual(link_store.connected("note", n, self.db)[0]["title"], "Schneiden")   # backlink
        opened = []
        dialog.open_requested.connect(lambda k, i: opened.append((k, i)))
        dialog._open(dialog.list.item(0))
        self.assertEqual(opened, [("note", n)])
        dialog.list.setCurrentRow(0)
        dialog.remove()
        self.assertEqual([e["type"] for e in dialog.entries], ["file"])
        self.assertIsNotNone(ns.get_note(n, self.db))                 # only the link is gone

    def test_links_written_in_a_text_are_not_removed_here(self):
        a = ns.add_note("A", "[[B]]", self.db)
        ns.add_note("B", "", self.db)
        ns.update_note(a, self.db, body="[[B]] neu")
        dialog = LinksDialog("note", a, self.db)
        dialog.list.setCurrentRow(0)
        dialog.remove()
        self.assertEqual(len(dialog.entries), 1)


class TaskExtrasTest(_Db):
    def test_category_reminder_history(self):
        t = ts.add_task("Anrufen", self.db)
        d = TaskDialog(t, self.db)
        d.category.setText("Privat")
        d.remind.setChecked(True)
        d.save()
        row = ts.get_task(t, self.db)
        self.assertEqual(row["category"], "Privat")
        at = datetime.fromisoformat(row["remind_at"])
        self.assertEqual(reminders.due(at - timedelta(minutes=1), tasks=[row]), [])
        due = reminders.due(at, tasks=[row])
        self.assertEqual((due[0]["item_type"], due[0]["item_id"]), ("task", t))
        self.assertEqual(reminders.due(at + timedelta(hours=13), tasks=[row]), [])
        self.assertEqual(reminders.due(at, tasks=[dict(row, done=True)]), [])
        again = TaskDialog(t, self.db)
        self.assertTrue(again.remind.isChecked())
        again.save()
        self.assertEqual(ts.get_task(t, self.db)["remind_at"], row["remind_at"])
        again.remind.setChecked(False)
        again.save()
        self.assertIsNone(ts.get_task(t, self.db)["remind_at"])
        ts.update_task(t, self.db, priority=3)
        history = HistoryDialog("task", t, self.db)
        self.assertIn("Priorität: 0 → 3", history.list.item(0).text())
        self.assertIn("angelegt", history.list.item(history.list.count() - 1).text())

    def test_project_changes_are_named(self):
        p = project_store.add_project("P", self.db)
        project_store.update_project(p, self.db, status="fertig", deadline="2027-01-05")
        detail = activity_store.recent(1, "project", p, self.db)[0]["detail"]
        self.assertIn("Status: Aktiv → Fertig", detail)
        self.assertIn("Deadline: – → 2027-01-05", detail)


class PagesTest(_Window):
    def test_ideas_page(self):
        self.shell.show_view("ideas")
        page = self.window.pages["ideas"]
        a = page.add("Solarhut")
        d = IdeaDialog(None, self.db)
        d.title.setText("Video-Idee")
        d.category.setText("Kanal")
        d.priority.setCurrentIndex(3)
        d.kind.setCurrentIndex(1)
        d.tags.setText("kurz")
        b = d.save()
        page.refresh()
        self.assertEqual(page.ids(), [b, a])
        self.assertIn("#kurz", page.list.item(0).text())
        self.assertEqual(len(cs.list_items(self.db)), 1)              # the video is in the pipeline, too
        page.category.setCurrentIndex(page.category.findData("Kanal"))
        self.assertEqual(page.ids(), [b])
        page.category.setCurrentIndex(0)
        page.search.setText("solar")
        self.assertEqual(page.ids(), [a])
        page.search.clear()
        t = page.convert(a, "task")
        self.assertEqual(self.shell.current_key(), "tasks")
        self.assertIn(t, self.window.pages["tasks"].card.visible_ids())
        self.shell.open_item("idea", a)                               # archived: still found
        self.assertEqual(page.ids(), [a])
        self.assertEqual(page.list.currentRow(), 0)

    def test_history_page(self):
        p = project_store.add_project("Solar", self.db)
        project_store.update_project(p, self.db, status="pausiert")
        t = ts.add_task("Panel", self.db)
        ts.set_done(t, True, self.db)
        self.shell.show_view("history")
        page = self.window.pages["history"]
        self.assertEqual(len(page.rows), 4)
        self.assertEqual(dict(page.per_day)[date.today().isoformat()], 4)
        page.kind.setCurrentIndex(page.kind.findData("project"))
        self.assertEqual(len(page.rows), 2)
        page.search.setText("pausiert")
        self.assertEqual(len(page.rows), 1)
        page._open(page.list.item(1))
        self.assertEqual(self.shell.current_key(), "projects")

    def test_tasks_timeline_chip(self):
        ts.add_task("Mit", self.db, due_date=date.today().isoformat())
        ts.add_task("Ohne", self.db)
        self.shell.show_view("tasks")
        card = self.window.pages["tasks"].card
        card.plan_button.setChecked(True)
        self.assertEqual([r["title"] for r in card.timeline.plan["rows"]], ["Mit"])
        card.board_button.setChecked(True)                            # only one of them at a time
        self.assertFalse(card.plan_button.isChecked())
        self.assertFalse(card.plan_scroll.isVisible())
        card.board_button.setChecked(False)
        self.assertTrue(card.scroll.isVisible())

if __name__ == "__main__":
    unittest.main()
