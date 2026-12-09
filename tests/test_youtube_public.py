"""Phase 55 (06.12.2026, "im trying it doesnt work"): YouTube's public numbers with a plain API key."""

import os
import tempfile
import time
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                            # noqa: E402

from compago.features.analytics.view import AnalyticsView                   # noqa: E402
from compago.features.integrations.view import IntegrationsView             # noqa: E402
from compago.integrations import youtube_public as yp                       # noqa: E402
from compago.integrations.google import GoogleError                         # noqa: E402
from compago.storage import stats_store                                     # noqa: E402
from compago.ui.qt import application                                       # noqa: E402

app = application()
KEY = "AIza" + "x" * 35
ANSWER = {"items": [{"snippet": {"title": "YourChannel"},
                     "statistics": {"subscriberCount": "1234", "viewCount": "56789", "videoCount": "12",
                                    "hiddenSubscriberCount": False}}]}


class Fake:
    def __init__(self, answer=ANSWER):
        self.urls, self.answer = [], answer

    def __call__(self, url):
        self.urls.append(url)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class RulesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "y.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_what_people_type_becomes_a_query(self):
        self.assertEqual(yp.query("@YourChannel"), {"forHandle": "@YourChannel"})
        self.assertEqual(yp.query("YourChannel"), {"forHandle": "@YourChannel"})
        self.assertEqual(yp.query("https://www.youtube.com/@YourChannel/videos"), {"forHandle": "@YourChannel"})
        uc = "UC" + "a" * 22
        self.assertEqual(yp.query(f"https://www.youtube.com/channel/{uc}"), {"id": uc})
        self.assertEqual(yp.query(uc), {"id": uc})
        self.assertIsNone(yp.query("  "))

    def test_key_is_checked_and_kept_secret(self):
        with self.assertRaises(ValueError):
            yp.set_api_key("hallo", self.db)
        yp.set_api_key(KEY, self.db)
        self.assertEqual(yp.api_key(self.db), KEY)

    def test_sync_writes_analytics_and_keeps_hand_entered_likes(self):
        yp.set_api_key(KEY, self.db)
        today = date(2026, 12, 6)
        stats_store.record("youtube", today, "von Hand", self.db, likes=40)
        fake = Fake()
        found = yp.sync("@YourChannel", self.db, request=fake, today=today, now=1000)
        self.assertIn("forHandle=%40YourChannel", fake.urls[0])
        self.assertEqual((found["followers"], found["views"], found["videos"]), (1234, 56789, 12))
        row = stats_store.history("youtube", self.db)[0]
        self.assertEqual((row["followers"], row["views"], row["likes"]), (1234, 56789, 40))

    def test_hidden_count_stays_empty_and_unknown_channel_is_said(self):
        hidden = {"items": [{"snippet": {}, "statistics": {"viewCount": "5", "hiddenSubscriberCount": True}}]}
        self.assertIsNone(yp.fetch("@x", KEY, Fake(hidden))["followers"])
        with self.assertRaises(LookupError):
            yp.fetch("@gibtsnicht", KEY, Fake({"items": []}))

    def test_due_once_a_day_and_not_hammering_after_a_failure(self):
        self.assertFalse(yp.due(self.db))                                  # no key, no name
        yp.set_api_key(KEY, self.db)
        stats_store.save_profile("youtube", "@YourChannel", None, self.db)
        self.assertTrue(yp.due(self.db, now=10_000_000))
        with self.assertRaises(GoogleError):
            yp.sync("@YourChannel", self.db, request=Fake(GoogleError("offline", "offline")), now=10_000_000)
        self.assertFalse(yp.due(self.db, now=10_000_000 + 60))            # failed: wait an hour
        self.assertTrue(yp.due(self.db, now=10_000_000 + 3700))
        yp.sync("@YourChannel", self.db, request=Fake(), now=10_000_000 + 3700)
        self.assertFalse(yp.due(self.db, now=10_000_000 + 3800))           # done: tomorrow again


class PagesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "p.db"

    def tearDown(self):
        self._tmp.cleanup()

    def wait(self, page):
        for _ in range(100):
            QTest.qWait(20)
            if page._job is None:
                return

    def test_sams_way_name_key_numbers(self):
        page = IntegrationsView(self.db)
        page.resize(1300, 800)
        page.show()
        card = page.cards["youtube"]
        card.handle.setText("@YourChannel")
        with mock.patch("compago.features.integrations.view.ApiKeyDialog.exec", return_value=0):
            page.fetch_button.click()                                      # no key yet: asks for one
        self.assertFalse(stats_store.history("youtube", self.db))
        yp.set_api_key(KEY, self.db)
        page.refresh()
        self.assertEqual(page.fetch_button.text(), "Zahlen holen")
        self.assertEqual(page.cards["youtube"].handle.text(), "@YourChannel")   # typed name survived
        real_fetch = yp.fetch
        with mock.patch("compago.integrations.youtube_public.fetch",
                        side_effect=lambda h, k, request=None: real_fetch(h, k, Fake())):
            page.fetch_youtube()
            self.wait(page)
        self.assertIn("1.234 Abonnenten", page.fetch_note.text())
        self.assertEqual(stats_store.history("youtube", self.db)[0]["followers"], 1234)
        self.assertEqual(page.cards["youtube"].status.text(), "öffentliche Zahlen · automatisch")
        page.close()

    def test_errors_are_shown_in_words(self):
        yp.set_api_key(KEY, self.db)
        page = IntegrationsView(self.db)
        page.cards["youtube"].handle.setText("@niemand")
        with mock.patch("compago.integrations.youtube_public.fetch", side_effect=LookupError("YouTube kennt diesen Kanal nicht.")):
            page.fetch_youtube()
            self.wait(page)
        self.assertIn("YouTube kennt diesen Kanal nicht", page.fetch_note.text())
        self.assertTrue(page.fetch_button.isEnabled())
        page.close()

    def test_empty_analytics_points_to_the_automatic_way(self):
        page = AnalyticsView(self.db)
        sent = []
        page.feature_requested.connect(sent.append)
        go = page.rows.itemAt(1).widget()
        go.click()
        self.assertEqual(sent, ["integrations"])



if __name__ == "__main__":
    unittest.main()
