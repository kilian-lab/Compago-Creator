"""Phase 48 + 49: Desktop-Overlay (to-do list on top of other apps) and Aufnahme-Wächter."""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                    # noqa: E402

from compago.core import achievements, user_settings                # noqa: E402
from compago.storage import notification_store, task_store         # noqa: E402
from compago.system import recording_guard as guard                # noqa: E402
from compago.ui.overlay import DesktopOverlay, overlay_tasks        # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class OverlayTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "o.db"
        self.overlay = None

    def tearDown(self):
        if self.overlay is not None:
            self.overlay.stop()
            self.overlay.close()
            self.overlay.deleteLater()
        QTest.qWait(30)
        self._tmp.cleanup()

    def test_order_overdue_today_then_priority(self):
        today = date.today()
        tasks = [
            {"id": 1, "text": "später", "done": 0, "priority": 0, "due_date": None},
            {"id": 2, "text": "heute", "done": 0, "priority": 0, "due_date": today.isoformat()},
            {"id": 3, "text": "überfällig", "done": 0, "priority": 0, "due_date": (today - timedelta(days=2)).isoformat()},
            {"id": 4, "text": "wichtig", "done": 0, "priority": 3, "due_date": None},
            {"id": 5, "text": "fertig", "done": 1, "priority": 3, "due_date": today.isoformat()},
        ]
        self.assertEqual([t["id"] for t in overlay_tasks(tasks, today.isoformat())], [3, 2, 4, 1])

    def test_tick_and_add_reach_the_app_and_the_streak(self):
        task_store.add_task("Schnitt fertig", self.db, due_date=date.today().isoformat())
        self.overlay = DesktopOverlay(self.db)
        self.overlay.start()
        self.assertTrue(self.overlay.isVisible())
        self.assertEqual(len(self.overlay.boxes), 1)
        tid, box = next(iter(self.overlay.boxes.items()))
        box.setChecked(True)
        QTest.qWait(400)
        self.assertTrue(task_store.get_task(tid, self.db)["done"])            # the app sees it as done
        self.assertEqual(self.overlay.boxes, {})                               # gone from the list
        self.assertEqual(achievements.facts(self.db)["current_streak"], 1)    # counts for the streak
        self.overlay.add_field.setText("Thumbnail bauen")
        self.overlay.add_task()
        texts = [t["text"] for t in task_store.list_tasks(self.db) if not t["done"]]
        self.assertEqual(texts, ["Thumbnail bauen"])
        self.assertEqual([b.text() for b in self.overlay.boxes.values()], ["Thumbnail bauen"])

    def test_closing_switches_off_and_position_is_kept(self):
        self.overlay = DesktopOverlay(self.db)
        closed = []
        self.overlay.closed_by_user.connect(lambda: closed.append(True))
        self.overlay.start()
        self.overlay._close_clicked()
        self.assertEqual(closed, [True])
        self.assertFalse(self.overlay.isVisible())

    def test_main_window_follows_the_setting(self):
        from compago.storage import profile_store
        from compago.ui.main_window import MainWindow
        profile_store.save_profile("Alex", "", "", self.db)
        w = MainWindow(db_path=self.db)
        try:
            self.assertIsNone(w.overlay)                                       # off by default
            user_settings.save("overlay", True, self.db)
            w._prefs_changed(user_settings.load(self.db))
            self.assertTrue(w.overlay.isVisible())
            w.overlay._close_clicked()                                         # × -> setting off
            self.assertFalse(user_settings.load(self.db)["overlay"])
        finally:
            if w.overlay is not None:
                w.overlay.stop()
            w.guard.stop()
            w.close()
            w.deleteLater()
            QTest.qWait(30)


class GuardTest(unittest.TestCase):
    def test_find_recorder(self):
        self.assertIsNone(guard.find_recorder([("chrome.exe", 1), ("explorer.exe", 2)]))
        name, started = guard.find_recorder([("chrome.exe", 1), ("obs64.exe", 1_700_000_000)])
        self.assertEqual(name, "OBS")
        self.assertEqual(started, datetime.fromtimestamp(1_700_000_000))

    def test_warnings(self):
        self.assertEqual(guard.warnings("s", 200, 60, 20, 85), [])
        low = guard.warnings("s", 15, None, 20, 85)
        self.assertEqual([w["key"] for w in low], ["aufnahme:disk1:s"])
        very_low = guard.warnings("s", 5, 90, 20, 85)
        self.assertEqual([w["key"] for w in very_low], ["aufnahme:disk2:s", "aufnahme:heat:s"])

    def test_obs_folder_is_read_from_its_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "obs-studio"
            (root / "basic" / "profiles" / "Unbenannt").mkdir(parents=True)
            (root / "global.ini").write_text("\ufeff[Basic]\nProfile=Unbenannt\nProfileDir=Unbenannt\n", encoding="utf-8")
            ini = root / "basic" / "profiles" / "Unbenannt" / "basic.ini"
            ini.write_text("[Output]\nMode=Simple\n[SimpleOutput]\nFilePath=D:/Aufnahmen\n", encoding="utf-8")
            self.assertEqual(guard.obs_record_folder(tmp), "D:/Aufnahmen")
            ini.write_text("[Output]\nMode=Advanced\n[AdvOut]\nRecFilePath=E:/Rec\n", encoding="utf-8")
            self.assertEqual(guard.obs_record_folder(tmp), "E:/Rec")
        self.assertIsNone(guard.obs_record_folder(tmp))                      # gone: None, no error

    def test_check_session_status_and_notifications(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "g.db"
            from compago.ui.notifier import Notifier
            g = guard.RecordingGuard({"guard_free_gb": 20, "guard_gpu_c": 85})
            notifier = Notifier(db)
            g.alert.connect(notifier.notify)
            seen = []
            g.status.connect(seen.append)
            started = datetime.now() - timedelta(minutes=75)
            first = g.check(recorder=("OBS", started), free=12, temp=70)
            self.assertEqual(len(first), 1)
            self.assertIn("OBS", seen[-1])
            self.assertIn("1:15 h", seen[-1])
            g.check(recorder=("OBS", started), free=12, temp=70)            # same session: no 2nd note
            rows = [r for r in notification_store.list_notifications(db) if r["category"] == "aufnahme"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(g.check(recorder=False), [])                   # recorder closed
            self.assertEqual(seen[-1], "")
            g.stop()
            notifier.deleteLater()
            g.deleteLater()
            QTest.qWait(20)


if __name__ == "__main__":
    unittest.main()
