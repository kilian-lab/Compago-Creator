"""Tests for content_items, tasks and launchers storage (temporary database)."""

import os
import tempfile
import unittest
from pathlib import Path

from compago.storage import content_store, database, launcher_store, task_store


class _TempDb(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "stores.db"

    def tearDown(self):
        self._tmp.cleanup()


class ContentStoreTest(_TempDb):
    def test_add_and_list(self):
        self.assertEqual(content_store.list_items(self.db), [])
        item_id = content_store.add_item("Setup-Tour", db_path=self.db)
        items = content_store.list_items(self.db)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], item_id)
        self.assertEqual(items[0]["title"], "Setup-Tour")
        self.assertEqual(items[0]["stage"], "Idee")

    def test_move_forward_back_and_clamp(self):
        item_id = content_store.add_item("Video", db_path=self.db)
        self.assertEqual(content_store.move_item(item_id, -1, self.db), "Idee")   # can't go before Idee
        self.assertEqual(content_store.move_item(item_id, +1, self.db), "Skript")
        for _ in range(10):
            content_store.move_item(item_id, +1, self.db)
        self.assertEqual(content_store.get_item(item_id, self.db)["stage"], "Veröffentlicht")
        self.assertEqual(content_store.move_item(item_id, -1, self.db), "Schnitt")
        self.assertIsNone(content_store.move_item(999, +1, self.db))

    def test_rename_and_delete(self):
        item_id = content_store.add_item("Alt", db_path=self.db)
        content_store.rename_item(item_id, "Neu", self.db)
        self.assertEqual(content_store.get_item(item_id, self.db)["title"], "Neu")
        content_store.delete_item(item_id, self.db)
        self.assertIsNone(content_store.get_item(item_id, self.db))

    def test_unknown_stage_rejected(self):
        with self.assertRaises(ValueError):
            content_store.add_item("X", stage="Irgendwas", db_path=self.db)


class TaskStoreTest(_TempDb):
    def test_add_toggle_order_delete(self):
        a = task_store.add_task("Thumbnail machen", self.db)
        b = task_store.add_task("Musik suchen", self.db)
        task_store.set_done(a, True, self.db)
        tasks = task_store.list_tasks(self.db)
        self.assertEqual([t["id"] for t in tasks], [b, a])     # open first, done last
        self.assertIs(tasks[1]["done"], True)
        task_store.set_done(a, False, self.db)
        self.assertFalse(any(t["done"] for t in task_store.list_tasks(self.db)))
        task_store.delete_task(b, self.db)
        self.assertEqual([t["id"] for t in task_store.list_tasks(self.db)], [a])


class LauncherStoreTest(_TempDb):
    def test_add_list_delete(self):
        lid = launcher_store.add_launcher("OBS Studio", r"C:\Programme\obs64.exe", self.db)
        launcher_store.add_launcher("Projekte", Path(r"D:\Videos"), self.db)
        items = launcher_store.list_launchers(self.db)
        self.assertEqual([i["name"] for i in items], ["OBS Studio", "Projekte"])
        self.assertEqual(items[1]["path"], r"D:\Videos")
        launcher_store.delete_launcher(lid, self.db)
        self.assertEqual(len(launcher_store.list_launchers(self.db)), 1)


class DatabasePathTest(unittest.TestCase):
    def test_env_override(self):
        old = os.environ.get("COMPAGO_DB")
        os.environ["COMPAGO_DB"] = r"C:\temp\demo.db"
        try:
            self.assertEqual(database.default_db_path(), Path(r"C:\temp\demo.db"))
        finally:
            if old is None:
                del os.environ["COMPAGO_DB"]
            else:
                os.environ["COMPAGO_DB"] = old


if __name__ == "__main__":
    unittest.main()
