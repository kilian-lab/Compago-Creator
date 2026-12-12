"""Phase 31: YouTube connection against a local fake Google (never the real one)."""

import json
import os
import tempfile
import time
import unittest
import urllib.request
from datetime import date
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.integrations import google, secrets, youtube            # noqa: E402
from compago.integrations.google import GoogleError                  # noqa: E402
from compago.storage import backup, profile_store, stats_store       # noqa: E402
from compago.storage import youtube_store as store                   # noqa: E402
from tests.fake_google import FakeGoogle                             # noqa: E402

KEY = ("123-abc.apps.googleusercontent.com", "GOCSPX-test")
TODAY = date(2026, 12, 2)


class _Connected(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "y.db"
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)
        self.fake = FakeGoogle()
        youtube.set_app_key(*KEY, db_path=self.db)

    def tearDown(self):
        self.fake.close()
        self._tmp.cleanup()

    def connect(self, allow=True):
        sign_in = youtube.start_sign_in(self.db)
        self.assertIn("code_challenge_method=S256", sign_in.url)
        self.assertIn("youtube.readonly", urllib.request.unquote(sign_in.url))
        self.assertNotIn("youtube.upload", sign_in.url)
        page = self.fake.consent(sign_in, allow)
        with mock.patch.object(youtube, "date", mock.Mock(today=lambda: TODAY, fromisoformat=date.fromisoformat)):
            return youtube.finish_sign_in(sign_in, self.db), page


