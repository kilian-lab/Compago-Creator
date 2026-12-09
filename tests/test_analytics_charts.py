"""v0.59: Analytics shows diagrams from the first entry (Sam: "there are no graphs or smth like that")."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.features.analytics import view as analytics           # noqa: E402
from compago.storage import stats_store                             # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class NumbersTest(unittest.TestCase):
    def test_billions_and_axis_digits(self):
        self.assertEqual(analytics.number(6_127_900_000), "6,1 Mrd.")
        self.assertEqual(analytics.number(5_800_000), "5,8 Mio.")
        self.assertEqual(analytics.axis_number(5_740_000, 40_000), "5,74 Mio.")   # small steps: more digits
        self.assertEqual(analytics.axis_number(5_000_000, 1_000_000), "5,0 Mio.")
        self.assertEqual(analytics.axis_number(1234, 10), "1.234")


class PageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "a.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_one_entry_still_draws(self):
        stats_store.save_profile("youtube", "chan", 100, self.db)
        stats_store.record("youtube", date.today(), db_path=self.db, followers=5_800_000, views=6_000_000_000)
        page = analytics.AnalyticsView(self.db)
        page.resize(1300, 900)
        page.show()
        app.processEvents()
        self.assertEqual(len(page.chart.points), 1)
        self.assertEqual([name for name, _, _ in page.bars.rows], ["YouTube"])
        self.assertEqual(page.goal_ring.share, 1.0)
        self.assertFalse(page.grab().isNull())                         # paints the single point without errors
        page.close()

    def test_bars_compare_platforms_and_follow_the_metric(self):
        today = date.today()
        stats_store.record("youtube", today - timedelta(days=2), db_path=self.db, followers=900, views=50)
        stats_store.record("youtube", today, db_path=self.db, followers=1000, views=70)
        stats_store.record("tiktok", today, db_path=self.db, followers=3000)
        page = analytics.AnalyticsView(self.db)
        self.assertEqual([(n, v) for n, _, v in page.bars.rows], [("TikTok", 3000), ("YouTube", 1000)])
        page.set_metric("views")
        self.assertEqual([(n, v) for n, _, v in page.bars.rows], [("YouTube", 70)])
        page.set_platform("youtube")
        self.assertEqual(len(page.chart.points), 2)
        self.assertIsNone(page.goal_ring.share)                       # no goal set
        page.close()


if __name__ == "__main__":
    unittest.main()
