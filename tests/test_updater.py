"""Phase 59: updates inside the app – check, download with checksum, start the Setup silently."""

import hashlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago import __version__                                    # noqa: E402
from compago.integrations import updater                           # noqa: E402
from compago.storage import notification_store                     # noqa: E402
from compago.ui import update_panel                                # noqa: E402
from compago.ui.qt import application                              # noqa: E402

app = application()
FEED = "https://updates.example.com/compago/latest.json"
SETUP = b"MZ fake setup " * 1000


def bump(version, by=1):
    major, minor, patch = updater.parse(version)
    return f"{major}.{minor + by}.0"


class FakeServer:
    """Answers the feed and the Setup like a web server would."""

    def __init__(self, version=None, sha=None, file="Compago-Creator-Setup-vX-beta.exe", body=SETUP):
        self.feed = {"version": version or bump(__version__), "file": file, "size": len(body),
                     "sha256": sha or hashlib.sha256(body).hexdigest(), "notes": "Neu: Updates in der App"}
        self.body, self.urls = body, []

    def __call__(self, url, timeout=15):
        self.urls.append(url)
        data = json.dumps(self.feed).encode() if url.endswith(".json") else self.body
        answer = io.BytesIO(data)
        answer.headers = {"Content-Length": str(len(data))}
        return answer


class CheckTest(unittest.TestCase):
    def test_versions(self):
        self.assertTrue(updater.newer("0.59.0", "0.58.9"))
        self.assertTrue(updater.newer("1.0.0", "0.99.9"))
        self.assertFalse(updater.newer("0.58.0", "0.58.0"))
        self.assertFalse(updater.newer("0.9.0", "0.10.0"))           # numbers, not text

    def test_newer_release_found_with_full_address(self):
        release = updater.check(FEED, opener=FakeServer())
        self.assertEqual(release["version"], bump(__version__))
        self.assertEqual(release["url"], "https://updates.example.com/compago/Compago-Creator-Setup-vX-beta.exe")
        self.assertEqual(release["notes"], "Neu: Updates in der App")

    def test_same_version_means_no_update(self):
        self.assertIsNone(updater.check(FEED, opener=FakeServer(version=__version__)))

    def test_refuses_unsafe_or_broken(self):
        with self.assertRaises(updater.UpdateError):
            updater.check("http://updates.example.com/latest.json", opener=FakeServer())
        with self.assertRaises(updater.UpdateError):
            updater.check(FEED, opener=FakeServer(sha="nope"))
        with self.assertRaises(updater.UpdateError):
            updater.check(FEED, opener=FakeServer(file="http://evil.example.com/x.exe"))
        with self.assertRaises(updater.UpdateError):                  # no source set up yet
            with mock.patch.object(updater, "UPDATE_FEED", ""), mock.patch.object(updater, "UPDATE_FEED_LINUX", ""), \
                    mock.patch.dict(os.environ, {}, clear=False):          # Linux reads its own feed
                os.environ.pop("COMPAGO_UPDATE_FEED", None)
                updater.check()

    def test_offline_is_a_readable_error(self):
        def offline(url, timeout=15):
            raise OSError("no network")
        with self.assertRaises(updater.UpdateError):
            updater.check(FEED, opener=offline)


class DownloadTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_download_checks_the_checksum(self):
        server = FakeServer()
        release = updater.check(FEED, opener=server)
        seen = []
        path = updater.download(release, self.folder, seen.append, opener=server)
        self.assertEqual(path.read_bytes(), SETUP)
        self.assertEqual(seen[-1], 1.0)

    def test_wrong_file_is_deleted(self):
        server = FakeServer(sha=hashlib.sha256(b"other").hexdigest())
        release = updater.check(FEED, opener=server)
        with self.assertRaises(updater.UpdateError):
            updater.download(release, self.folder, opener=server)
        self.assertEqual(list(self.folder.iterdir()), [])

    @unittest.skipUnless(sys.platform == "win32", "PowerShell + Setup.exe")
    def test_install_command_is_silent_and_relaunches(self):
        cmd = updater.install_command(Path("C:/O'Neil/setup.exe"), "C:/apps/Compago.exe")
        self.assertEqual(cmd[0], "powershell.exe")
        script = cmd[-1]
        self.assertIn(r"-Wait -FilePath 'C:\O''Neil\setup.exe'", script)      # quotes doubled
        self.assertIn("'/SILENT'", script)
        self.assertTrue(script.endswith("Start-Process -FilePath 'C:/apps/Compago.exe'"))   # then Compago again
        self.assertFalse(updater.installed())                        # tests run from source

    def test_linux_has_its_own_feed(self):
        with mock.patch.dict(os.environ, {"COMPAGO_UPDATE_FEED": ""}), \
                mock.patch.object(sys, "platform", "linux"):
            self.assertTrue(updater.feed_url().endswith("/latest-linux.json"))
        with mock.patch.dict(os.environ, {"COMPAGO_UPDATE_FEED": ""}), \
                mock.patch.object(sys, "platform", "win32"):
            self.assertTrue(updater.feed_url().endswith("/latest.json"))

    def test_appimage_is_downloaded_under_its_name_and_put_in_place(self):
        body = b"\x7fELF fake appimage " * 500
        server = FakeServer(file="Compago-Creator-v9.9.9-beta-x86_64.AppImage", body=body)
        release = updater.check(FEED, opener=server)
        self.assertEqual(release["file"], "Compago-Creator-v9.9.9-beta-x86_64.AppImage")
        with mock.patch.object(sys, "platform", "linux"):
            path = updater.download(release, self.folder, opener=server)
        self.assertEqual(path.name, "Compago-Creator-v9.9.9-beta-x86_64.AppImage")
        running = self.folder / "Compago.AppImage"
        running.write_bytes(b"old version")
        target = updater.replace_appimage(path, running)
        self.assertEqual(target, running)
        self.assertEqual(running.read_bytes(), body)
        self.assertTrue(os.access(running, os.X_OK) or os.name == "nt")
        self.assertFalse(path.exists())                               # the download is cleaned up
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), ["Compago.AppImage"])

    def test_replacing_without_an_appimage_says_why(self):
        with mock.patch.dict(os.environ, {"APPIMAGE": ""}):
            with self.assertRaises(updater.UpdateError):
                updater.replace_appimage(self.folder / "new.AppImage")

    def test_strange_file_names_from_the_feed_are_not_used(self):
        server = FakeServer(file="../../evil name.sh")
        release = updater.check(FEED, opener=server)
        with mock.patch.object(sys, "platform", "linux"):
            path = updater.download(release, self.folder, opener=server)
        self.assertEqual(path.parent, self.folder)
        self.assertTrue(path.name.endswith(".AppImage"))