class KeyAndSecretsTest(unittest.TestCase):
    def test_app_key_is_checked_and_stored_encrypted(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "x.db"
            for bad in (("abc", "x"), (KEY[0], " ")):
                with self.assertRaises(ValueError):
                    youtube.set_app_key(*bad, db_path=db)
            youtube.set_app_key(*KEY, db_path=db)
            raw = secrets.path(db).read_bytes()
            self.assertNotIn(b"GOCSPX", raw)                          # not readable in the file
            self.assertEqual(youtube.app_key(db)["client_secret"], "GOCSPX-test")
            secrets.path(db).write_bytes(b"kaputt")
            self.assertIsNone(youtube.app_key(db))                    # broken file: start over, no crash

    def test_no_key_no_sign_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                youtube.start_sign_in(Path(tmp) / "x.db")

    def test_durations(self):
        self.assertEqual(youtube._duration("PT1H2M3S"), 3723)
        self.assertEqual(youtube._duration("PT45S"), 45)
        self.assertEqual(youtube._duration("P1DT1S"), 86401)
        self.assertIsNone(youtube._duration(None) if youtube._duration(None) is None else None)


class ConnectTest(_Connected):
    def test_sign_in_sync_and_everything_is_stored(self):
        channel_id, page = self.connect()
        self.assertIn("Verbunden", page)
        self.assertEqual(channel_id, "UC_test")
        self.assertEqual(youtube.connected(self.db), ["UC_test"])
        c = store.channel(channel_id, self.db)
        self.assertEqual((c["title"], c["subscribers"], c["views"], c["videos"]), ("Sams Kanal", 1234, 98765, 60))
        self.assertTrue(Path(c["avatar_path"]).exists())
        videos = store.videos(channel_id, self.db)
        self.assertEqual(len(videos), 60)                             # two pages of 50
        first = store.video("vid000", self.db)
        self.assertEqual((first["duration_s"], first["privacy"], first["publish_at"]), (483, "private", "2026-12-24T18:00:00Z"))
        self.assertTrue(Path(first["thumb_path"]).exists())
        start, end = store.period(28, date(2026, 12, 1))
        rows = store.days(channel_id, start, end, self.db)
        self.assertEqual(len(rows), 28)
        t = store.totals(rows)
        self.assertEqual((t["net_subs"], t["likes"]), (56, 224))
        self.assertAlmostEqual(t["engagement"], (8 + 2 + 1) * 28 / t["views"] * 100)
        self.assertEqual(len(store.ranking(channel_id, str(start), str(end), self.db)), 60)
        self.assertNotIn(b"refresh-1", secrets.path(self.db).read_bytes())
        # Phase 55: the sync also writes today's channel numbers into Analytics
        rows = stats_store.history("youtube", self.db)
        self.assertEqual([(r["day"], r["followers"], r["views"], r["note"]) for r in rows],
                         [(TODAY.isoformat(), 1234, 98765, "YouTube-Sync")])

    def test_denied_and_wrong_state(self):
        sign_in = youtube.start_sign_in(self.db)
        bad = urllib.request.Request(sign_in.redirect + "/?state=falsch&code=good-code")
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(bad, timeout=5)                    # someone else's call is ignored
        self.assertIn("Nicht verbunden", self.fake.consent(sign_in, allow=False))
        with self.assertRaises(GoogleError):
            youtube.finish_sign_in(sign_in, self.db)
        self.assertEqual(youtube.connected(self.db), [])

    def test_expired_quota_offline(self):
        channel_id, _ = self.connect()
        self.fake.access = "neu"                                     # access token ran out: renewed silently
        youtube.sync(channel_id, self.db)
        self.assertGreater(self.fake.refreshes, 0)
        self.fake.fail = "quota"
        with self.assertRaises(GoogleError) as quota:
            youtube.sync(channel_id, self.db)
        self.assertEqual(quota.exception.kind, "quota")
        self.fake.fail = "expired"                                   # Sam revoked access in his Google account
        with self.assertRaises(GoogleError) as expired:
            youtube.sync(channel_id, self.db)
        self.assertEqual(expired.exception.kind, "expired")
        self.assertEqual(store.channel(channel_id, self.db)["subscribers"], 1234)   # old numbers stay
        self.fake.close()
        with mock.patch.dict(google.ENDPOINTS, token="http://127.0.0.1:9/token"):
            with self.assertRaises(GoogleError) as offline:
                youtube._session(channel_id, self.db).get("data", "channels", part="id")
        self.assertEqual(offline.exception.kind, "offline")
        self.fake = FakeGoogle()

    def test_video_details_and_disconnect(self):
        channel_id, _ = self.connect()
        youtube.sync_video(channel_id, "vid003", self.db, today=TODAY)
        self.assertTrue(store.days(channel_id, "2026-01-01", "2026-12-31", self.db, "vid003"))
        self.assertEqual(len(store.retention("vid003", self.db)), 10)
        store.set_video("vid003", self.db, category="Tutorial")
        self.assertEqual(store.categories(channel_id, self.db), ["Tutorial"])
        youtube.sync(channel_id, self.db)                             # a new sync keeps Sam's fields
        self.assertEqual(store.video("vid003", self.db)["category"], "Tutorial")
        thumb = store.video("vid003", self.db)["thumb_path"]
        self.assertTrue(youtube.disconnect(channel_id, self.db))
        self.assertIn("refresh-1", self.fake.revoked)
        self.assertEqual((youtube.connected(self.db), store.channels(self.db)), ([], []))
        self.assertFalse(Path(thumb).exists())
        self.assertEqual(store.videos(channel_id, self.db), [])

    def test_two_channels_and_backups_without_tokens(self):
        first, _ = self.connect()
        self.fake.channel, self.fake.title = "UC_zwei", "Zweiter Kanal"
        second, _ = self.connect()
        self.assertEqual(set(youtube.connected(self.db)), {first, second})
        self.assertEqual(youtube.active_channel(self.db), second)
        youtube.set_active(first, self.db)
        self.assertEqual(youtube.active_channel(self.db), first)
        copy = backup.create(self.db)
        self.assertNotIn(b"refresh-1", copy.read_bytes())

    def test_auto_sync_timing(self):
        channel_id, _ = self.connect()
        self.assertFalse(youtube.due(channel_id, self.db))
        self.assertTrue(youtube.due(channel_id, self.db, now=youtube.last_sync(channel_id, self.db) + 4 * 3600))


class FiguresTest(unittest.TestCase):
    def test_totals_with_missing_values(self):
        rows = [dict.fromkeys(store.DAY_FIELDS) | {"day": "2026-01-01"}]
        t = store.totals(rows)
        self.assertIsNone(t["views"])
        self.assertIsNone(t["engagement"])
        self.assertIsNone(t["net_subs"])
        self.assertEqual(store.previous(date(2026, 1, 8), date(2026, 1, 14)), (date(2026, 1, 1), date(2026, 1, 7)))
        weeks = store.uploads_per_week([{"published_at": "2026-11-30T10:00:00Z"}, {"published_at": None}],
                                       weeks=2, today=date(2026, 12, 2))
        self.assertEqual(weeks, [("2026-11-23", 0), ("2026-11-30", 1)])


if __name__ == "__main__":
    unittest.main()


class TokenErrorTest(unittest.TestCase):
    """v0.63.1: Google answers 401 for a wrong client secret too – that is not an expired sign-in."""

    def answer(self, status, payload):
        import http.server, threading
        body = json.dumps(payload).encode()

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):                                       # noqa: N802
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                self.send_response(status)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.handle_request, daemon=True).start()
        try:
            google._request(f"http://127.0.0.1:{server.server_port}/token", {"x": "1"})
        except GoogleError as error:
            return error
        finally:
            server.server_close()

    def test_wrong_client_is_not_expired(self):
        error = self.answer(401, {"error": "invalid_client", "error_description": "The OAuth client was not found."})
        self.assertEqual(error.kind, "client")
        self.assertIn("Client-Secret", str(error))
        self.assertIn("not found", str(error))

    def test_revoked_refresh_token_is_expired(self):
        error = self.answer(400, {"error": "invalid_grant", "error_description": "Token has been expired or revoked."})
        self.assertEqual(error.kind, "expired")


