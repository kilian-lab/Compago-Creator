"""Phase 22: backups, restore, health check, restart (checklist parts 15 and 16)."""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.storage import backup, migrations, note_store, profile_store, task_store  # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from tools.load_data import fill                                     # noqa: E402

app = application()


class _Db(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "data # 1.db"              # '#' must not break the read-only check
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def texts(self):
        return sorted(t["text"] for t in task_store.list_tasks(self.db))


class BackupStoreTest(_Db):
    def test_restore_and_undo(self):
        task_store.add_task("Alt", self.db)
        made = backup.create(self.db)
        task_store.add_task("Neu", self.db)
        safety = backup.restore(made, self.db)
        self.assertEqual(self.texts(), ["Alt"])
        backup.restore(safety, self.db)                  # a restore can be undone
        self.assertEqual(self.texts(), ["Alt", "Neu"])

    def test_damaged_or_newer_backup_changes_nothing(self):
        task_store.add_task("Bleibt", self.db)
        bad = self.dir / "bad.db"
        bad.write_bytes(b"not a database" * 100)
        newer = backup.create(self.db)
        with closing(sqlite3.connect(newer)) as conn, conn:
            conn.execute("INSERT INTO schema_version (version, name, applied_at) VALUES (?, 'x', 'x')",
                         (migrations.LATEST + 1,))
        for path in (bad, newer, self.dir / "missing.db"):
            with self.assertRaises(ValueError):
                backup.restore(path, self.db)
        self.assertEqual(self.texts(), ["Bleibt"])
        self.assertTrue(backup.check(self.db)[0])

    def test_daily_backup_once_and_only_auto_copies_are_pruned(self):
        manual = backup.create(self.db)
        self.assertIsNotNone(backup.auto_daily(self.db))
        self.assertIsNone(backup.auto_daily(self.db))
        for i in range(1, 20):
            day = date.today() - timedelta(days=i)
            (backup.folder(self.db) / f"{self.db.stem}-auto-{day:%Y%m%d}-080000.db").write_bytes(b"x")
        backup.auto_daily(self.db, keep=14)
        kinds = [b["kind"] for b in backup.list_backups(self.db)]
        self.assertEqual(kinds.count("auto"), 14)
        self.assertTrue(manual.exists())

    def test_no_database_yet(self):
        self.assertIsNone(backup.create(self.dir / "sub" / "none.db"))
        self.assertIsNone(backup.auto_daily(self.dir / "sub" / "none.db"))


class BackupPageTest(_Db):
    def test_page(self):
        window = MainWindow(db_path=self.db)
        window.show()
        window.shell.show_view("backup")
        page = window.pages["backup"]
        self.assertFalse(page.restore_button.isEnabled())
        task_store.add_task("Vorher", self.db)
        page.backup_button.click()
        self.assertEqual(page.list.count(), 1)
        page.list.setCurrentRow(0)
        self.assertTrue(page.check_selected())
        self.assertTrue(page.check_database())
        task_store.add_task("Danach", self.db)
        page.restore_selected(confirm=False)
        window.shell.show_view("tasks")
        self.assertEqual(len(window.pages["tasks"].card.visible_ids()), 1)
        copy = page.save_copy(self.dir / "usb" / "kopie.db")
        self.assertTrue(backup.check(copy)[0])
        window.close()


class RestartTest(_Db):
    def counts(self):
        with closing(sqlite3.connect(self.db)) as conn:
            tables = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
            return {t: conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}

    def test_all_modules_keep_their_data(self):
        fill(self.db, "small", file_dir=self.dir / "files")
        before = self.counts()
        self.assertGreater(before["tasks"], 0)
        for _ in range(2):                               # open every page, close, start again
            window = MainWindow(db_path=self.db)
            window.show()
            for key in [f for f in window.pages._ids]:
                window.shell.show_view(key)
                app.processEvents()
            window.close()
            app.processEvents()
        after = self.counts()
        lost = {t: (n, after.get(t)) for t, n in before.items() if after.get(t, 0) < n}
        self.assertEqual(lost, {})
        for table in ("tasks", "notes", "projects", "links"):
            self.assertEqual(after[table], before[table], table)
        self.assertTrue(backup.check(self.db)[0])
        self.assertEqual(len(note_store.list_notes(self.db)), 150)


class OwnUsageTest(_Db):
    def test_system_page_shows_real_own_usage(self):
        window = MainWindow(db_path=self.db)
        text = window.pages["system"]._own_usage_text()
        self.assertRegex(text, r"Compago selbst: [\d,]+ % CPU, [\d.,]+ MB RAM")
        window.close()


if __name__ == "__main__":
    unittest.main()
