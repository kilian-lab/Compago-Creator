"""Phase 55: creator widgets on Home and the one-time "Creator" view."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import dashboard as rules                                       # noqa: E402
from compago.storage import post_store, stats_store                               # noqa: E402
from compago.ui.home.creator_cards import CreatorWeekCard, GrowthCard, UpcomingPostsCard   # noqa: E402
from compago.ui.qt import application                                             # noqa: E402

app = application()


class CreatorBoardRulesTest(unittest.TestCase):
    def test_added_once_first_and_shown(self):
        state = {"active": 1, "boards": [rules.new_board("Standard"), rules.new_board("Mein", "Fokus")]}
        self.assertTrue(rules.add_creator_board(state))
        self.assertEqual([b["name"] for b in state["boards"]], ["Creator", "Standard", "Mein"])
        self.assertEqual(state["active"], 0)
        self.assertEqual(state["boards"][2]["widgets"], rules.new_board("Mein", "Fokus")["widgets"])  # untouched
        self.assertFalse(rules.add_creator_board(state))                   # never twice
        full = {"active": 0, "boards": [rules.new_board(str(i)) for i in range(rules.MAX_BOARDS)]}
        self.assertFalse(rules.add_creator_board(full))                    # no room: nothing changes
        self.assertEqual(rules.clean(state)["boards"][0]["widgets"], state["boards"][0]["widgets"])


class CreatorCardsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "c.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_empty(self):
        week, nxt, growth = CreatorWeekCard(), UpcomingPostsCard(), GrowthCard()
        for card in (week, nxt, growth):
            card.load(self.db)
        self.assertEqual(week.values["published"].text(), "0")
        self.assertIn("Content-Planer", week.hint.text())
        self.assertEqual(nxt.rows, [])
        self.assertEqual(growth.rows, [])

    def test_with_posts_and_numbers(self):
        today = date.today()
        post_store.add_post("Heute", "tiktok", "short", "scheduled", self.db, publish_date=today.isoformat())
        late = post_store.add_post("Spät", "youtube", "video", "editing", self.db,
                                   publish_date=(today - timedelta(days=2)).isoformat())
        post_store.add_post("Idee", db_path=self.db)
        stats_store.record("instagram", today - timedelta(days=40), db_path=self.db, followers=100)
        stats_store.record("instagram", today, db_path=self.db, followers=180)
        stats_store.record("x", today, db_path=self.db, views=5000)
        week, nxt, growth = CreatorWeekCard(), UpcomingPostsCard(), GrowthCard()
        for card in (week, nxt, growth):
            card.load(self.db)
        self.assertEqual(week.values["ideas"].text(), "1")
        self.assertEqual(week.values["overdue"].text(), "1")
        self.assertEqual(nxt.rows[0][:5], ("Spät", "YouTube · überfällig", "post", late, True))
        self.assertEqual(nxt.rows[1][1], "TikTok · Heute")
        self.assertEqual([(r[0], r[1]) for r in growth.rows],
                         [("Instagram", "180 Follower · +80 in 30 Tagen"), ("X", "5.000 Aufrufe")])


if __name__ == "__main__":
    unittest.main()
