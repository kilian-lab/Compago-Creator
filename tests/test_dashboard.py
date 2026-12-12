"""Phase 25: Home as a customizable dashboard (checklist part 1)."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QPointF, Qt                    # noqa: E402
from PySide6.QtGui import QDropEvent                                 # noqa: E402

from compago.core import dashboard as rules                          # noqa: E402
from compago.storage import (event_store, launcher_store, milestone_store,  # noqa: E402
                             profile_store, project_store, settings_store, task_store)
from compago.ui.home.dashboard_board import KEY, MIME, UPGRADED_KEY, ConfigDialog  # noqa: E402
from compago.ui.home.overview_cards import RowButton                # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from tools.load_data import fill                                     # noqa: E402

app = application()


class RulesTest(unittest.TestCase):
    def test_damaged_settings_never_break_home(self):
        for bad in (None, 5, {}, {"boards": []}, {"boards": "x"}, {"boards": [3]}, {"active": 9, "boards": [{}]}):
            state = rules.clean(bad)
            self.assertTrue(state["boards"])
            rules.board(state)
        state = rules.clean({"active": 0, "boards": [{"name": " ", "widgets": [
            {"type": "tasks", "w": 99, "config": 4}, {"type": "tasks"}, {"type": "nope"}, 7,
            {"type": "text", "config": {"text": "a"}}, {"type": "text", "config": {"rows": 999}}]}]})
        b = rules.board(state)
        self.assertEqual([w["type"] for w in b["widgets"]], ["tasks", "text", "text"])
        self.assertEqual(b["widgets"][0]["w"], 4)
        self.assertEqual(b["name"], "Ansicht")
        self.assertEqual(len({w["id"] for w in b["widgets"]}), 3)

    def test_place_fills_rows_and_narrow_windows(self):
        b = rules.new_board("x", "Klassisch")
        for pixels in (1400, 800):
            rows = {}
            for w, r, c, span in rules.place(b["widgets"], pixels):
                self.assertLessEqual(c + span, 12)
                rows[r] = rows.get(r, 0) + span
            self.assertTrue(all(v == 12 for v in rows.values()))
        self.assertEqual(len({r for _, r, _, _ in rules.place(b["widgets"], 1400)}), 2)
        self.assertEqual(len({r for _, r, _, _ in rules.place(b["widgets"], 800)}), 4)

    def test_presets_are_valid(self):
        for name in rules.PRESETS:
            state = {"active": 0, "boards": [rules.new_board(name, name)]}
            self.assertEqual(rules.clean(state)["boards"][0]["widgets"], state["boards"][0]["widgets"])


class BoardTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "d.db"
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)
        # the board mechanics are tested on the classic view (Home before Phase 34)
        settings_store.set(KEY, {"active": 0, "boards": [rules.new_board("Standard", "Klassisch")]}, self.db)
        settings_store.set("dashboards_phase55", True, self.db)   # Phase 55: no Creator view here
        settings_store.set(UPGRADED_KEY, True, self.db)
        self.open()

    def open(self):
        self.window = MainWindow(db_path=self.db)
        self.window.resize(1440, 900)
        self.window.show()
        app.processEvents()
        self.home = self.window.home
        self.board = self.home.dashboard

    def tearDown(self):
        self.window.close()
        app.processEvents()
        self._tmp.cleanup()

    def types(self):
        return [w["type"] for w in self.board.board["widgets"]]

    def card(self, kind):
        return next(t.card for t in self.board.tiles if t.widget["type"] == kind)

    def test_default_looks_like_before_and_clock_has_the_date(self):
        self.assertEqual(self.types(), ["tasks", "projects", "ideas", "files", "system", "processes", "channel"])
        self.assertTrue(all(c.isVisible() for c in (self.home.today_card, self.home.system, self.home.channel)))
        self.assertIn(f"{date.today():%d.%m.}", self.home.clock.text())
        self.assertFalse(self.board.tools.isVisible())

    def test_edit_move_resize_remove_add_persist(self):
        self.board.edit_button.click()
        self.assertTrue(self.board.tiles[0].bar.isVisible())
        tile = lambda i: self.board.tiles[i]                          # noqa: E731
        tile(0).buttons["right"].click()
        self.assertEqual(self.types()[:2], ["projects", "tasks"])
        tile(0).buttons["width"].click()
        tile(0).buttons["tall"].click()
        self.assertEqual((self.board.board["widgets"][0]["w"], self.board.board["widgets"][0]["tall"]), (4, True))
        next(t for t in self.board.tiles if t.widget["type"] == "system").buttons["remove"].click()
        app.processEvents()
        self.assertFalse(self.home.system.isVisible())                # hidden, but alive
        self.home.system.title_label.text()
        self.board.add_widget("calendar")
        self.board.add_widget("calendar")                             # only once
        expected = ["projects", "tasks", "ideas", "files", "processes", "channel", "calendar"]
        self.assertEqual(self.types(), expected)
        self.board.add_widget("system")
        app.processEvents()
        self.assertTrue(self.home.system.isVisible())
        self.window.close()
        app.processEvents()
        self.open()
        self.assertEqual(self.types(), expected + ["system"])
        self.assertTrue(self.board.board["widgets"][0]["tall"])
        self.board.reset_board()
        self.assertEqual(self.types()[0], "next_up")       # the new standard (Phase 34)

    def test_drop_event_reorders(self):
        ids = [w["id"] for w in self.board.board["widgets"]]
        self.board.set_editing(True)
        mime = QMimeData()
        mime.setData(MIME, str(ids[0]).encode())
        event = QDropEvent(QPointF(5, 5), Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
        self.board.tiles[2].dropEvent(event)
        self.assertEqual(self.types()[:3], ["projects", "ideas", "tasks"])
        self.board.drop(self.board.board["widgets"][2]["id"], self.board.board["widgets"][0]["id"])
        self.assertEqual(self.types()[:3], ["tasks", "projects", "ideas"])

    def test_views_presets_rename_delete(self):
        self.assertTrue(self.board.add_board("Fokus", "Fokus"))
        self.assertEqual([c.text() for c in self.board.chips], ["Standard", "Fokus"])
        self.assertIn("focus", self.types())
        self.board.rename_board("Lernen")
        self.board.switch(0)
        self.assertEqual(self.types()[0], "tasks")
        self.board.switch(1)
        self.board.remove_board()
        self.assertEqual(len(self.board.state["boards"]), 1)
        self.board.remove_board()                                     # the last one stays
        self.assertEqual(len(self.board.state["boards"]), 1)

    def test_every_widget_with_and_without_data(self):
        self.board.add_board("Alle", "Leer")
        for kind in rules.WIDGETS:
            self.board.add_widget(kind)
        app.processEvents()
        self.assertEqual(len(self.board.tiles), len(rules.WIDGETS))
        fill(self.db, "small", file_dir=self.dir / "files")
        launcher_store.add_launcher("Editor", "C:/nix.exe", self.db)
        self.home.refresh_overview()
        app.processEvents()
        self.window.grab()
        for kind in ("calendar", "deadlines", "recent_projects", "activity", "files", "links"):
            self.assertTrue(self.card(kind).rows, kind)
        self.assertGreater(sum(v for _, v in self.card("activity_graph").series), 0)

    def test_widgets_show_the_right_things(self):
        day = lambda n: (date.today() + timedelta(days=n)).isoformat()   # noqa: E731
        self.board.add_board("X", "Leer")
        p = project_store.add_project("Solar", self.db, deadline=day(3))
        milestone_store.add(p, "Prototyp", self.db, day(2))
        task_store.add_task("Spaet", self.db, due_date=day(-1))
        task_store.add_task("Fern", self.db, due_date=day(40))
        event_store.add_event("Dreh", day(1), self.db, start_time="10:00")
        for kind in ("deadlines", "calendar", "recent_projects"):
            self.board.add_widget(kind)
        self.assertEqual([r[0] for r in self.card("deadlines").rows], ["Spaet", "◆ Prototyp", "Projekt: Solar"])
        self.assertTrue(self.card("deadlines").rows[0][4])
        self.assertEqual(self.card("calendar").rows[0][0], "Dreh")
        self.assertEqual(self.card("recent_projects").rows[0][0], "Solar")
        opened = []
        self.home.open_item_requested.connect(lambda t, i: opened.append((t, i)))
        self.card("deadlines").open_row("project", p)
        self.assertEqual(opened, [("project", p)])
        self.assertEqual(self.window.shell.current_key(), "projects")

    def test_long_titles_are_shortened_but_the_date_stays(self):
        day = (date.today() + timedelta(days=9)).isoformat()
        p = project_store.add_project("Kurz", self.db, deadline=day)
        self.home.refresh_overview()
        app.processEvents()
        before = [t.width() for t in self.board.tiles]
        project_store.rename_project(p, "Ein sehr langer Projektname " * 6, self.db)
        self.home.refresh_overview()
        app.processEvents()
        button = self.home.projects_card._row_box.itemAt(0).widget()
        self.assertIn("\u2026", button.text())
        self.assertTrue(button.text().endswith(button.meta))
        # the offscreen platform's font is ~3x wider than Windows': measure with a small one
        row = RowButton("Ein sehr langer Projektname " * 6, "bis Mi 09.12.")
        row.resize(268, 30)
        row.show()
        font = row.font()
        font.setPixelSize(4)
        row.setFont(font)                                             # a new text size fits again, too
        self.assertIn("…", row.text())
        self.assertTrue(row.text().endswith(row.meta))
        self.assertLessEqual(row.fontMetrics().horizontalAdvance(row.text()), row.width())
        row.close()
        self.assertEqual([t.width() for t in self.board.tiles], before)   # a long title widens nothing

    def test_config_text_rows_title(self):
        self.board.add_board("X", "Leer")
        self.board.add_widget("text")
        w = self.board.board["widgets"][0]
        dialog = ConfigDialog(w)
        dialog.title.setText("Motto")
        dialog.text.setPlainText("Einfach machen")
        w["config"] = dialog.config()
        self.board.save()
        card = self.card("text")
        self.assertEqual((card.title_label.text(), card.text.text()), ("Motto", "Einfach machen"))
        for i in range(6):
            task_store.add_task(f"T{i}", self.db, due_date=date.today().isoformat())
        self.board.add_widget("tasks")
        self.board.board["widgets"][1]["config"] = {"rows": 3}
        self.board.save()
        self.assertEqual(self.home.today_card.max_rows, 3)
        self.assertEqual(self.home.today_card.count_label.text(), "6 heute")

    def test_narrow_window(self):
        self.window.resize(800, 700)
        app.processEvents()
        self.assertEqual(self.home._columns, 2)
        self.assertTrue(self.board._narrow)
        bar, clock = self.home.command_bar, self.home.clock
        self.assertGreaterEqual(bar.y(), clock.y() + clock.height())  # no overlap in the header
        self.window.resize(1440, 900)
        app.processEvents()
        self.assertEqual(self.home._columns, 4)
        self.assertFalse(self.board._narrow)

    def test_broken_setting_opens_with_default(self):
        self.window.close()
        app.processEvents()
        settings_store.set(KEY, {"boards": "kaputt"}, self.db)
        settings_store.set("dashboards_phase55", True, self.db)   # Phase 55: no Creator view here
        self.open()
        self.assertEqual(self.types()[0], "hero")                    # Phase 55/58: the default starts with "Creator"


if __name__ == "__main__":
    unittest.main()
