"""Load tests: lots of data in every module (Sam's wish: "tests with a full graph / full system").

Everything runs on a temporary database. The big timing run is tools/load_report.py
(writes docs/PERFORMANCE.md); these tests make sure the fixes for its slow spots stay in.
"""

import os
import tempfile
import time
import unittest
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.features import FEATURES                                # noqa: E402
from compago.features.tasks.view import PAGE, TasksView              # noqa: E402
from compago.storage import notification_store, profile_store, task_store  # noqa: E402
from compago.storage.database import connect                         # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.notifier import Notifier                             # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from tools.load_data import fill                                     # noqa: E402

app = application()


def bulk_tasks(db, count, due=None):
    """Thousands of tasks in one transaction (add_task one by one would take minutes)."""
    stamp = datetime.now().isoformat(timespec="seconds")
    with closing(connect(db)) as conn, conn:
        conn.executemany(
            "INSERT INTO tasks (text, description, priority, due_date, done, created_at, updated_at) "
            "VALUES (?, '', 0, ?, 0, ?, ?)",
            [(f"Last-Test Aufgabe {i}", due, stamp, stamp) for i in range(count)])


class _Db(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "load.db"
        profile_store.save_profile("Last-Test", "Test", "Test", self.db)

    def tearDown(self):
        self._tmp.cleanup()


class BigListsTest(_Db):
    def test_tasks_page_builds_one_page_of_rows(self):
        bulk_tasks(self.db, 2000)
        start = time.perf_counter()
        view = TasksView(self.db)
        self.assertLess(time.perf_counter() - start, 20)           # was ~75 s with all 2000 rows
        card = view.card
        self.assertEqual(len(card.visible_ids()), PAGE)
        self.assertIsNotNone(card.more_button)
        self.assertIn(str(2000 - PAGE), card.more_button.text())
        card.more_button.click()
        self.assertEqual(len(card.visible_ids()), 2 * PAGE)
        card.search.setText("Aufgabe 1999")                         # new search: back to one page
        self.assertEqual(card.limit, PAGE)
        self.assertEqual(len(card.visible_ids()), 1)
        last = max(t["id"] for t in task_store.list_tasks(self.db))
        view.open_item(last)                                        # far down the list: still shown
        self.assertIn(last, card.visible_ids())
        view.deleteLater()


class GroupedRemindersTest(_Db):
    def test_hundreds_of_overdue_tasks_give_one_notification(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        bulk_tasks(self.db, 500, due=yesterday)
        bulk_tasks(self.db, 2, due=date.today().isoformat())
        start = time.perf_counter()
        new = Notifier(self.db).check()
        self.assertLess(time.perf_counter() - start, 5)
        titles = [r["title"] for r in new if r["category"] == "aufgabe"]
        self.assertIn("500 Aufgaben überfällig", titles)
        self.assertEqual(len(titles), 3)                            # summary + the 2 due today
        again = [r for r in Notifier(self.db).check() if r["category"] == "aufgabe"]
        self.assertEqual(again, [])                                 # no repeats the same day
        tasks_only = [n for n in notification_store.list_notifications(self.db) if n["category"] == "aufgabe"]
        self.assertEqual(len(tasks_only), 3)                        # (RAM/CPU alerts depend on the PC)


class FullSystemTest(_Db):
    def test_every_page_opens_with_data_in_every_module(self):
        counts = fill(self.db, "small", file_dir=Path(self._tmp.name) / "files")
        self.assertGreater(counts["tasks"], 0)
        self.assertGreater(counts["links"], 0)
        window = MainWindow(db_path=self.db)
        window.show()
        for f in FEATURES:
            window.shell.show_view(f.id)
            app.processEvents()
            self.assertEqual(window.shell.current_key(), f.id)
        hits = window.home.command_bar
        hits._update_matches("Last-Test Notiz 1")
        window.close()

    def test_never_fills_the_real_database(self):
        real = Path(os.environ.get("APPDATA", "")) / "Compago" / "compago.db"
        with self.assertRaises(RuntimeError):
            fill(real, "small")
        with self.assertRaises(RuntimeError):
            fill(None, "small")


if __name__ == "__main__":
    unittest.main()
