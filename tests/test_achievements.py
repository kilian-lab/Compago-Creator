"""Phase 47: Serien und Erfolge – task streak, milestones, silent first check."""

import os
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest  # noqa: E402

from compago.core import achievements  # noqa: E402
from compago.storage import content_store, notification_store, task_store  # noqa: E402
from compago.storage.database import connect  # noqa: E402
from compago.ui.home.streak_card import StreakCard  # noqa: E402
from compago.ui.notifier import Notifier  # noqa: E402
from compago.ui.qt import application  # noqa: E402

app = application()


class AchievementsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "a.db"

    def tearDown(self):
        self._tmp.cleanup()

    def done_on(self, day, n=1):
        """n tasks finished at noon (local) of `day`."""
        stamp = datetime.combine(day, datetime.min.time()).replace(hour=12).astimezone(timezone.utc)
        for i in range(n):
            t = task_store.add_task(f"T{day}{i}", self.db)
            with closing(connect(self.db)) as conn, conn:
                conn.execute("UPDATE tasks SET done = 1, completed_at = ? WHERE id = ?",
                             (stamp.isoformat(timespec="seconds"), t))

    def test_task_streak_counts_days_with_a_finished_task(self):
        today = datetime.now().date()
        for back in (0, 1, 2, 5):
            self.done_on(today - timedelta(days=back))
        f = achievements.facts(self.db)
        self.assertEqual(f["current_streak"], 3)
        self.assertEqual(f["streak"], 3)
        self.assertTrue(f["done_today"])
        self.assertEqual(f["tasks"], 4)

    def test_streak_still_counts_when_today_is_open(self):
        today = datetime.now().date()
        self.done_on(today - timedelta(days=1))
        self.done_on(today - timedelta(days=2))
        f = achievements.facts(self.db)
        self.assertEqual(f["current_streak"], 2)
        self.assertFalse(f["done_today"])

    def test_first_check_is_silent_then_new_ones_are_reported(self):
        self.done_on(datetime.now().date(), 10)
        self.assertEqual(achievements.check(self.db), [])                  # already there: no flood
        self.assertIn("tasks:10", achievements.reached(self.db))
        self.done_on(datetime.now().date() - timedelta(days=1))
        self.done_on(datetime.now().date() - timedelta(days=2))
        new = [m["id"] for m in achievements.check(self.db)]
        self.assertEqual(new, ["streak:3"])
        self.assertEqual(achievements.check(self.db), [])                  # once only

    def test_published_videos(self):
        achievements.check(self.db)                                        # empty baseline
        for i in range(10):
            vid = content_store.add_item(f"Video {i}", "Veröffentlicht", self.db)
            self.assertTrue(vid)
        new = {m["id"]: m["title"] for m in achievements.check(self.db)}
        self.assertIn("videos:10", new)
        self.assertEqual(new["videos:10"], "10. Video veröffentlicht")
        self.assertEqual(new["videos:1"], "Erstes Video veröffentlicht")

    def test_next_goals_and_list(self):
        self.done_on(datetime.now().date(), 4)
        values = achievements.facts(self.db)
        reached = {"tasks:1": "2026-12-05"}
        goals = achievements.next_goals(values, reached)
        self.assertEqual(goals[0]["title"], "10 Aufgaben erledigt")        # 4/10 is the closest
        self.assertAlmostEqual(goals[0]["share"], 0.4)
        everything = achievements.all_milestones(values, reached)
        self.assertEqual(len(everything), sum(len(v) for v in achievements.LEVELS.values()))
        self.assertEqual(everything[0]["reached"], "2026-12-05")


    def test_finishing_a_task_notifies_soon(self):
        notifier = Notifier(self.db)
        try:
            notifier.check_achievements()                                   # silent baseline
            t = task_store.add_task("Erste", self.db)
            task_store.set_done(t, True, self.db)                          # event -> check in 300 ms
            QTest.qWait(600)
            rows = notification_store.list_notifications(self.db)
            self.assertTrue(any(r["category"] == "erfolg" and "Erste Aufgabe erledigt" in r["title"] for r in rows))
            notifier.check_achievements()
            self.assertEqual(sum(r["category"] == "erfolg" for r in notification_store.list_notifications(self.db)), 1)
        finally:
            notifier.deleteLater()
            QTest.qWait(20)

    def test_switched_off_means_no_notification(self):
        notification_store.set_pref("erfolg", False, self.db)
        notifier = Notifier(self.db)
        try:
            notifier.check_achievements()
            self.done_on(datetime.now().date())
            self.assertEqual(notifier.check_achievements(), [])
            self.assertIn("tasks:1", achievements.reached(self.db))          # still counted, just quiet
        finally:
            notifier.deleteLater()
            QTest.qWait(20)

    def test_home_card(self):
        today = datetime.now().date()
        self.done_on(today)
        self.done_on(today - timedelta(days=1))
        card = StreakCard()
        card.load(self.db)
        self.assertEqual(card.number.text(), "2")
        self.assertIn("2 Tage", card.streak_line.text())
        self.assertEqual(len(card.goal_rows), 2)
        card.deleteLater()


if __name__ == "__main__":
    unittest.main()
