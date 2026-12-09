"""Phase 30: templates, undo, shortcuts, alerts, GPU values, error handling."""

import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QTextBrowser                          # noqa: E402

from compago.core.commands import match_commands, search_commands, split_filter   # noqa: E402
from compago.core import reminders                                   # noqa: E402
from compago.features.projects.templates import TemplatesDialog      # noqa: E402
from compago.storage import (backup, content_store, dependency_store, link_store, list_store, milestone_store,  # noqa: E402
                             note_store as ns, profile_store, project_store as ps, tag_store,
                             task_store as ts, template_store as tpl, undo)
from compago.system import gpu                                       # noqa: E402
from compago.ui import errors                                        # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.notifier import Notifier                             # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from compago.ui.shortcuts import ShortcutsDialog                     # noqa: E402
from tools.load_data import fill                                     # noqa: E402

app = application()


class _Db(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "f.db"
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)

    def tearDown(self):
        undo.clear(self.db)
        self._tmp.cleanup()


class TemplateTest(_Db):
    def test_every_built_in_can_be_applied(self):
        for name, t in tpl.all_templates(self.db).items():
            made = tpl.apply(t, self.db)
            self.assertTrue(made["projects"], name)
        self.assertGreater(len(ts.list_tasks(self.db)), 20)
        self.assertGreater(len(list_store.list_lists(self.db)), 4)

    def test_project_to_template_and_back_through_a_file(self):
        p = ps.add_project("Original", self.db, description="D")
        t = ts.add_task("Schritt", self.db, project_id=p, due_date="2027-01-01")
        ts.set_done(t, True, self.db)
        milestone_store.add(p, "Ziel", self.db, "2027-02-01")
        ns.add_note("Notiz", "Text", self.db, project_id=p)
        dialog = TemplatesDialog(self.db)
        self.assertEqual(dialog.save_project(p, "Meine"), "Meine")
        path = str(self.dir / "t.json")
        dialog.export_file(path)
        self.assertEqual(dialog.import_file(path), "Meine 2")
        made = tpl.apply(tpl.all_templates(self.db)["Meine 2"], self.db)
        new = made["projects"][0]
        copy = ts.list_tasks(self.db, project_id=new)[0]
        self.assertEqual((copy["text"], copy["done"], copy["due_date"]), ("Schritt", False, None))
        self.assertEqual(milestone_store.list_for(new, self.db)[0]["title"], "Ziel")
        self.assertEqual(ns.get_note(ns.list_notes(self.db, project_id=new)[0]["id"], self.db)["title"], "Notiz 2")
        dialog.refresh("Meine")
        dialog.delete()
        self.assertNotIn("Meine", tpl.all_templates(self.db))
        dialog.list.setCurrentRow(0)
        self.assertFalse(dialog.buttons_["delete"].isEnabled())       # built-in ones stay

    def test_broken_files_are_refused_or_cleaned(self):
        for bad in ("[]", "{}", '{"x": 1}'):
            with self.assertRaises(ValueError):
                tpl.import_json(bad, self.db)
        name = tpl.import_json('{"compago_template": 1, "name": "X", "projects": [5, {"name": 3}, '
                               '{"name": "P", "tasks": ["a", 7, " "], "milestones": "nein"}], "lists": "x"}', self.db)
        t = tpl.all_templates(self.db)[name]
        self.assertEqual(t["projects"], [{"name": "P", "description": "", "tasks": ["a"], "milestones": []}])
        for bad in ("", "Creator"):
            with self.assertRaises(ValueError):
                tpl.save(bad, {}, self.db)


