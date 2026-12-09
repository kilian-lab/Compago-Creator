"""Phase 55: the creator data - posts, platform numbers, profiles, platform rules."""

import tempfile
import unittest
from contextlib import closing
from datetime import date
from pathlib import Path

from compago.core import platforms
from compago.storage import content_store, database, migrations, post_store, stats_store


class CreatorStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "c.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_post_lifecycle(self):
        pid = post_store.add_post("  Setup   Tour ", "tiktok", "short", db_path=self.db,
                                  publish_date="2026-12-10", hashtags="setup, #desk #Setup")
        post = post_store.get_post(pid, self.db)
        self.assertEqual(post["title"], "Setup Tour")
        self.assertEqual(post["hashtags"], "#setup #desk")                 # each once, with #
        self.assertEqual(post_store.move(pid, +1, self.db), "script")
        self.assertEqual(post_store.move(pid, -5, self.db), "idea")         # stops at the start
        for _ in range(9):
            post_store.move(pid, +1, self.db)
        self.assertEqual(post_store.get_post(pid, self.db)["status"], "published")
        with self.assertRaises(ValueError):
            post_store.add_post("x", status="nope", db_path=self.db)
        with self.assertRaises(ValueError):
            post_store.update_post(pid, self.db, publish_date="10.12.2026")
        post_store.delete_post(pid, self.db)
        self.assertIsNone(post_store.get_post(pid, self.db))

    def test_order_upcoming_and_week(self):
        today = date(2026, 12, 9)                                            # a Wednesday
        a = post_store.add_post("Später", db_path=self.db, publish_date="2026-12-12", status="scheduled")
        b = post_store.add_post("Ohne Datum", db_path=self.db)
        c = post_store.add_post("Überfällig", db_path=self.db, publish_date="2026-12-07", status="editing")
        d = post_store.add_post("Online", db_path=self.db, publish_date="2026-12-08", status="published")
        self.assertEqual([p["id"] for p in post_store.list_posts(self.db)], [c, d, a, b])
        self.assertEqual([p["id"] for p in post_store.upcoming(self.db, today=today)], [c, a])
        stats = post_store.week_stats(self.db, today=today)
        self.assertEqual(stats, {"published": 1, "planned": 2, "ideas": 1, "overdue": 1})
        self.assertEqual([p["id"] for p in post_store.list_posts(self.db, platform="tiktok")], [])
        self.assertEqual(len(post_store.by_status(post_store.list_posts(self.db))["idea"]), 1)

    def test_old_pipeline_items_are_copied_once(self):
        item = content_store.add_item("Altes Video", "Schnitt", self.db)
        with closing(database.connect(self.db)) as conn, conn:          # back to before Phase 55
            conn.execute("DELETE FROM posts")
            conn.execute("DELETE FROM schema_version WHERE version >= 19")
        with closing(database.connect(self.db)) as conn:
            self.assertEqual(migrations.current_version(conn), migrations.LATEST)   # connect() migrated again
        posts = post_store.list_posts(self.db)
        self.assertEqual([(p["title"], p["status"], p["platform"], p["source_item"]) for p in posts],
                         [("Altes Video", "editing", "youtube", item)])
        self.assertIsNotNone(content_store.get_item(item, self.db))     # the original stays

    def test_numbers(self):
        stats_store.record("youtube", date(2026, 11, 1), db_path=self.db, followers=100, views=1000)
        stats_store.record("youtube", date(2026, 12, 1), db_path=self.db, followers=150, views=1800)
        stats_store.record("youtube", date(2026, 12, 1), db_path=self.db, followers=160)   # same day: replaced
        rows = stats_store.history("youtube", self.db)
        self.assertEqual([(r["day"], r["followers"], r["views"]) for r in rows],
                         [("2026-11-01", 100, 1000), ("2026-12-01", 160, None)])
        summary = stats_store.summary("youtube", self.db, days=30, today=date(2026, 12, 2))
        self.assertEqual(summary["followers"], (160, 60))
        self.assertEqual(summary["views"], (1000, None))                 # only one value: no change
        self.assertEqual(summary["likes"], (None, None))
        with self.assertRaises(ValueError):
            stats_store.record("youtube", db_path=self.db, followers=-1)
        self.assertEqual(stats_store.platforms_with_numbers(self.db), ["youtube"])

    def test_profiles(self):
        stats_store.save_profile("instagram", "@sam", 10000, self.db)
        self.assertEqual(stats_store.profiles(self.db)["instagram"]["handle"], "@sam")
        stats_store.save_profile("instagram", "", None, self.db)          # emptied = removed
        self.assertEqual(stats_store.profiles(self.db), {})


class PlatformTest(unittest.TestCase):
    def test_links_and_limits(self):
        self.assertEqual(platforms.profile_link("youtube", "@sam"), "https://www.youtube.com/@sam")
        self.assertEqual(platforms.profile_link("instagram", "https://x.y/z"), "https://x.y/z")
        self.assertEqual(platforms.profile_link("other", "abc"), "")
        self.assertEqual(platforms.get("gibtsnicht").id, "other")
        self.assertEqual(platforms.check_text("x", text="a" * 280), [])
        self.assertEqual([f for f, _ in platforms.check_text("x", text="a" * 281)], ["text"])
        tags = ["#t%d" % i for i in range(31)]
        self.assertEqual([f for f, _ in platforms.check_text("instagram", hashtags=tags)], ["hashtags"])
        self.assertEqual(platforms.STATUS_KEYS, list(post_store.STATUSES))
        self.assertEqual(platforms.FORMAT_KEYS, list(post_store.FORMATS))


if __name__ == "__main__":
    unittest.main()
