"""Phase 4: global search in the command bar and the Heute/Projekte cards on Home."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                    # noqa: E402

from compago.core.commands import (category, create_commands, item_commands,  # noqa: E402
                                   search_commands)
from compago.storage import (content_store, profile_store, project_store,  # noqa: E402
                             task_store)
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


def classic_home(db):
    """Home with the Heute and Projekte cards (the classic view minus the removed areas)."""
    from compago.core import dashboard
    from compago.storage import settings_store
    board = {"name": "Standard", "widgets": [dashboard.widget("tasks", 6, 1), dashboard.widget("projects", 6, 2)]}
    settings_store.set("dashboards", {"active": 0, "boards": [board]}, db)
    settings_store.set("dashboards_phase55", True, db)   # Phase 55: no Creator view here
    settings_store.set("dashboards_phase34", True, db)
TODAY = date.today().isoformat()


class PureSearchTest(unittest.TestCase):
    def test_items_grouped_and_body_search(self):
        cmds = item_commands(projects=[{"id": 1, "name": "Solar Motor", "description": ""}],
                             tasks=[{"id": 2, "text": "Solarzelle bestellen", "done": False}],
                             others=[("idea", "Idee", "Physik", 3, "Die Solarzelle wandelt Licht")])
        found = search_commands("solar", cmds)
        self.assertEqual([c.kind for c in found[:3]], ["project", "task", "idea"])
        self.assertEqual(category(found[0]), "Projekte")
        self.assertEqual(found[2].label, "Idee: Physik")                 # found in the body
        self.assertEqual([c.kind for c in found[3:]], ["create_task", "create_idea", "create_project"])

    def test_exact_match_hides_create_entries(self):
        cmds = item_commands(projects=[{"id": 1, "name": "Solar", "description": ""}])
        self.assertEqual([c.kind for c in search_commands("Solar", cmds)], ["project"])
        self.assertEqual(create_commands("neue Idee")[0].target, "Idee")

    def test_short_queries_do_not_search_bodies(self):
        cmds = item_commands(others=[("idea", "Idee", "X", 3, "ab")])
        self.assertEqual([c.kind for c in search_commands("ab", cmds) if c.kind == "idea"], [])


class HomeSearchTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "home4.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        classic_home(self.db)                     # the Inbox/Projekte cards of the classic view
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell, self.home = self.window.shell, self.window.home

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def _search(self, text):
        bar = self.home.command_bar
        bar.edit.setFocus()
        QTest.keyClicks(bar.edit, text)
        return bar.matches()

    def test_command_bar_opens_items(self):
        pid = project_store.add_project("Solar Motor", self.db)
        nid = content_store.add_idea(self.db, title="Physik Grundlagen")
        matches = self._search("Solar")
        self.assertEqual(matches[0].kind, "project")
        QTest.keyClick(self.home.command_bar.edit, "\r")
        self.assertEqual(self.shell.current_key(), "projects")
        self.assertEqual(self.window.pages["projects"].workspace.project_id, pid)

        self.shell.show_view("home")
        self._search("Physik")
        QTest.keyClick(self.home.command_bar.edit, "\r")
        self.assertEqual(self.shell.current_key(), "ideas")

        # both runs are remembered and shown when the bar is empty
        self.shell.show_view("home")
        self.home.command_bar.edit.clear()
        recent = self.home._recent_commands()
        self.assertEqual([(c.kind, c.target) for c in recent], [("idea", nid), ("project", pid)])
        content_store.delete_item(nid, self.db)                     # deleted items drop out
        self.assertEqual([c.kind for c in self.home._recent_commands()], ["project"])

    def test_quick_create_from_search(self):
        self._search("Musik aussuchen")
        create = [c for c in self.home.command_bar.matches() if c.kind == "create_task"][0]
        self.home.run_command(create)
        task = task_store.list_tasks(self.db)[0]
        self.assertEqual((task["text"], task["due_date"]), ("Musik aussuchen", TODAY))
        self.assertEqual(self.shell.current_key(), "tasks")

    def test_home_cards_show_real_data_and_open_items(self):
        y = (date.today() - timedelta(days=1)).isoformat()
        late = task_store.add_task("Rechnung", self.db, due_date=y)
        now = task_store.add_task("Schneiden", self.db, due_date=TODAY, priority=2)
        task_store.add_task("Irgendwann", self.db)
        pid = project_store.add_project("Kanal", self.db, deadline=TODAY)
        project_store.add_project("Alt", self.db, status="fertig")
        self.shell.show_view("tasks")
        self.shell.show_view("home")                                 # Home reloads its cards

        today = self.home.today_card
        self.assertEqual([r[3] for r in today.rows], [late, now])    # overdue first
        self.assertTrue(today.rows[0][4])                            # marked as warning
        self.assertEqual(today.count_label.text(), "1 heute · 1 überfällig")
        self.assertEqual([r[3] for r in self.home.projects_card.rows], [pid])   # "fertig" hidden

        today.open_requested.emit("task", now)
        self.assertEqual(self.shell.current_key(), "tasks")
        self.assertTrue(self.window.pages["tasks"].card.rows[now].property("selected"))

    def test_quick_create_buttons(self):
        result = self.home.quick_create("idea", "Neue Idee")
        self.assertEqual(result[0], "idea")
        self.assertEqual(self.shell.current_key(), "ideas")
        self.assertEqual(content_store.get_item(result[1], self.db)["title"], "Neue Idee")
        self.home.quick_create("project", "Projekt X")
        self.assertEqual(self.window.pages["projects"].workspace.name.text(), "Projekt X")


if __name__ == "__main__":
    unittest.main()