class UndoTest(_Db):
    def test_task_with_everything_comes_back(self):
        p = ps.add_project("P", self.db)
        t = ts.add_task("Haupt", self.db, project_id=p, priority=2)
        s = ts.add_task("Teil", self.db, parent_id=t)
        other = ts.add_task("Andere", self.db)
        dependency_store.add("task", other, t, self.db)
        n = ns.add_note("N", "", self.db)
        link_store.add_link("task", t, "note", n, db_path=self.db)
        tag_store.set_tags("task", t, "selten", self.db)
        before = ts.get_task(t, self.db)
        ts.delete_task(t, self.db)
        self.assertIsNone(ts.get_task(s, self.db))
        self.assertEqual(undo.restore_last(self.db), ("Haupt", "task", t))
        self.assertEqual(ts.get_task(t, self.db), before)
        self.assertEqual(ts.get_task(s, self.db)["parent_id"], t)
        self.assertEqual(tag_store.tags_for("task", t, self.db), ["selten"])
        self.assertEqual(dependency_store.edges("task", self.db), [(other, t)])
        self.assertEqual(link_store.connected("task", t, self.db)[0]["title"], "N")
        self.assertIsNone(undo.restore_last(self.db))

    def test_note_order_and_missing_project(self):
        p = ps.add_project("P", self.db)
        n = ns.add_note("N", "eins", self.db, project_id=p)
        ns.update_note(n, self.db, body="zwei")
        t = ts.add_task("T", self.db)
        ns.delete_note(n, self.db)
        ts.delete_task(t, self.db)
        ps.delete_project(p, self.db)
        ns.add_note("N", "neu", self.db)                              # the title is taken meanwhile
        self.assertEqual(undo.restore_last(self.db)[0], "T")          # the last one first
        undo.restore_last(self.db)
        note = ns.get_note(n, self.db)
        self.assertEqual((note["title"], note["body"], note["project_id"]), ("N 2", "zwei", None))
        self.assertEqual(ns.versions(n, self.db)[0]["body"], "eins")

    def test_never_into_a_restored_database(self):
        t = ts.add_task("T", self.db)
        copy = backup.create(self.db)
        ts.delete_task(t, self.db)
        backup.restore(copy, self.db)
        self.assertFalse(undo.can_undo(self.db))
        self.assertEqual(len(ts.list_tasks(self.db)), 1)

    def test_other_databases_are_separate(self):
        t = ts.add_task("T", self.db)
        ts.delete_task(t, self.db)
        self.assertIsNone(undo.restore_last(self.dir / "anders.db"))


class ShellTest(_Db):
    def setUp(self):
        super().setUp()
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell = self.window.shell

    def tearDown(self):
        self.window.close()
        app.processEvents()
        super().tearDown()

    def test_back_forward_and_numbers(self):
        for key in ("ideas", "tasks", "projects"):
            self.shell.show_view(key)
        self.shell.go(-1)
        self.assertEqual(self.shell.current_key(), "tasks")
        self.shell.go(-1)
        self.shell.go(1)
        self.assertEqual(self.shell.current_key(), "tasks")
        self.shell.show_view("planner")                               # a new way: forward is gone
        self.shell.go(1)
        self.assertEqual(self.shell.current_key(), "planner")
        for _ in range(10):
            self.shell.go(-1)
        self.assertEqual(self.shell.current_key(), "home")
        app.processEvents()
        keys = self.shell.rail.visible_keys()
        self.assertEqual(keys[0], "home")
        self.shell._nth_page(3)
        self.assertEqual(self.shell.current_key(), keys[2])

    def test_undo_shows_the_item_again(self):
        t = ts.add_task("Weg", self.db)
        self.shell.show_view("tasks")
        card = self.window.pages["tasks"].card
        card.delete(t)
        self.assertEqual(card.visible_ids(), [])
        self.shell.undo()
        self.assertEqual(card.visible_ids(), [t])
        self.assertEqual(self.shell.toast.row["item_id"], t)
        self.assertIsNone(self.shell.undo())

    def test_search_finds_every_module_and_filters(self):
        fill(self.db, "small", file_dir=self.dir / "files")
        content_store.add_idea(self.db, title="Last-Test Einfall")
        commands = self.window.home._commands()
        for kind, query in (("file", "last_test_0"), ("idea", "Last-Test Einfall")):
            self.assertEqual(match_commands(query, commands)[0].kind, kind, query)
        self.assertEqual({c.kind for c in match_commands("idee: Last-Test", commands, 20)}, {"idea"})
        self.assertEqual(match_commands("Last-Test Ziel 3", commands), [])      # Phase 55: Ziele are gone
        self.assertEqual({c.kind for c in search_commands("Datei: last", commands)}, {"file"})      # no "new …" rows
        self.assertEqual(split_filter("Idee: Solar"), ("idea", "Solar"))
        self.assertEqual(split_filter("https://x.de"), (None, "https://x.de"))
        hit = match_commands("datei: last_test_0", commands)[0]
        self.window.home.run_command(hit)
        self.assertEqual(self.shell.current_key(), "files")

    def test_help_lists_shortcuts(self):
        dialog = ShortcutsDialog(self.window)
        text = dialog.findChild(QTextBrowser).toPlainText()
        for keys in ("Strg+K", "Alt+", "Strg+Z", "F1"):
            self.assertIn(keys, text)


