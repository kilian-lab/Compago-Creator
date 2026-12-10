"""Phase 13: Dateien (rules, collection store, page). Works only inside temp folders."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import files as rules                             # noqa: E402
from compago.storage import (file_store, link_store, note_store,    # noqa: E402
                             profile_store, project_store, tag_store)
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


def make(folder, name, data=b"x"):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class FileRulesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_list_search_duplicates_usage(self):
        make(self.dir, "b.txt", b"hello")
        make(self.dir, "A clip.mp4", b"0123456789")
        make(self.dir, "sub/thumb final.png", b"hello")
        make(self.dir, ".hidden", b"")
        listing = rules.list_folder(self.dir)
        self.assertEqual([e["name"] for e in listing], ["sub", "A clip.mp4", "b.txt"])   # folders first
        self.assertEqual(listing[1]["category"], "Videos")
        self.assertEqual([e["name"] for e in rules.search(self.dir, "thumb fin")], ["thumb final.png"])
        dups = rules.duplicates([str(self.dir / "b.txt"), str(self.dir / "sub/thumb final.png"),
                                 str(self.dir / "A clip.mp4"), str(self.dir / "missing")])
        self.assertEqual(len(dups), 1)
        self.assertEqual(rules.usage(listing)["Videos"], (1, 10))
        self.assertEqual(rules.unique_target(self.dir, "b.txt").name, "b (2).txt")
        self.assertEqual(rules.human_size(1536), "1,5 KB")
        self.assertEqual(rules.category("x.DRP"), "Projekte")

    def test_collection_store(self):
        db = self.dir / "f.db"
        path = make(self.dir, "Skript.md", b"# Folge 3")
        fid = file_store.add_file(path, db)
        if os.name == "nt":                                                     # Windows ignores case
            self.assertEqual(file_store.add_file(str(path).upper(), db), fid)    # same file, same id
        with self.assertRaises(ValueError):
            file_store.add_file(self.dir / "nope.txt", db)
        pid = project_store.add_project("Kanal", db)
        file_store.update_file(fid, db, favorite=True, project_id=pid, note="Endfassung")
        f = file_store.get_file(fid, db)
        self.assertEqual((f["favorite"], f["project_name"], f["category"], f["exists"]),
                         (True, "Kanal", "Dokumente", True))
        self.assertEqual(len(file_store.list_files(db, favorites=True)), 1)
        self.assertEqual(file_store.list_files(db, recent=True), [])
        file_store.touch(fid, db)
        self.assertEqual(len(file_store.list_files(db, recent=True)), 1)
        path.unlink()
        self.assertEqual(file_store.refresh_sizes(db), [fid])                     # missing on disk
        self.assertTrue(file_store.remove_file(fid, db))


class FilesPageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name) / "work"
        self.dir.mkdir()
        self.db = Path(self._tmp.name) / "files-ui.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell, self.page = self.window.shell, self.window.pages["files"]
        self.shell.show_view("files")
        self.thumb = make(self.dir, "thumb.png", b"not really a png")
        self.page.show_folder(self.dir)

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def test_browse_collect_details_link_export(self):
        self.assertEqual([e["name"] for e in self.page.entries], ["thumb.png"])
        folder = self.page.new_folder("Renders")
        self.assertTrue(folder.is_dir())
        self.assertEqual(self.page.entries[0]["name"], "Renders")
        self.assertTrue(self.page.select_path(str(self.thumb)))
        self.assertTrue(self.page.collect_button.isEnabled())
        self.page.collect_selected()
        f = file_store.find_by_path(self.thumb, self.db)
        self.assertIsNotNone(f)
        self.assertTrue(self.page.fav.isEnabled())
        self.page.fav.click()
        self.page.tags.setText("thumbnail, final")
        self.page._save_tags()
        self.assertTrue(file_store.get_file(f["id"], self.db)["favorite"])
        self.assertEqual(tag_store.tags_for("file", f["id"], self.db), ["final", "thumbnail"])

        copy = self.page.export_copy(str(folder))
        self.assertTrue(copy.exists() and self.thumb.exists())                # original stays

        with mock.patch("compago.system.desktop.open_path") as start:
            self.page.open_selected()
            start.assert_called_once()
        self.assertEqual(len(file_store.list_files(self.db, recent=True)), 1)

        self.page.show_collection("favoriten")
        self.assertEqual([e["name"] for e in self.page.entries], ["thumb.png"])
        self.page.search_here("thumb")
        self.assertEqual(self.page.mode, "search")

    def test_open_from_project_and_drop(self):
        pid = project_store.add_project("Kanal", self.db)
        fid = file_store.add_file(self.thumb, self.db, project_id=pid)
        self.shell.open_item("project", pid)
        ws = self.window.pages["projects"].workspace
        self.assertEqual(ws.files.count, 1)
        self.shell.open_item("file", fid)
        self.assertEqual(self.shell.current_key(), "files")
        self.assertEqual(self.page.selected["name"], "thumb.png")
        other = make(self.dir, "b.txt")
        self.assertEqual(len(self.page.collect([str(other), str(self.dir)])), 1)   # folders skipped


if __name__ == "__main__":
    unittest.main()
