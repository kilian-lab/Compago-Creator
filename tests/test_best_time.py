"""Phase 60: best time to post – learned from the creator's own posts (Sam: "best time to post")."""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import best_time                                  # noqa: E402
from compago.integrations import youtube_public as yp               # noqa: E402
from compago.storage import post_store, settings_store, youtube_store  # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
TODAY = date(2026, 12, 8)                                           # a Tuesday


def utc(local):
    """Local naive datetime -> the UTC text YouTube sends."""
    return local.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def weekly(weeks=8):
    """Each week: Saturday 19:00 does twice as well as Tuesday 10:00."""
    out = []
    saturday = datetime(2026, 12, 5, 19, 0)
    for w in range(weeks):
        sat = saturday - timedelta(weeks=w)
        tue = datetime(sat.year, sat.month, sat.day, 10, 0) - timedelta(days=4)
        out += [{"id": f"s{w}", "title": "Sat", "published_at": utc(sat), "views": 2000 + 10 * w},
                {"id": f"t{w}", "title": "Tue", "published_at": utc(tue), "views": 1000 + 10 * w}]
    return out


class AnalyseTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "b.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_slots(self):
        self.assertEqual([best_time.slot_of(h) for h in (6, 9, 10, 17, 18, 21, 22, 2)], [0, 0, 1, 2, 3, 3, 4, 4])

    def test_finds_saturday_evening_from_public_uploads(self):
        youtube_store.save_public_videos("UCx", weekly(), self.db)
        settings_store.set(yp.CHANNEL, "UCx", self.db)
        result = best_time.for_platform(self.db, "youtube", today=TODAY)
        best = result["best"]
        self.assertEqual((best["day"], best["slot"], best["hour"]), (5, 3, 19))
        self.assertGreater(best["lift"], 0.2)
        self.assertFalse(best["combined"])
        self.assertEqual(result["cells"][1][1][1], 8)                 # 8 Tuesday-morning videos
        when = best_time.next_time(best, datetime(2026, 12, 8, 12, 0))
        self.assertEqual(when, datetime(2026, 12, 12, 19, 0))         # next Saturday 19:00

    def test_other_channels_and_fresh_posts_do_not_count(self):
        youtube_store.save_public_videos("UCold", weekly(), self.db)  # the handle was changed since
        settings_store.set(yp.CHANNEL, "UCnew", self.db)
        self.assertEqual(best_time.collect(self.db, "youtube"), [])
        settings_store.set(yp.CHANNEL, "UCold", self.db)
        samples = best_time.collect(self.db, "youtube")
        late = {s["id"] for s in best_time.score(samples, today=date(2026, 12, 6))}
        self.assertNotIn("s0", late)                                  # Saturday 05.12.: views still climbing
        self.assertIn("s1", late)

    def test_too_few_posts_give_no_advice(self):
        for n in range(3):
            post_store.add_post(f"P{n}", "tiktok", status="published", db_path=self.db,
                                publish_date=str(TODAY - timedelta(days=10 + n)), publish_time="18:00", views=100)
        result = best_time.for_platform(self.db, "tiktok", today=TODAY)
        self.assertIsNone(result["best"])

    def test_planner_posts_with_views_teach_other_platforms(self):
        friday = date(2026, 11, 27)
        for n in range(6):                                            # Friday evening vs. Monday morning
            for day, time, views in ((friday - timedelta(weeks=n), "20:00", 900),
                                     (friday - timedelta(weeks=n, days=4), "08:30", 300)):
                post_store.add_post(f"P{n}{time}", "instagram", status="published", db_path=self.db,
                                    publish_date=str(day), publish_time=time, views=views)
        start = friday - timedelta(weeks=8)
        post_store.add_post("not online", "instagram", status="scheduled", db_path=self.db,
                            publish_date=str(start), publish_time="20:00", views=10_000)
        result = best_time.for_platform(self.db, "instagram", today=TODAY)
        self.assertEqual(result["samples"], 12)
        self.assertEqual(result["best"]["slot"], 3)                   # 18–22
        self.assertEqual(result["best"]["hour"], 20)
        self.assertEqual(best_time.for_platform(self.db, "youtube", today=TODAY)["samples"], 0)


class FetchTest(unittest.TestCase):
    def test_uploads_are_read_in_two_requests(self):
        urls = []

        def fake(url):
            urls.append(url)
            if "playlistItems" in url:
                return {"items": [{"contentDetails": {"videoId": "a"}}, {"contentDetails": {"videoId": "b"}}]}
            return {"items": [{"id": "a", "snippet": {"title": "A", "publishedAt": "2026-12-01T17:00:00Z"},
                               "statistics": {"viewCount": "50", "likeCount": "5"}},
                              {"id": "b", "snippet": {"title": "B"}, "statistics": {}}]}   # no time: left out

        videos = yp.fetch_uploads("UUx", "key", fake)
        self.assertEqual(len(urls), 2)
        self.assertIn("playlistId=UUx", urls[0])
        self.assertIn("id=a%2Cb", urls[1])
        self.assertEqual(videos, [{"id": "a", "title": "A", "published_at": "2026-12-01T17:00:00Z", "views": 50,
                                   "likes": 5, "comments": None}])


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "p.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_button_fills_the_next_good_slot_and_views_are_saved(self):
        from compago.features.planner.view import PostDialog
        youtube_store.save_public_videos("UCx", weekly(), self.db)
        settings_store.set(yp.CHANNEL, "UCx", self.db)
        dialog = PostDialog(self.db)
        when = dialog.suggest_time(datetime(2026, 12, 8, 12, 0))
        self.assertEqual(when.weekday(), 5)
        self.assertEqual(dialog.time.text(), "19:00")
        self.assertEqual(dialog.date.value(), when.date().isoformat())
        dialog.title.setText("Neues Video")
        dialog.views.setText("12.500")
        values = dialog.values()
        self.assertEqual(values["views"], 12500)
        pid = post_store.add_post(db_path=self.db, **values)
        self.assertEqual(post_store.get_post(pid, self.db)["views"], 12500)
        dialog.close()

    def test_no_data_explains_instead(self):
        from compago.features.planner.view import PostDialog
        dialog = PostDialog(self.db)
        self.assertIsNone(dialog.suggest_time())
        self.assertIn("5", dialog.best_label.text())
        self.assertEqual(dialog.values()["views"], None)
        dialog.close()


class CardTest(unittest.TestCase):
    def test_analytics_shows_the_card(self):
        from compago.features.analytics.view import AnalyticsView
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "a.db"
            youtube_store.save_public_videos("UCx", weekly(), db)
            settings_store.set(yp.CHANNEL, "UCx", db)
            page = AnalyticsView(db)
            page.resize(1300, 900)
            page.show()
            app.processEvents()
            self.assertIsNotNone(page.best_card.result["best"])
            self.assertFalse(page.best_card.grab().isNull())
            page.close()


if __name__ == "__main__":
    unittest.main()
