"""Tests for compago.storage.profile_store (uses a temporary database file)."""

import tempfile
import unittest
from pathlib import Path

from compago.storage import profile_store


class ProfileStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        # a sub-folder that doesn't exist yet also checks that the folder is created
        self.db = Path(self._tmp.name) / "sub" / "test.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_none_when_empty(self):
        self.assertIsNone(profile_store.load_profile(self.db))

    def test_save_load_roundtrip(self):
        profile_store.save_profile("Sam", "Schule", "Mehr lernen", self.db)
        profile = profile_store.load_profile(self.db)
        self.assertEqual(profile["name"], "Sam")
        self.assertEqual(profile["occupation"], "Schule")
        self.assertEqual(profile["goals"], "Mehr lernen")
        self.assertTrue(profile["created_at"])
        self.assertEqual(profile["created_at"], profile["updated_at"])

    def test_overwrite_keeps_single_row_and_created_at(self):
        profile_store.save_profile("A", "Arbeit", "Ziel 1", self.db)
        first = profile_store.load_profile(self.db)
        profile_store.save_profile("B", "Studium", "Ziel 2", self.db)
        second = profile_store.load_profile(self.db)

        self.assertEqual(second["name"], "B")
        self.assertEqual(second["occupation"], "Studium")
        self.assertEqual(second["goals"], "Ziel 2")
        self.assertEqual(second["created_at"], first["created_at"])

        import sqlite3
        from contextlib import closing
        with closing(sqlite3.connect(self.db)) as conn:
            count = conn.execute("SELECT COUNT(*) FROM profile").fetchone()[0]
        self.assertEqual(count, 1)

    def test_default_path_is_in_appdata_folder(self):
        path = profile_store.default_db_path()
        self.assertEqual(path.name, "compago.db")
        self.assertEqual(path.parent.name.lower(), "compago")


if __name__ == "__main__":
    unittest.main()
