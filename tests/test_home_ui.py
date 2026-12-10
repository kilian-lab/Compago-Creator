"""Headless Home (Workspaces) test. Nothing is really launched: desktop.open_path is mocked."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt                                       # noqa: E402
from PySide6.QtTest import QTest                                    # noqa: E402
from PySide6.QtWidgets import QApplication                          # noqa: E402

from compago.storage import launcher_store, profile_store, workspace_store  # noqa: E402
from compago.ui.home.workspace_card import status_text              # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402

from compago.ui.qt import application              # noqa: E402

app = application()      # creates the QApplication with a clean shutdown


class HomeUiTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = self._tmp.name                     # a real folder that exists
        self.db = Path(self._tmp.name) / "home.db"
        self._old_env = os.environ.get("COMPAGO_DB")
        os.environ["COMPAGO_DB"] = str(self.db)          # as the brief asks: temp db via env var
        profile_store.save_profile("Sam", "Kreativ", "Videos", self.db)
        self.window = MainWindow()                       # no db_path -> uses COMPAGO_DB
        self.window.show()
        self.home = self.window.home

    def tearDown(self):
        self.window.close()
        if self._old_env is None:
            os.environ.pop("COMPAGO_DB", None)
        else:
            os.environ["COMPAGO_DB"] = self._old_env
        self._tmp.cleanup()

    def _workspace(self, name):
        return next(w for w in workspace_store.list_workspaces(self.db) if w["name"] == name)

    def test_home_is_default_with_four_seeded_cards(self):
        self.assertIs(self.window.shell.views.currentWidget(), self.home)
        names = [c.workspace["name"] for c in self.home.cards.values()]
        self.assertEqual(names, ["Aufnahme", "Schnitt", "Upload", "Fokus"])
        self.assertTrue(self.window.shell.rail.buttons["home"].isChecked())

    def test_add_folder_start_and_active_state(self):
        aufnahme = self._workspace("Aufnahme")
        workspace_store.add_item(aufnahme["id"], "folder", "Aufnahmen", self.folder, self.db)
        self.home.refresh()
        card = self.home.cards[aufnahme["id"]]
        self.assertEqual(card.items_label.full_text(), "Aufnahmen")
        self.assertFalse(card.is_active())

        with mock.patch("compago.system.desktop.open_path") as startfile:
            card.start_button.click()
        startfile.assert_called_once_with(self.folder)        # the launch call
        self.assertTrue(self.home.is_active(aufnahme["id"]))
        self.assertTrue(card.is_active())
        self.assertEqual(card.start_button.text(), "Beenden")   # its time is tracked (Phase 34)
        self.assertFalse(card.active_label.isHidden())       # "Aktiv" shown in the corner

    def test_command_bar_starts_workspace(self):
        upload = self._workspace("Upload")
        workspace_store.add_item(upload["id"], "url", "YouTube Studio",
                                 "https://studio.youtube.com", self.db)
        self.home.refresh()
        bar = self.home.command_bar
        with mock.patch("webbrowser.open") as browser:
            bar.focus_bar()
            QTest.keyClicks(bar.edit, "Starte Upload")
            self.assertEqual(bar.matches()[0].kind, "workspace")
            QTest.keyClick(bar.edit, Qt.Key_Return)
        browser.assert_called_once_with("https://studio.youtube.com")
        self.assertTrue(self.home.is_active(upload["id"]))
        self.assertEqual(bar.edit.text(), "")                 # cleared after running

    def test_command_bar_finds_quickstart_launcher(self):
        launcher_store.add_launcher("Spotify", r"C:\nirgendwo\Spotify.exe", self.db)
        bar = self.home.command_bar
        QTest.keyClicks(bar.edit, "spot")
        self.assertEqual(bar.matches()[0].name, "Spotify")
        with mock.patch("compago.system.desktop.open_path") as startfile:
            QTest.keyClick(bar.edit, Qt.Key_Return)
        startfile.assert_called_once_with(r"C:\nirgendwo\Spotify.exe")

    def test_switch_to_feature_and_back_pauses_readings(self):
        shell = self.window.shell
        shell.rail.buttons["projects"].click()
        self.assertIs(shell.views.currentWidget(), self.window.pages["projects"])
        self.assertFalse(shell.process_monitor._timer.isActive())   # readings only feed Home
        shell.rail.buttons["home"].click()
        self.assertIs(shell.views.currentWidget(), self.home)
        self.assertTrue(shell.process_monitor._timer.isActive())

    def test_command_bar_opens_a_feature(self):
        bar = self.home.command_bar
        QTest.keyClicks(bar.edit, "Projekte")
        QTest.keyClick(bar.edit, Qt.Key_Return)
        self.assertIs(self.window.shell.views.currentWidget(), self.window.pages["projects"])
        self.assertTrue(self.window.shell.rail.buttons["projects"].isChecked())

    def test_status_line_checks(self):
        ws = {"items": [], "min_free_gb": 50.0}
        self.assertEqual(status_text(ws, 412.4), ("412 GB frei", False))
        self.assertEqual(status_text(ws, 30.0), ("Nur 30 GB frei (min. 50)", True))
        ws = {"items": [{"kind": "app", "path": r"C:\gibt\es\nicht.exe"}], "min_free_gb": None}
        self.assertEqual(status_text(ws, 100.0), ("1 Pfad fehlt", True))
        ws = {"items": [{"kind": "folder", "path": self.folder},
                        {"kind": "url", "path": "https://x.de"}], "min_free_gb": None}
        self.assertEqual(status_text(ws, 100.0), ("2 Einträge bereit", False))
        ws = {"items": [{"kind": "url", "path": "https://x.de"}], "min_free_gb": None}
        self.assertEqual(status_text(ws, 100.0), ("1 Eintrag bereit", False))

    def test_rings_and_processes_fill_in(self):
        QTest.qWait(2500)                      # one system sample + one background process scan
        self.assertIsNotNone(self.home.system.rings["cpu"].value())
        self.assertIsNotNone(self.home.system.rings["ram"].value())
        self.assertTrue(self.home.processes.rows[0][0].full_text())


if __name__ == "__main__":
    unittest.main()