class FailedFirstSyncTest(_Connected):
    """v0.65.3 (developer: "bei analytics steht alles connected bei youtube studio steht aber" Nicht
    verbunden): both pages read youtube.state(); a failed first sync is shown, kept and not repeated
    at once."""

    def _fail_reports(self):
        answer = self.fake.answer

        def failing(path, q):
            if path.endswith("/reports"):
                self.fake.fail = "quota"
            return answer(path, q)
        self.fake.answer = failing

    def test_failed_first_sync_keeps_the_channel_and_the_reason(self):
        self._fail_reports()
        with self.assertRaises(GoogleError):
            self.connect()
        now = youtube.state(self.db)
        self.assertEqual(now["channel_id"], "UC_test")
        self.assertEqual(now["channel"]["title"], "Sams Kanal")          # known although the sync failed
        self.assertIn("Tageslimit", now["error"])
        self.assertIsNone(now["last_sync"])
        self.assertFalse(youtube.due("UC_test", self.db))                # no endless retry loop
        self.assertTrue(youtube.due("UC_test", self.db, now=time.time() + 31 * 60))
        self.fake.answer, self.fake.fail = type(self.fake).answer.__get__(self.fake), None
        with mock.patch.object(youtube, "date", mock.Mock(today=lambda: TODAY, fromisoformat=date.fromisoformat)):
            youtube.sync("UC_test", self.db)
        self.assertIsNone(youtube.state(self.db)["error"])               # a working sync clears it

    def test_studio_and_integrations_agree(self):
        from PySide6.QtWidgets import QApplication
        from compago.features.creator.view import CreatorView
        from compago.features.integrations.view import IntegrationsView
        QApplication.instance() or QApplication([])
        self._fail_reports()
        with self.assertRaises(GoogleError):
            self.connect()
        store.forget_channel("UC_test", self.db)                         # signed in, channel not stored yet
        studio, integrations = CreatorView(self.db), IntegrationsView(self.db)
        self.assertEqual(studio.stack.currentIndex(), 1)
        self.assertNotEqual(studio.info_label.text(), "Nicht verbunden")
        self.assertEqual(studio.channel_name.text(), "Kanal wird geladen …")
        self.assertIn("Tageslimit", studio.status.text())
        self.assertIn("verbunden", integrations.cards["youtube"].status.text())
        self.assertIn("fehlgeschlagen", integrations.cards["youtube"].status.text())
