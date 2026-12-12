"""Phase 38: Einstellungen (profile, security, balance, general, notifications, data, about)."""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import stats, user_settings                       # noqa: E402
from compago.features import FEATURES, RAIL_FEATURES                # noqa: E402
from compago.storage import (auth_store, notification_store, profile_store, project_store,  # noqa: E402
                             task_store, time_store)
from compago.system import autostart                                # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class _Db(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "s.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def window(self):
        w = MainWindow(db_path=self.db)
        w.resize(1300, 850)
        w.show()
        self.addCleanup(w.close)
        return w


class StatsTest(_Db):
    def test_overlapping_time_counts_once_and_splits_at_midnight(self):
        day = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=2)
        time_store.add_manual(day, day + timedelta(hours=2), self.db)
        time_store.add_manual(day + timedelta(hours=1), day + timedelta(hours=3), self.db)   # overlaps
        late = day.replace(hour=23)
        time_store.add_manual(late, late + timedelta(hours=2), self.db)                      # over midnight
        per_day = dict(stats.summary(self.db)["chart"])
        self.assertEqual(per_day[day.date()], 3 * 3600 + 3600)
        self.assertEqual(per_day[day.date() + timedelta(days=1)], 3600)

    def test_streaks_and_counts(self):
        today = date(2026, 12, 10)
        days = {today, today - timedelta(days=1), today - timedelta(days=2), today - timedelta(days=5),
                today - timedelta(days=6), today - timedelta(days=7), today - timedelta(days=8)}
        self.assertEqual(stats.streak(days, today), 3)
        self.assertEqual(stats.streak(days - {today}, today), 2)          # today may still come
        self.assertEqual(stats.longest_streak(days), 4)
        self.assertEqual(stats.streak(set(), today), 0)
        t = task_store.add_task("fertig", self.db)
        task_store.set_done(t, True, self.db)
        pid = project_store.add_project("Video", self.db)
        start = datetime.now() - timedelta(hours=3)
        time_store.add_manual(start, start + timedelta(hours=1), self.db, project_id=pid)
        s = stats.summary(self.db)
        self.assertEqual((s["tasks_done"], s["tasks_done_week"]), (1, 1))
        self.assertGreaterEqual(s["streak"], 1)
        self.assertEqual(s["top_projects"][0][0], "Video")
        self.assertEqual(len(s["chart"]), stats.DAYS)
        self.assertEqual(stats.hours_text(3725), "1 h 2 min")


class UserSettingsTest(_Db):
    def test_clean_and_save(self):
        self.assertEqual(user_settings.load(self.db), user_settings.DEFAULTS)
        bad = user_settings.clean({"auto_lock_min": 7, "quiet_from": "25:99", "greeting": "ja",
                                   "avatar_color": "#123456", "start_page": ""})
        self.assertEqual(bad, user_settings.DEFAULTS)
        user_settings.save("auto_lock_min", 15, self.db)
        self.assertEqual(user_settings.load(self.db)["auto_lock_min"], 15)
        with self.assertRaises(ValueError):
            user_settings.save("nope", 1, self.db)

    def test_quiet_hours_over_midnight(self):
        s = dict(user_settings.DEFAULTS, quiet_on=True)                 # 22:00–07:00
        at = lambda h, m=0: datetime(2026, 12, 3, h, m)                   # noqa: E731
        self.assertTrue(user_settings.is_quiet(s, at(23)))
        self.assertTrue(user_settings.is_quiet(s, at(6, 59)))
        self.assertFalse(user_settings.is_quiet(s, at(7)))
        self.assertFalse(user_settings.is_quiet(s, at(12)))
        self.assertFalse(user_settings.is_quiet(dict(s, quiet_on=False), at(23)))
        day = dict(s, quiet_from="12:00", quiet_to="13:00")
        self.assertTrue(user_settings.is_quiet(day, at(12, 30)))
        self.assertFalse(user_settings.is_quiet(day, at(13, 30)))


class FakeReg:
    """Stands in for winreg: the real registry of this PC is never touched in tests."""
    HKEY_CURRENT_USER, REG_SZ = object(), 1

    def __init__(self):
        self.values = {}

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def OpenKey(self, root, key):
        return self._Key()

    CreateKey = OpenKey

    def QueryValueEx(self, k, name):
        if name not in self.values:
            raise OSError
        return self.values[name], 1

    def SetValueEx(self, k, name, _, kind, value):
        self.values[name] = value

    def DeleteValue(self, k, name):
        if name not in self.values:
            raise OSError
        del self.values[name]


class AutostartTest(unittest.TestCase):
    def test_on_and_off_without_touching_the_real_registry(self):
        reg = FakeReg()
        with mock.patch.object(autostart, "_winreg", return_value=reg), \
                mock.patch.object(autostart, "supported", return_value=True), \
                mock.patch.object(autostart.sys, "platform", "win32"):
            self.assertFalse(autostart.is_enabled())
            self.assertTrue(autostart.set_enabled(True))
            self.assertIn("main.py", reg.values["Compago"])
            self.assertFalse(autostart.set_enabled(False))
            self.assertFalse(autostart.set_enabled(False))                # twice is fine

    def test_linux_desktop_file_in_autostart(self):
        with tempfile.TemporaryDirectory() as config, \
                mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": config}), \
                mock.patch.object(autostart.sys, "platform", "linux"):
            self.assertTrue(autostart.supported())
            self.assertFalse(autostart.is_enabled())
            self.assertTrue(autostart.set_enabled(True))
            entry = (Path(config) / "autostart" / "compago.desktop").read_text(encoding="utf-8")
            self.assertIn("[Desktop Entry]", entry)
            self.assertIn("main.py", entry)
            self.assertFalse(autostart.set_enabled(False))
            self.assertFalse(autostart.set_enabled(False))                # twice is fine


