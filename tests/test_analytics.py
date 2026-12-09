"""Phase 55: Analytics page - numbers per platform, history, goal."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.features.analytics.view import AnalyticsView, NumbersDialog, number   # noqa: E402
from compago.storage import stats_store                                         # noqa: E402
from compago.ui.qt import application                                           # noqa: E402

app = application()


class AnalyticsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "a.db"
        self.page = AnalyticsView(self.db)

    def tearDown(self):
        self.page.deleteLater()
        self._tmp.cleanup()

    def test_number_format(self):
        self.assertEqual(number(None), "–")
        self.assertEqual(number(12345), "12.345")
        self.assertTrue(number(2_500_000).startswith("2,5 "))

    def test_empty_page_is_honest(self):
        self.assertEqual(self.page.platform(), "youtube")
        self.assertEqual(self.page.tiles["followers"].value.text(), "–")
        self.assertEqual(self.page.chart.points, [])

    def test_numbers_tiles_chart_and_goal(self):
        today = date.today()
        stats_store.record("tiktok", today - timedelta(days=20), db_path=self.db, followers=800, views=5000)
        stats_store.record("tiktok", today, db_path=self.db, followers=1000)
        stats_store.save_profile("tiktok", "@k", 2000, self.db)
        self.page.set_platform("tiktok")
        self.assertEqual(self.page.tiles["followers"].value.text(), "1.000")
        self.assertIn("+200", self.page.tiles["followers"].change.text())
        self.assertEqual(len(self.page.chart.points), 2)
        self.assertEqual(self.page.chart.goal, 2000)
        self.assertIn("50 %", self.page.goal_label.text())
        self.page.set_metric("views")                    # only one view value: no line, no goal
        self.assertEqual(len(self.page.chart.points), 1)
        self.assertIsNone(self.page.chart.goal)
        self.page.grab()                                 # paints without errors

    def test_dialog_keeps_empty_fields_empty(self):
        dialog = NumbersDialog("x")
        dialog.fields["followers"].setText("42")
        pid, day, note, nums = dialog.values()
        self.assertEqual((pid, day), ("x", date.today().isoformat()))
        self.assertEqual(nums, {"followers": 42, "views": None, "likes": None, "comments": None})
        dialog.deleteLater()

    def test_dialog_takes_billions(self):
        """v0.59.1: editing a row with 6.1 billion views crashed (QSpinBox ends at 2.1 billion)."""
        dialog = NumbersDialog("youtube", {"day": "2026-12-07", "views": 6_127_900_000, "followers": 5_800_000})
        self.assertEqual(dialog.fields["views"].text(), "6.127.900.000")
        dialog.fields["views"].setText("6.200.000.000")
        self.assertEqual(dialog.values()[3]["views"], 6_200_000_000)
        dialog.deleteLater()

    def test_edit_moves_and_delete(self):
        stats_store.record("youtube", "2026-11-01", db_path=self.db, followers=10)
        row = stats_store.history("youtube", self.db)[0]
        with mock.patch.object(NumbersDialog, "exec", return_value=NumbersDialog.Accepted), \
                mock.patch.object(NumbersDialog, "values",
                                  return_value=("youtube", "2026-11-02", "", {"followers": 11, "views": None,
                                                                             "likes": None, "comments": None})):
            self.page.edit_row(row)
        self.assertEqual([(r["day"], r["followers"]) for r in stats_store.history("youtube", self.db)],
                         [("2026-11-02", 11)])
        self.page.delete_row(stats_store.history("youtube", self.db)[0], confirm=False)
        self.assertEqual(stats_store.history("youtube", self.db), [])


if __name__ == "__main__":
    unittest.main()