class AlertsTest(_Db):
    NOW = datetime(2026, 11, 30, 12, 0)

    def test_ram_and_cpu(self):
        self.assertEqual(reminders.due(self.NOW, ram=80, cpu_minutes=4), [])
        keys = [c["key"] for c in reminders.due(self.NOW, ram=96, cpu_minutes=5)]
        self.assertEqual(keys, ["ram:2026-11-30", "cpu:2026-11-30"])

    def test_notifier_needs_several_busy_checks(self):
        notifier = Notifier(self.db)
        with mock.patch("compago.ui.notifier.psutil.cpu_percent", return_value=99.0), \
                mock.patch("compago.ui.notifier.psutil.virtual_memory", return_value=mock.Mock(percent=50.0)), \
                mock.patch("compago.ui.notifier.free_gb", return_value=100.0):
            results = [notifier.check() for _ in range(6)]
        self.assertEqual([len(r) for r in results], [0, 0, 0, 0, 1, 0])
        with mock.patch("compago.ui.notifier.psutil.cpu_percent", return_value=5.0):
            notifier.check()
        self.assertEqual(notifier._busy, 0)


class GpuTest(unittest.TestCase):
    def test_clock_and_power(self):
        s = gpu.parse_nvidia_smi("11, 1234, 8192, 54, NVIDIA GeForce RTX 3060 Ti, 1665, 78.50")
        self.assertEqual((s["name"], s["clock_mhz"], s["power_w"]), ("NVIDIA GeForce RTX 3060 Ti", 1665.0, 78.5))
        s = gpu.parse_nvidia_smi("11, 1234, 8192, 54, Karte, [N/A], [N/A]")
        self.assertEqual((s["name"], s["clock_mhz"], s["power_w"]), ("Karte", None, None))
        s = gpu.parse_nvidia_smi("11, 1234, 8192, 54, Karte")
        self.assertIsNone(s["power_w"])


class ErrorTest(_Db):
    def test_log_is_written_once_shown_and_limited(self):
        log = self.dir / "fehler.log"

        def fail():
            try:
                raise RuntimeError("kaputt")
            except RuntimeError:
                return sys.exc_info()
        with mock.patch.object(errors, "log_path", lambda *a: log), \
                mock.patch.object(errors, "_tell", return_value="box") as tell, \
                mock.patch.object(sys, "__excepthook__"):
            errors._seen.clear()
            info = fail()
            self.assertEqual(errors.handle(*info), "box")
            self.assertIsNone(errors.handle(*info))                   # the same error: logged, not shown again
            self.assertEqual(tell.call_count, 1)
        text = log.read_text(encoding="utf-8")
        self.assertEqual(text.count("RuntimeError: kaputt"), 2)
        log.write_text("x" * (errors.MAX_BYTES + 5000), encoding="utf-8")
        errors.write(*info, path=log)
        self.assertLessEqual(len(log.read_text(encoding="utf-8")), errors.MAX_BYTES)

    def test_message_is_plain_and_does_not_block(self):
        box = errors._tell(self.dir / "fehler.log")
        self.assertFalse(box.isModal())
        self.assertIn("läuft weiter", box.text())
        box.close()


if __name__ == "__main__":
    unittest.main()
