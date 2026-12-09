"""Phase 1 (P0 data architecture): migrations and the shared entity stores.

Everything runs on temporary databases.
"""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from compago.core import dates, wikilinks
from compago.storage import (activity_store, database, link_store, list_store, migrations,
                             note_store, project_store, tag_store, task_store)

OLD_SCHEMA = """
CREATE TABLE profile (id INTEGER PRIMARY KEY CHECK (id = 1), name TEXT, occupation TEXT,
    goals TEXT, created_at TEXT, updated_at TEXT);
CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT NOT NULL,
    done INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
INSERT INTO profile (id, name) VALUES (1, 'Sam');
INSERT INTO tasks (text, done, created_at) VALUES ('Alte Aufgabe', 0, '2026-11-01T10:00:00+00:00');
INSERT INTO tasks (text, done, created_at) VALUES ('Erledigt', 1, '2026-11-02T10:00:00+00:00');
"""


class _TempDb(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "data.db"

    def tearDown(self):
        self._tmp.cleanup()


class MigrationTest(_TempDb):
    def test_fresh_database_gets_all_versions(self):
        with closing(database.connect(self.db)) as conn:
            versions = [r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version")]
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertEqual(versions, [n for n, _, _ in migrations.MIGRATIONS])
        for table in ("projects", "tasks", "lists", "list_items", "notes", "note_folders",
                      "tags", "item_tags", "links", "activity", "workspaces"):
            self.assertIn(table, tables)
        self.assertFalse((self.db.parent / "backups").exists())     # nothing to back up

    def test_old_database_is_migrated_in_place_with_backup(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.executescript(OLD_SCHEMA)
        tasks = task_store.list_tasks(self.db)
        self.assertEqual([t["text"] for t in tasks], ["Alte Aufgabe", "Erledigt"])
        self.assertEqual(tasks[0]["id"], 1)                      # ids kept
        self.assertEqual(tasks[0]["priority"], 0)
        self.assertEqual(tasks[0]["updated_at"], "2026-11-01T10:00:00+00:00")
        self.assertIsNone(tasks[1]["completed_at"])              # unknown, not invented
        backups = list((self.db.parent / "backups").glob("data-v0-*.db"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as conn:       # the copy is the old file
            cols = [r[1] for r in conn.execute("PRAGMA table_info(tasks)")]
        self.assertNotIn("priority", cols)
        # a second connect does nothing more (no second backup)
        task_store.list_tasks(self.db)
        self.assertEqual(len(list((self.db.parent / "backups").glob("*.db"))), 1)

    def test_failed_migration_rolls_back(self):
        database.connect(self.db).close()

        def broken(conn):
            conn.execute("CREATE TABLE half_done (x INTEGER)")
            raise RuntimeError("boom")

        original = migrations.MIGRATIONS[:], migrations.LATEST
        migrations.MIGRATIONS.append((99, "broken", broken))
        migrations.LATEST = 99
        try:
            with self.assertRaises(RuntimeError):
                database.connect(self.db)
        finally:
            migrations.MIGRATIONS[:], migrations.LATEST = original
        with closing(database.connect(self.db)) as conn:
            self.assertEqual(migrations.current_version(conn), original[1])
            self.assertIsNone(conn.execute(
                "SELECT name FROM sqlite_master WHERE name = 'half_done'").fetchone())


class ProjectStoreTest(_TempDb):
    def test_crud_progress_archive_delete(self):
        pid = project_store.add_project("  Solar Motor ", self.db, deadline="2026-12-24", priority=2)
        p = project_store.get_project(pid, self.db)
        self.assertEqual((p["name"], p["status"], p["deadline"], p["progress"]),
                         ("Solar Motor", "aktiv", "2026-12-24", 0.0))
        a = task_store.add_task("Zelle löten", self.db, project_id=pid)
        task_store.add_task("Gehäuse", self.db, project_id=pid)
        task_store.set_done(a, True, self.db)
        p = project_store.get_project(pid, self.db)
        self.assertEqual((p["task_done"], p["task_total"], p["progress"]), (1, 2, 0.5))

        project_store.update_project(pid, self.db, status="pausiert", description="Mini-Motor")
        project_store.rename_project(pid, "Solar Motor V2", self.db)
        self.assertEqual(project_store.get_project(pid, self.db)["name"], "Solar Motor V2")
        project_store.archive_project(pid, True, self.db)
        self.assertEqual(project_store.list_projects(self.db), [])
        self.assertEqual(len(project_store.list_projects(self.db, archived=True)), 1)
        project_store.archive_project(pid, False, self.db)
        self.assertEqual(len(project_store.list_projects(self.db)), 1)

        self.assertTrue(project_store.delete_project(pid, self.db))
        self.assertIsNone(task_store.get_task(a, self.db)["project_id"])   # task survives

    def test_validation(self):
        with self.assertRaises(ValueError):
            project_store.add_project("  ", self.db)
        pid = project_store.add_project("X", self.db)
        with self.assertRaises(ValueError):
            project_store.update_project(pid, self.db, status="gelöscht")
        with self.assertRaises(ValueError):
            project_store.update_project(pid, self.db, deadline="24.12.2026")
        with self.assertRaises(ValueError):
            project_store.update_project(pid, self.db, owner="me")


class TaskStoreTest(_TempDb):
    def test_fields_done_reopen_duplicate(self):
        tid = task_store.add_task("Skript", self.db, priority=3, due_date="2026-12-01",
                                  description="Intro + Hook")
        task_store.set_done(tid, True, self.db)
        t = task_store.get_task(tid, self.db)
        self.assertTrue(t["done"])
        self.assertIsNotNone(t["completed_at"])
        task_store.set_done(tid, False, self.db)
        self.assertIsNone(task_store.get_task(tid, self.db)["completed_at"])
        copy = task_store.duplicate_task(tid, self.db)
        c = task_store.get_task(copy, self.db)
        self.assertEqual((c["text"], c["priority"], c["due_date"], c["done"]),
                         ("Skript (Kopie)", 3, "2026-12-01", False))
        task_store.update_task(tid, self.db, text="Skript schreiben", due_date=None)
        self.assertIsNone(task_store.get_task(tid, self.db)["due_date"])
        with self.assertRaises(ValueError):
            task_store.update_task(tid, self.db, text="")
        with self.assertRaises(ValueError):
            task_store.add_task("x", self.db, priority=7)


class ListStoreTest(_TempDb):
    def test_lists_items_convert_reorder(self):
        a = list_store.add_list("Einkauf", self.db)
        b = list_store.add_list("Equipment", self.db)
        self.assertTrue(list_store.move_list(b, -1, self.db))
        self.assertEqual([l["id"] for l in list_store.list_lists(self.db)], [b, a])
        list_store.set_pinned(a, True, self.db)
        self.assertEqual(list_store.list_lists(self.db)[0]["id"], a)       # pinned first

        i1 = list_store.add_item(b, "Mikrofon", self.db, priority=2)
        i2 = list_store.add_item(b, "Neues Projekt: Studio", self.db)
        list_store.set_item_done(i1, True, self.db)
        self.assertEqual([i["id"] for i in list_store.list_items(b, self.db)], [i2, i1])

        task_id = list_store.convert_to_task(i1, self.db)
        self.assertEqual(task_store.get_task(task_id, self.db)["priority"], 2)
        self.assertEqual(list_store.convert_to_task(i1, self.db), task_id)  # only once
        pid = list_store.convert_to_project(i2, self.db)
        self.assertEqual(project_store.get_project(pid, self.db)["name"], "Neues Projekt: Studio")
        self.assertTrue(list_store.get_item(i2, self.db)["done"])

        list_store.rename_list(b, "Gear", self.db)
        self.assertEqual(list_store.get_list(b, self.db)["name"], "Gear")
        list_store.delete_list(b, self.db)
        self.assertIsNone(list_store.get_item(i1, self.db))
        self.assertIsNotNone(task_store.get_task(task_id, self.db))       # task stays


class NoteStoreTest(_TempDb):
    def test_unique_titles_and_wikilinks(self):
        a = note_store.add_note("Idee", "Siehe [[Plan]] und [[Plan|den Plan]].", self.db)
        self.assertEqual(link_store.links_from("note", a, self.db), [])     # Plan not there yet
        b = note_store.add_note("Plan", "", self.db)
        self.assertEqual([l["id"] for l in link_store.links_from("note", a, self.db)], [b])
        self.assertEqual([l["title"] for l in link_store.backlinks("note", b, self.db)], ["Idee"])
        c = note_store.add_note("idee", "", self.db)
        self.assertEqual(note_store.get_note(c, self.db)["title"], "idee 2")

        self.assertEqual(note_store.rename_note(b, "Masterplan", self.db), "Masterplan")
        self.assertIn("[[Masterplan]]", note_store.get_note(a, self.db)["body"])
        self.assertIn("[[Masterplan|den Plan]]", note_store.get_note(a, self.db)["body"])
        self.assertEqual(len(link_store.backlinks("note", b, self.db)), 1)

        note_store.update_note(a, self.db, body="Keine Links mehr")
        self.assertEqual(link_store.backlinks("note", b, self.db), [])
        note_store.update_note(a, self.db, body="[[Masterplan]]")
        note_store.delete_note(b, self.db)
        self.assertEqual(link_store.links_from("note", a, self.db), [])

    def test_folders_search_flags_archive(self):
        n1 = note_store.add_note("Solarzelle", "Photovoltaik", self.db, folder="Projekte/Solar")
        n2 = note_store.add_note("Einkauf", "Milch", self.db)
        note_store.add_folder("Schule/Bio", self.db)
        self.assertEqual(note_store.list_folders(self.db),
                         ["Projekte", "Projekte/Solar", "Schule", "Schule/Bio"])
        self.assertEqual([n["id"] for n in note_store.list_notes(self.db, folder="Projekte")], [n1])
        self.assertEqual([n["id"] for n in note_store.list_notes(self.db, folder="", subfolders=False)], [n2])
        self.assertEqual([n["id"] for n in note_store.list_notes(self.db, query="photo")], [n1])

        note_store.update_note(n2, self.db, pinned=True, favorite=True)
        self.assertEqual(note_store.list_notes(self.db)[0]["id"], n2)
        note_store.archive_note(n2, True, self.db)
        self.assertEqual([n["id"] for n in note_store.list_notes(self.db)], [n1])
        self.assertEqual([n["id"] for n in note_store.list_notes(self.db, archived=True)], [n2])

        note_store.rename_folder("Projekte", "Archiv/Projekte", self.db)
        self.assertEqual(note_store.get_note(n1, self.db)["folder"], "Archiv/Projekte/Solar")
        self.assertFalse(note_store.delete_folder("Archiv", self.db))        # not empty
        self.assertTrue(note_store.delete_folder("Schule/Bio", self.db))
        self.assertEqual(note_store.clean_folder(" /a//b/../ "), "a/b")

        copy = note_store.duplicate_note(n1, self.db)
        self.assertEqual(note_store.get_note(copy, self.db)["title"], "Solarzelle Kopie")

    def test_markdown_import_export(self):
        src = Path(self._tmp.name) / "Notiz A.md"
        src.write_text("# Notiz A\n\nText mit [[B]]", encoding="utf-8")
        nid = note_store.import_markdown(src, self.db, folder="Import")
        note = note_store.get_note(nid, self.db)
        self.assertEqual((note["title"], note["body"], note["folder"]),
                         ("Notiz A", "Text mit [[B]]", "Import"))
        out_dir = Path(self._tmp.name, "out")
        out_dir.mkdir()
        out = note_store.export_markdown(nid, out_dir, self.db)
        self.assertEqual(out.read_text(encoding="utf-8"), "# Notiz A\n\nText mit [[B]]\n")
        self.assertEqual(note_store.safe_filename('a/b:c?'), "a_b_c_")


class TagLinkActivityTest(_TempDb):
    def test_tags(self):
        n = note_store.add_note("N", "", self.db)
        t = task_store.add_task("T", self.db)
        self.assertEqual(tag_store.set_tags("note", n, "#video, Schnitt ,VIDEO", self.db),
                         ["video", "Schnitt"])
        tag_store.set_tags("task", t, ["Video"], self.db)
        self.assertEqual(tag_store.all_tags(db_path=self.db), [("Schnitt", 1), ("video", 2)])
        self.assertEqual(sorted(tag_store.items_with_tag("VIDEO", db_path=self.db)),
                         [("note", n), ("task", t)])
        task_store.delete_task(t, self.db)                    # forget() removes its tags
        self.assertEqual(tag_store.items_with_tag("video", db_path=self.db), [("note", n)])
        tag_store.set_tags("note", n, [], self.db)
        self.assertEqual(tag_store.all_tags(db_path=self.db), [])     # unused tags dropped

    def test_manual_links_and_activity(self):
        pid = project_store.add_project("P", self.db)
        nid = note_store.add_note("N", "", self.db)
        self.assertTrue(link_store.add_link("note", nid, "project", pid, db_path=self.db))
        self.assertFalse(link_store.add_link("note", nid, "project", pid, db_path=self.db))
        self.assertFalse(link_store.add_link("note", nid, "note", nid, db_path=self.db))
        self.assertEqual(link_store.backlinks("project", pid, self.db)[0]["title"], "N")
        with self.assertRaises(ValueError):
            link_store.add_link("note", nid, "planet", 1, db_path=self.db)
        project_store.delete_project(pid, self.db)
        self.assertEqual(link_store.all_links(self.db), [])

        actions = [(a["action"], a["item_type"]) for a in activity_store.recent(db_path=self.db)]
        self.assertEqual(actions[0], ("deleted", "project"))
        self.assertIn(("created", "note"), actions)


class PureHelpersTest(unittest.TestCase):
    def test_wikilinks(self):
        text = "A [[Plan]] B [[plan|x]] C [[Ziel#Teil]] D [[ ]]"
        self.assertEqual(wikilinks.find_titles(text), ["Plan", "Ziel"])
        self.assertEqual(wikilinks.rename_in(text, "plan", "Neu"),
                         "A [[Neu]] B [[Neu|x]] C [[Ziel#Teil]] D [[ ]]")
        md = wikilinks.to_markdown("[[Plan|den Plan]] [[Fehlt]]", exists=lambda t: t == "Plan")
        self.assertEqual(md, "[den Plan](compago-note:Plan) [Fehlt ?](compago-note:Fehlt)")
        self.assertEqual(wikilinks.title_from_url("compago-note:Mein%20Titel"), "Mein Titel")
        self.assertIsNone(wikilinks.title_from_url("https://x.de"))

    def test_dates(self):
        self.assertEqual(dates.clean_date(""), None)
        self.assertEqual(dates.clean_date("2026-12-01"), "2026-12-01")
        with self.assertRaises(ValueError):
            dates.clean_date("1.12.2026")
        self.assertEqual(dates.days_until("2026-12-01", "2026-11-29"), 2)
        self.assertEqual(dates.short("2026-11-29", "2026-11-29"), "Heute")
        self.assertEqual(dates.short("2026-11-30", "2026-11-29"), "Morgen")
        self.assertEqual(dates.short("2026-12-04", "2026-11-29"), "Fr 04.12.")
        self.assertEqual(dates.short("2027-01-04", "2026-11-29"), "Mo 04.01.2027")


if __name__ == "__main__":
    unittest.main()
