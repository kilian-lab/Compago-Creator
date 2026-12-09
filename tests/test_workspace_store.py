"""Tests for workspaces and their items (temporary database)."""

import tempfile
import unittest
from pathlib import Path

from compago.storage import workspace_store as ws


class WorkspaceStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "ws.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_seeds_four_empty_defaults_once(self):
        self.assertTrue(ws.ensure_defaults(self.db))
        spaces = ws.list_workspaces(self.db)
        # Phase 40: no profile yet -> the general set, not the creator one
        self.assertEqual([s["name"] for s in spaces], ["Tagesstart", "Tiefe Arbeit", "Lernen", "Fokus"])
        self.assertTrue(all(s["items"] == [] for s in spaces))
        self.assertEqual(spaces[0]["subtitle"], ws.EMPTY_SUBTITLE)
        self.assertTrue(all(s["min_free_gb"] is None for s in spaces))
        # second call does nothing, even after deleting everything
        for s in spaces:
            ws.delete_workspace(s["id"], self.db)
        self.assertFalse(ws.ensure_defaults(self.db))
        self.assertEqual(ws.list_workspaces(self.db), [])

    def test_items_update_subtitle(self):
        wid = ws.add_workspace("Test", self.db)
        a = ws.add_item(wid, "app", "OBS Studio", r"C:\obs64.exe", self.db)
        ws.add_item(wid, "folder", "Projekte", r"D:\Videos", self.db)
        ws.add_item(wid, "url", "YouTube Studio", "https://studio.youtube.com", self.db)
        space = ws.get_workspace(wid, self.db)
        self.assertEqual([i["kind"] for i in space["items"]], ["app", "folder", "url"])
        self.assertEqual(space["subtitle"], "OBS Studio · Projekte · YouTube Studio")
        ws.remove_item(a, self.db)
        self.assertEqual(ws.get_workspace(wid, self.db)["subtitle"], "Projekte · YouTube Studio")

    def test_rename_min_free_delete_cascades(self):
        wid = ws.add_workspace("Alt", self.db)
        ws.add_item(wid, "folder", "X", r"C:\X", self.db)
        ws.rename_workspace(wid, "Neu", self.db)
        ws.set_min_free(wid, 100, self.db)
        space = ws.get_workspace(wid, self.db)
        self.assertEqual((space["name"], space["min_free_gb"]), ("Neu", 100.0))
        ws.set_min_free(wid, 0, self.db)
        self.assertIsNone(ws.get_workspace(wid, self.db)["min_free_gb"])
        ws.delete_workspace(wid, self.db)
        self.assertIsNone(ws.get_workspace(wid, self.db))
        from contextlib import closing
        from compago.storage.database import connect
        with closing(connect(self.db)) as conn:
            left = conn.execute("SELECT COUNT(*) FROM workspace_items").fetchone()[0]
        self.assertEqual(left, 0)                       # items went with it

    def test_limit_and_bad_kind(self):
        for n in range(ws.MAX_WORKSPACES):
            self.assertIsNotNone(ws.add_workspace(f"W{n}", self.db))
        self.assertIsNone(ws.add_workspace("zu viel", self.db))
        with self.assertRaises(ValueError):
            ws.add_item(1, "script", "x", "y", self.db)


if __name__ == "__main__":
    unittest.main()
