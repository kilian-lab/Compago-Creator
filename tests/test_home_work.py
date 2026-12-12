"""Phase 34: Home with real work functions – workspaces as work modes and the new widgets."""

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer                                   # noqa: E402

from compago.core import app_finder, dates, next_up                              # noqa: E402
from compago.core import dashboard as rules                                       # noqa: E402
from compago.storage import (content_store, profile_store, project_store,  # noqa: E402
                             settings_store, task_store, time_store, workspace_store)
from compago.ui.home import work_cards                                            # noqa: E402
from compago.ui.home.workspace_card import clock_text, duration_text, link_text   # noqa: E402
from compago.ui.main_window import MainWindow                                     # noqa: E402
from compago.ui.qt import application                                             # noqa: E402

app = application()


def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def task(i, **kw):
    t = {"id": i, "text": f"T{i}", "done": 0, "archived": 0, "due_date": None, "start_date": None,
         "priority": 0, "stage": "offen", "waiting_for": None}
    t.update(kw)
    return t


class LogicTest(unittest.TestCase):
    TODAY = "2026-12-03"

    def test_next_task_order(self):
        tasks = [task(1), task(2, due_date="2026-12-10"), task(3, priority=3), task(4, stage="arbeit"),
                 task(5, due_date=self.TODAY), task(6, due_date="2026-12-01"), task(7, due_date="2026-11-30")]
        order = []
        while True:
            t = next_up.next_task(tasks, self.TODAY, skipped=order)
            if t is None:
                break
            order.append(t["id"])
        self.assertEqual(order, [7, 6, 5, 4, 3, 2, 1])

    def test_next_task_skips_done_waiting_and_skipped(self):
        tasks = [task(1, done=1), task(2, waiting_for="X"), task(3, archived=1), task(4)]
        self.assertEqual(next_up.next_task(tasks, self.TODAY)["id"], 4)
        self.assertIsNone(next_up.next_task(tasks, self.TODAY, skipped={4}))

    def test_week_summary(self):
        since = datetime(2026, 11, 30)
        entries = [{"project_name": "A", "seconds": 3600}, {"project_name": None, "seconds": 600},
                   {"project_name": "A", "seconds": 1200, "focus": True}]
        tasks = [task(1, done=1, completed_at="2026-12-01T10:00:00+00:00"),
                 task(2, done=1, completed_at="2026-11-20T10:00:00+00:00"), task(3)]
        out = next_up.week_summary(entries, tasks, since)
        self.assertEqual(out["projects"], [("A", 4800), ("Ohne Projekt", 600)])
        self.assertEqual((out["total"], out["focus"], out["done"]), (5400, 1200, 1))

    def test_continue_items_once_and_without_deleted(self):
        rows = [{"item_type": "note", "item_id": 1, "action": "updated", "title": "N", "at": "x"},
                {"item_type": "task", "item_id": 2, "action": "deleted", "title": "T", "at": "x"},
                {"item_type": "note", "item_id": 1, "action": "created", "title": "N", "at": "x"},
                {"item_type": "task", "item_id": 2, "action": "created", "title": "T", "at": "x"},
                {"item_type": "focus", "item_id": 3, "action": "focus_started", "title": "F", "at": "x"}]
        self.assertEqual(next_up.continue_items(rows, {"note", "task"}), [("note", 1, "N", "x")])

    def test_ago(self):
        now = datetime(2026, 12, 3, 14, 0, tzinfo=timezone.utc)
        self.assertEqual(next_up.ago((now - timedelta(seconds=20)).isoformat(), now), "gerade eben")
        self.assertEqual(next_up.ago((now - timedelta(minutes=5)).isoformat(), now), "vor 5 min")

    def test_texts(self):
        self.assertEqual(duration_text(3725), "1 h 2 min")
        self.assertEqual(duration_text(20), "< 1 min")
        self.assertEqual(clock_text(3725), "1:02:05")
        self.assertEqual(link_text({"project_name": None}), "")
        self.assertIn("3 offen", link_text({"project_name": "P", "open_tasks": 3, "next_due": None}))

    @unittest.skipUnless(os.name == "nt", "Windows install folders")
    def test_app_finder_only_suggests_installed_programs(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(app_finder.suggestions("Aufnahme", roots=[root]), [])
            exe = Path(root) / "obs-studio" / "bin" / "64bit" / "obs64.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"")
            self.assertEqual(app_finder.suggestions("Aufnahme", roots=[root]),
                             [("app", "OBS Studio", os.path.normpath(str(exe)))])
        self.assertEqual(app_finder.suggestions("Upload", roots=[])[0][0], "url")
        self.assertEqual(app_finder.suggestions("Fokus", roots=[]), [("focus", "Fokus-Session 25 min", 25)])

    @unittest.skipIf(os.name == "nt", "Linux/macOS: programs by command name")
    def test_app_finder_on_linux_finds_commands_and_flatpaks(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(app_finder.suggestions("Aufnahme", roots=[root]), [])
            obs = Path(root) / "com.obsproject.Studio"          # how Flatpak exports OBS
            obs.write_text("#!/bin/sh\n")
            obs.chmod(0o755)
            self.assertEqual(app_finder.suggestions("Aufnahme", roots=[root]), [("app", "OBS Studio", str(obs))])
            (Path(root) / "audacity").write_text("not a program")       # not executable: ignored
            self.assertEqual(len(app_finder.suggestions("Aufnahme", roots=[root])), 1)

    def test_untouched_old_standard_is_upgraded_changed_one_not(self):
        old = {"active": 0, "boards": [{"name": "Standard",
                                        "widgets": [rules.widget(k, w, i + 1) for i, (k, w) in
                                                    enumerate(rules.OLD_STANDARD)]}]}
        state = rules.clean(old)
        self.assertTrue(rules.upgrade(state))
        self.assertEqual([w["type"] for w in state["boards"][0]["widgets"]],
                         [k for k, _ in rules.PRESETS["Standard"]])
        self.assertEqual(state["boards"][1]["name"], "System")
        changed = rules.clean(old)
        changed["boards"][0]["widgets"][0]["w"] = 6                # moved by hand: stays
        self.assertFalse(rules.upgrade(changed))
        self.assertEqual(len(changed["boards"]), 1)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "w.db"
        workspace_store.ensure_defaults(self.db)
        self.ws = workspace_store.list_workspaces(self.db)[0]

    def tearDown(self):
        self._tmp.cleanup()

    def test_link_and_stats(self):
        self.assertFalse(workspace_store.can_start(self.ws))
        pid = project_store.add_project("P", self.db)
        task_store.add_task("a", self.db, project_id=pid, due_date="2026-12-24")
        task_store.add_task("b", self.db, project_id=pid)
        workspace_store.set_link(self.ws["id"], pid, True, 30, self.db)
        ws = workspace_store.get_workspace(self.ws["id"], self.db)
        self.assertTrue(workspace_store.can_start(ws))
        self.assertEqual((ws["project_id"], ws["track_time"], ws["focus_minutes"]), (pid, 1, 30))
        time_store.start(pid, db_path=self.db, workspace_id=ws["id"])
        self.assertEqual(time_store.running(self.db)["workspace_id"], ws["id"])
        stats = workspace_store.stats(ws, self.db)
        self.assertEqual((stats["project_name"], stats["open_tasks"], stats["next_due"]), ("P", 2, "2026-12-24"))
        self.assertGreaterEqual(stats["seconds_today"], 0)


class HomeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "home.db"
        profile_store.save_profile("Test", "Schule", "Lernen", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window._greeting_handled = True
        self.window.resize(1300, 900)
        self.window.show()
        spin(50)
        self.home = self.window.shell.home
        self.home.dismiss_greeting()
        names = [b["name"] for b in self.home.dashboard.state["boards"]]
        self.home.dashboard.switch(names.index("Standard"))   # Phase 55: "Creator" comes first; these test work widgets
        self.pid = project_store.add_project("Video", self.db)
        self.ws = workspace_store.list_workspaces(self.db)[1]

    def tearDown(self):
        time_store.stop(self.db)
        self.window.close()
        spin(50)
        self._tmp.cleanup()

    def card(self):
        return self.home.cards[self.ws["id"]]

    def test_new_users_get_the_work_widgets(self):
        boards = self.home.dashboard.state["boards"]
        self.assertEqual([b["name"] for b in boards], ["Creator", "Standard", "System"])   # Phase 55
        self.assertEqual([w["type"] for w in boards[0]["widgets"]][:2], ["start", "hero"])  # Erste Schritte on top (Phase 58: studio view)
        types = [t.widget["type"] for t in self.home.dashboard.tiles]
        self.assertEqual(types[:2], ["next_up", "blitz"])

    def test_start_tracks_time_on_the_project_and_beenden_stops_it(self):
        workspace_store.set_link(self.ws["id"], self.pid, True, None, self.db)
        self.home.refresh()
        self.home.start_workspace(self.ws["id"])
        run = time_store.running(self.db)
        self.assertEqual((run["workspace_id"], run["project_id"]), (self.ws["id"], self.pid))
        self.assertTrue(self.card().is_active())
        self.assertEqual(self.card().start_button.text(), "Beenden")
        self.assertIn("Video", self.card().link_label.full_text())
        self.card().start_button.click()                     # Beenden
        self.assertIsNone(time_store.running(self.db))
        self.assertFalse(self.card().is_active())
        self.assertEqual(self.card().start_button.text(), "Starten")

    def test_focus_minutes_start_a_focus_session(self):
        workspace_store.set_link(self.ws["id"], self.pid, False, 25, self.db)
        self.home.refresh()
        self.home.start_workspace(self.ws["id"])
        focus = self.window.shell.pages["focus"]
        self.assertTrue(focus.is_running())
        self.home.stop_workspace(self.ws["id"])
        self.assertFalse(focus.is_running())

    def test_another_workspace_takes_over_the_clock(self):
        other = workspace_store.list_workspaces(self.db)[2]
        for ws in (self.ws, other):
            workspace_store.set_link(ws["id"], self.pid, True, None, self.db)
        self.home.refresh()
        self.home.start_workspace(self.ws["id"])
        self.home.start_workspace(other["id"])
        self.assertFalse(self.card().is_active())
        self.assertTrue(self.home.cards[other["id"]].is_active())

    def test_adopt_suggestions(self):
        self.home._suggested[self.ws["name"]] = [("url", "Seite", "https://example.org"), ("focus", "Fokus", 20)]
        self.home.refresh()
        self.assertIn("übernehmen", self.card().start_button.text())
        self.card().start_button.click()
        ws = workspace_store.get_workspace(self.ws["id"], self.db)
        self.assertEqual([i["path"] for i in ws["items"]], ["https://example.org"])
        self.assertEqual(ws["focus_minutes"], 20)

    def _widget(self, cls):
        return next(t.card for t in self.home.dashboard.tiles if isinstance(t.card, cls))

    def test_next_up_done_and_later(self):
        first = task_store.add_task("Zuerst", self.db, due_date=dates.today(), priority=3)
        second = task_store.add_task("Danach", self.db)
        self.home.refresh_overview()
        card = self._widget(work_cards.NextUpCard)
        self.assertEqual(card.task["id"], first)
        card.later()
        self.assertEqual(card.task["id"], second)
        card.finish()
        self.assertTrue(task_store.get_task(second, self.db)["done"])
        self.assertIsNone(card.task)                          # "Zuerst" is skipped for today
        settings_store.set(work_cards.SKIP_KEY, {}, self.db)
        card.load(self.db)
        self.assertEqual(card.task["id"], first)

    def test_kurz_notiert_saves_and_stays_on_home(self):
        card = self._widget(work_cards.BlitzCard)
        self.assertEqual(card.kind(), "idea")
        card.field.setText("Thumbnail mit rotem Pfeil")
        kind, idea_id = card.save()
        self.assertEqual(content_store.get_item(idea_id, self.db)["title"], "Thumbnail mit rotem Pfeil")
        self.assertEqual(self.window.shell.current_key(), "home")
        card.kind_buttons["task"].click()
        _, task_id = card.save("Musik kaufen")
        self.assertEqual(task_store.get_task(task_id, self.db)["due_date"], dates.today())
        self.assertEqual(card._recent_rows.count(), 2)
        self.assertEqual(settings_store.get(work_cards.BLITZ_KIND_KEY, None, self.db), "task")
        self.assertIsNone(card.save("   "))

    def test_day_plan_and_week_show_tracked_time(self):
        now = datetime.now()
        start = now - timedelta(hours=2) if now.hour >= 2 else now.replace(minute=0, second=0)
        time_store.add_manual(start, start + timedelta(minutes=50), self.db, project_id=self.pid)
        self.home.refresh_overview()
        plan = self._widget(work_cards.DayPlanCard)
        self.assertEqual(len(plan.timeline.work), 1)
        self.assertIn("50 min", plan.count_label.text())
        week = self._widget(work_cards.WeekCard)
        self.assertEqual(week.summary["projects"][0][0], "Video")

    def test_continue_lists_recent_items(self):
        project_store.add_project("Skript", self.db)
        self.home.refresh_overview()
        card = self._widget(work_cards.ContinueCard)
        self.assertTrue(any(r[0].endswith("Skript") for r in card.rows))


if __name__ == "__main__":
    unittest.main()