def wait(panel, seconds=5):
    end = time.time() + seconds
    while panel._job is not None and time.time() < end:
        app.processEvents()
        time.sleep(0.02)
    panel._check_job()


class PanelTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "u.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_up_to_date(self):
        panel = update_panel.UpdatePanel(self.db)
        with mock.patch.object(updater, "check", return_value=None):
            panel.check()
            wait(panel)
        self.assertIn(__version__, panel.status.text())
        self.assertTrue(panel.update_button.isHidden())

    def test_new_version_installed_app_downloads_and_starts_setup(self):
        panel = update_panel.UpdatePanel(self.db)
        server = FakeServer()
        release = updater.check(FEED, opener=server)
        with mock.patch.object(updater, "check", return_value=release), \
                mock.patch.object(updater, "installed", return_value=True):
            panel.check()
            wait(panel)
        self.assertFalse(panel.update_button.isHidden())
        self.assertEqual(panel.notes.text(), "Neu: Updates in der App")
        real = updater.download
        with mock.patch.object(updater, "download", lambda r, f, p: real(r, self._tmp.name, p, opener=server)), \
                mock.patch.object(update_panel.subprocess, "Popen") as popen, \
                mock.patch.object(updater, "linux", return_value=False), \
                mock.patch.object(update_panel.QTimer, "singleShot") as later:
            panel.install()
            wait(panel)
        cmd = popen.call_args[0][0]
        self.assertEqual(cmd[0], "powershell.exe")
        self.assertIn(".exe' -ArgumentList '/SILENT'", cmd[-1])
        later.assert_called_once()                                    # then Compago quits

    def test_from_source_only_tells(self):
        panel = update_panel.UpdatePanel(self.db)
        release = updater.check(FEED, opener=FakeServer())
        with mock.patch.object(updater, "check", return_value=release):
            panel.check()
            wait(panel)
        self.assertTrue(panel.update_button.isHidden())

    def test_error_shown(self):
        panel = update_panel.UpdatePanel(self.db)
        with mock.patch.object(updater, "check", side_effect=updater.UpdateError("Keine Verbindung")):
            panel.check()
            wait(panel)
        self.assertEqual(panel.status.text(), "Keine Verbindung")

    def test_auto_check_setting(self):
        panel = update_panel.UpdatePanel(self.db)
        self.assertTrue(panel.auto_box.isChecked())
        panel.auto_box.setChecked(False)
        self.assertFalse(updater.auto_check(self.db))

    def test_start_check_makes_one_notification(self):
        release = updater.check(FEED, opener=FakeServer())
        with mock.patch.dict(os.environ, {"COMPAGO_UPDATE_FEED": FEED}), \
                mock.patch.object(update_panel, "START_DELAY_MS", 0), \
                mock.patch.object(updater, "check", return_value=release):
            for _ in range(2):                                        # two starts: still one notification
                timer = update_panel.check_on_start(None, self.db)
                end = time.time() + 5
                while timer.isActive() or time.time() < end and not notification_store.list_notifications(self.db):
                    app.processEvents()
                    time.sleep(0.02)
                    if time.time() > end:
                        break
        items = notification_store.list_notifications(self.db)
        self.assertEqual(len(items), 1)
        self.assertIn(release["version"], items[0]["title"])

    def test_no_start_check_without_source_or_when_off(self):
        with mock.patch.dict(os.environ, {"COMPAGO_UPDATE_FEED": ""}), mock.patch.object(updater, "UPDATE_FEED", ""), \
                mock.patch.object(updater, "UPDATE_FEED_LINUX", ""):
            self.assertIsNone(update_panel.check_on_start(None, self.db))
        updater.set_auto_check(False, self.db)
        with mock.patch.dict(os.environ, {"COMPAGO_UPDATE_FEED": FEED}):
            self.assertIsNone(update_panel.check_on_start(None, self.db))


if __name__ == "__main__":
    unittest.main()
