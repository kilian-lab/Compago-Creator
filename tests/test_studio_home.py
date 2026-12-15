"""Phase 58: the studio look – Burgund colours and the animated Home cards with diagrams."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor                                                  # noqa: E402

from compago.core import dashboard as rules                                       # noqa: E402
from compago.storage import post_store, settings_store, stats_store               # noqa: E402
from compago.ui import appearance, theme                                          # noqa: E402
from compago.ui.home import studio_cards as studio                                # noqa: E402
from compago.ui.home.dashboard_board import DashboardBoard                        # noqa: E402
from compago.ui.qt import application                                             # noqa: E402

app = application()


class BurgundyTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_light_wine_red_and_readable(self):
        appearance.apply({**appearance.DEFAULTS, "preset": "burgundy"})
        self.assertTrue(theme.LIGHT)
        self.assertEqual(theme.ACCENT_HEX, "#7A1F33")
        self.assertLess(QColor(theme.TEXT_HEX).lightnessF(), 0.2)
        self.assertEqual(appearance.warnings(theme), [])


class DataTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "s.db"
        self.today = date(2026, 12, 7)                       # a Monday

    def tearDown(self):
        self._tmp.cleanup()

    def test_daily_total_carries_values_forward_and_sums_platforms(self):
        self.assertEqual(studio.daily_total("followers", self.db, today=self.today), [])
        stats_store.record("youtube", "2026-12-01", db_path=self.db, followers=100)
        stats_store.record("youtube", "2026-12-05", db_path=self.db, followers=130)
        stats_store.record("tiktok", "2026-12-03", db_path=self.db, followers=50)
        series = dict(studio.daily_total("followers", self.db, days=7, today=self.today))
        self.assertNotIn("2026-11-30", series)                          # nothing known yet that day
        self.assertEqual(series["2026-12-01"], 100)
        self.assertEqual(series["2026-12-04"], 150)                     # 100 carried + 50
        self.assertEqual(series["2026-12-07"], 180)

    def test_weekly_posts_and_mix(self):
        for day, status, pf in (("2026-12-07", "published", "youtube"), ("2026-12-09", "scheduled", "tiktok"),
                                ("2026-12-02", "published", "youtube"), ("2026-10-01", "published", "x")):
            post_store.add_post("p", pf, status=status, db_path=self.db, publish_date=day)
        self.assertEqual(studio.weekly_posts(self.db, weeks=3, today=self.today), [0, 1, 2])
        self.assertEqual(studio.weekly_posts(self.db, weeks=3, published_only=True, today=self.today), [0, 1, 1])
        mix = studio.platform_mix(self.db)
        self.assertEqual([(pl.id, n) for pl, n in mix][0], ("youtube", 2))
        self.assertEqual(sum(n for _, n in mix), 4)


class BoardUpgradeTest(unittest.TestCase):
    def test_untouched_old_creator_view_becomes_studio(self):
        old = {"name": "Creator", "widgets": [rules.widget(k, w, i + 1) for i, (k, w) in enumerate(rules.OLD_CREATOR)]}
        state = {"active": 0, "boards": [old, rules.new_board("Standard")]}
        self.assertTrue(rules.studio_upgrade(state))
        self.assertEqual([w["type"] for w in state["boards"][0]["widgets"]][:3], ["hero", "calendar", "kpis"])
        self.assertEqual(state["boards"][1]["widgets"], rules.new_board("Standard")["widgets"])
        self.assertFalse(rules.studio_upgrade(state))                   # nothing left to do

    def test_changed_creator_view_stays(self):
        old = {"name": "Creator", "widgets": [rules.widget(k, w, i + 1) for i, (k, w) in enumerate(rules.OLD_CREATOR)]}
        old["widgets"][0]["config"] = {"title": "Mine"}
        state = {"active": 0, "boards": [old]}
        self.assertFalse(rules.studio_upgrade(state))
        self.assertEqual(state["boards"][0]["widgets"][0]["type"], "creator_week")

    def test_new_types_are_known_and_clean_keeps_them(self):
        for kind in ("hero", "kpis", "growth_chart", "post_mix"):
            self.assertIn(kind, rules.WIDGETS)
        state = rules.clean(rules.default())
        self.assertEqual([w["type"] for w in state["boards"][0]["widgets"]],
                         [k for k, _ in rules.PRESETS["Creator"]])

    def test_board_upgrades_stored_old_view_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "b.db"
            old = {"name": "Creator", "widgets": [rules.widget(k, w, i + 1) for i, (k, w) in enumerate(rules.OLD_CREATOR)]}
            settings_store.set("dashboards", {"active": 0, "boards": [old]}, db)
            for key in ("dashboards_phase34", "dashboards_phase55"):
                settings_store.set(key, True, db)
            board = DashboardBoard({}, db)
            self.assertEqual(board.state["boards"][0]["widgets"][0]["type"], "hero")
            self.assertTrue(settings_store.get("dashboards_phase58", False, db))
            board.deleteLater()


class CardsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "c.db"

    def tearDown(self):
        self._tmp.cleanup()

    def cards(self):
        return [studio.HeroCard(), studio.KpiCard(), studio.GrowthChartCard(), studio.PostMixCard()]

    def test_empty_database(self):
        hero, kpis, growth, mix = self.cards()
        for card in (hero, kpis, growth, mix):
            card.load(self.db)
        self.assertEqual(hero.value, 0.0)
        self.assertEqual(hero.takt.days, [[] for _ in range(7)])
        self.assertEqual(kpis.tiles["followers"].value.text(), "–")
        self.assertEqual(growth.chart.points, [])
        self.assertEqual(mix.bars.items, [])

    def test_with_numbers(self):
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        post_store.add_post("a", "youtube", status="published", db_path=self.db, publish_date=monday.isoformat())
        post_store.add_post("b", "tiktok", status="scheduled", db_path=self.db,
                            publish_date=(monday + timedelta(days=6)).isoformat())
        stats_store.record("youtube", today - timedelta(days=10), db_path=self.db, followers=1000, views=5000)
        stats_store.record("youtube", today, db_path=self.db, followers=1250, views=9000)
        hero, kpis, growth, mix = self.cards()
        for card in (hero, kpis, growth, mix):
            card.load(self.db)
        self.assertAlmostEqual(hero.value, 0.5)
        self.assertEqual(hero.takt.days[0], [("published", "a", None)])
        self.assertEqual(hero.takt.days[6], [("planned", "b", None)])
        self.assertEqual(hero.figure.text(), "1/2")
        self.assertEqual(kpis.tiles["followers"].value.target, 1250)
        self.assertEqual(kpis.tiles["followers"].badge.text(), "+250")
        self.assertEqual(kpis.tiles["published"].value.target, 1)
        self.assertEqual(growth.chart.points[-1][1], 1250)
        growth.show_kind("views")
        self.assertEqual(growth.chart.points[-1][1], 9000)
        self.assertEqual(len(mix.bars.items), 2)

    def test_signals(self):
        hero, kpis = studio.HeroCard(), studio.KpiCard()
        got = []
        hero.feature_requested.connect(got.append)
        hero.create_requested.connect(got.append)
        kpis.feature_requested.connect(got.append)
        hero.plan_button.click()
        hero.idea_button.click()
        kpis.tiles["views"].clicked.emit()
        self.assertEqual(got, ["planner", "idea", "analytics"])

    def test_paints_without_errors(self):
        stats_store.record("youtube", date.today() - timedelta(days=3), db_path=self.db, followers=10)
        stats_store.record("youtube", date.today(), db_path=self.db, followers=20)
        post_store.add_post("a", "youtube", db_path=self.db, publish_date=date.today().isoformat())
        for card in self.cards():
            card.resize(700, 320)
            card.load(self.db)
            card.show()
            app.processEvents()
            self.assertFalse(card.grab().isNull())
            card.close()


if __name__ == "__main__":
    unittest.main()