class SettingsPageTest(_Db):
    def test_opens_from_the_name_icon_and_ctrl_comma_not_from_the_rail(self):
        self.assertIn("settings", [f.id for f in FEATURES])
        self.assertNotIn("settings", [f.id for f in RAIL_FEATURES])
        w = self.window()
        self.assertNotIn("settings", w.shell.rail.buttons)
        self.assertEqual(w.shell.rail.menu.actions()[0].text().split("\t")[0], "Einstellungen …")
        w.shell.rail.settings_action.trigger()
        self.assertEqual(w.shell.current_key(), "settings")
        self.assertTrue(w.shell.rail.avatar.property("active"))
        self.assertIsNone(w.shell.rail._group.checkedButton())            # no rail icon lit
        w.shell.show_view("tasks")
        self.assertFalse(w.shell.rail.avatar.property("active"))

    def test_every_section_and_profile_save(self):
        w = self.window()
        w.shell.show_view("settings")
        page = w.pages["settings"]
        for key, _ in page.sections.items():
            page.show_section(key, animate=False)
            self.assertEqual(page.current_section(), key)
        page.show_section("profile", animate=False)
        self.assertEqual(page.name_field.text(), "Sam")
        page.name_field.setText("Max")
        page.save_profile()
        self.assertEqual(profile_store.load_profile(self.db)["name"], "Max")
        self.assertEqual(w.shell.rail.avatar.text(), "M")
        page.name_field.setText("")
        page.save_profile()
        self.assertEqual(profile_store.load_profile(self.db)["name"], "Max")   # never empty
        page.avatar_buttons["#8FD3F0"].click()
        self.assertIn("#8FD3F0", w.shell.rail.avatar.styleSheet())
        self.assertEqual(user_settings.load(self.db)["avatar_color"], "#8FD3F0")

    def test_balance_section_shows_the_numbers(self):
        start = datetime.now() - timedelta(hours=4)
        time_store.add_manual(start, start + timedelta(minutes=90), self.db)
        w = self.window()
        w.shell.show_view("settings")
        page = w.pages["settings"]
        page.show_section("stats", animate=False)
        self.assertEqual(page.stat_boxes["all"].value_label.text(), "1 h 30 min")
        self.assertEqual(len(page.chart.days), stats.DAYS)

    def test_notification_switches_and_quiet_hours(self):
        w = self.window()
        w.shell.show_view("settings")
        page = w.pages["settings"]
        page.notify_boxes["toast"].setChecked(False)
        self.assertFalse(notification_store.prefs(self.db)["toast"])
        page.quiet_box.setChecked(True)
        self.assertTrue(user_settings.load(self.db)["quiet_on"])
        page.quiet_box.setChecked(False)
        page.notify_boxes["toast"].setChecked(True)
        with mock.patch.object(user_settings, "is_quiet", return_value=True):
            w.shell._notification_created({"id": 1, "title": "x", "body": "", "category": "aufgabe"})
            self.assertIsNone(w.shell.toast)                               # nothing popped up

    def test_start_page_and_greeting(self):
        user_settings.save("start_page", "tasks", self.db)
        user_settings.save("greeting", False, self.db)
        w = self.window()
        self.assertEqual(w.shell.current_key(), "tasks")
        self.assertIsNone(w.lock_screen.make_greeting())                   # Phase 44: greets at login only
        w.shell.load(profile_store.load_profile(self.db))                   # e.g. after unlocking
        self.assertEqual(w.shell.current_key(), "home")                     # start page only once

    def test_auto_lock_after_idle_time(self):
        auth_store.set_password("test-pass-1", self.db)                     # temporary test database
        w = self.window()
        w.lock_screen.unlocked.emit()                                      # skip the float-away animation
        self.assertFalse(w.is_locked())
        self.assertFalse(w.check_idle(idle_seconds=10_000))                 # off by default
        w.shell.show_view("settings")
        page = w.pages["settings"]
        page.auto_lock.setCurrentIndex(page.auto_lock.findData(5))
        page.auto_lock.activated.emit(page.auto_lock.currentIndex())
        self.assertFalse(w.check_idle(idle_seconds=60))
        self.assertTrue(w.check_idle(idle_seconds=301))
        self.assertTrue(w.is_locked())

    def test_close_keeps_running_only_when_chosen(self):
        w = self.window()
        tray = mock.Mock()
        tray.contextMenu.return_value = object()
        with mock.patch.object(w.shell.notifier, "tray", return_value=tray):
            user_settings.save("close_to_tray", True, self.db)
            w._prefs_changed(user_settings.load(self.db))
            w.close()
            self.assertFalse(w.isVisible())
            self.assertTrue(tray.showMessage.called)
            w.show_from_tray()
            self.assertTrue(w.isVisible())


if __name__ == "__main__":
    unittest.main()
