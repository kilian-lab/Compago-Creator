"""Phase 40: the very first start – starter workspaces, first goal, language, "Erste Schritte"."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import dashboard as rules                          # noqa: E402
from compago.core import first_steps                                 # noqa: E402
from compago.storage import (focus_store, goal_store, project_store, settings_store, task_store,  # noqa: E402
                             workspace_store as ws)
from compago.storage import profile_store                            # noqa: E402
from compago.ui.home.dashboard_board import KEY                      # noqa: E402
from compago.ui.home.work_cards import BLITZ_RECENT_KEY, FirstStepsCard  # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.onboarding import OnboardingFlow         # noqa: E402
from compago.ui.qt import application                                # noqa: E402

app = application()


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "first.db"

    def tearDown(self):
        self._tmp.cleanup()


class StarterTest(Base):
    def test_occupation_picks_the_set(self):
        cases = {"Schule": "schule", "Studium": "schule", "Arbeit": "arbeit", "Selbstständig": "selbststaendig",
                 "Kreativ": "kreativ", "Sonstiges": "allgemein", "": "allgemein", None: "allgemein",
                 "YouTube und Schule": "kreativ", "Entwickler": "arbeit"}
        for text, key in cases.items():
            self.assertEqual(ws.starter_set(text), key, text)

    def test_creator_set_keeps_disk_warning(self):
        ws.ensure_defaults(self.db, occupation="Kreativ")
        spaces = ws.list_workspaces(self.db)
        self.assertEqual([s["name"] for s in spaces], ["Aufnahme", "Schnitt", "Upload", "Fokus"])
        self.assertEqual(spaces[0]["min_free_gb"], 50.0)

    def test_school_set(self):
        ws.ensure_defaults(self.db, occupation="Schule")
        self.assertEqual([s["name"] for s in ws.list_workspaces(self.db)], ["Lernen", "Abgaben", "Recherche", "Fokus"])


class FirstStepsTest(Base):
    def test_ticks_off_from_real_data(self):
        self.assertEqual(first_steps.done_keys(self.db), set())
        settings_store.set("language", "de", self.db)
        settings_store.set("appearance", {}, self.db)
        project_store.add_project("P", self.db)
        task_store.add_task("T", self.db)
        wid = ws.add_workspace("W", self.db)
        ws.add_item(wid, "url", "Site", "https://example.org", self.db)
        settings_store.set(BLITZ_RECENT_KEY, [["note", 1, "x"]], self.db)
        self.assertFalse(first_steps.all_done(self.db))
        focus_store.start(None, 25, self.db)
        self.assertTrue(first_steps.all_done(self.db))

    def test_card_buttons(self):
        card = FirstStepsCard()
        card.load(self.db)
        self.assertEqual(card.count_label.text(), f"0/{len(first_steps.STEPS)}")
        asked = []
        card.create_requested.connect(lambda k: asked.append(("create", k)))
        card.feature_requested.connect(lambda k: asked.append(("feature", k)))
        card.buttons["task"].click()
        card.buttons["language"].click()
        card.buttons["blitz"].click()                               # only explains itself
        self.assertEqual(asked, [("create", "task"), ("feature", "settings")])
        task_store.add_task("T", self.db)
        card.load(self.db)
        self.assertFalse(card.buttons["task"].isEnabled())
        self.assertTrue(card.buttons["task"].text().startswith("✓"))


class BoardTest(Base):
    def setUp(self):
        super().setUp()
        profile_store.save_profile("Test", "Schule", "", self.db)
        self.windows = []

    def tearDown(self):
        for w in self.windows:
            w.close()
        app.processEvents()
        super().tearDown()

    def DashboardBoard(self, _fixed, db):           # the real board, with Home's live cards around it
        window = MainWindow(db_path=db)
        self.windows.append(window)
        app.processEvents()
        return window.home.dashboard

    def types(self, board):
        return [w["type"] for w in board.board["widgets"]]

    def test_new_user_gets_first_steps_on_top_once_dismissed_gone(self):
        board = self.DashboardBoard({}, self.db)
        self.assertEqual(self.types(board)[0], "start")
        self.assertEqual(board.board["widgets"][0]["w"], 12)
        self.assertIsNotNone(settings_store.get(KEY, None, self.db))   # stored at once
        card = next(t.card for t in board.tiles if t.widget["type"] == "start")
        card.hide_button.click()
        self.assertNotIn("start", self.types(board))
        self.assertNotIn("start", self.types(self.DashboardBoard({}, self.db)))

    def test_existing_user_untouched(self):
        settings_store.set(KEY, rules.default(), self.db)
        self.assertNotIn("start", self.types(self.DashboardBoard({}, self.db)))

    def test_all_done_goes_at_next_start(self):
        self.DashboardBoard({}, self.db)
        for key in ("language", "appearance"):
            settings_store.set(key, "x", self.db)
        project_store.add_project("P", self.db)
        task_store.add_task("T", self.db)
        ws.add_item(ws.add_workspace("W", self.db), "url", "S", "https://example.org", self.db)
        settings_store.set(BLITZ_RECENT_KEY, [["note", 1, "x"]], self.db)
        focus_store.start(None, 25, self.db)
        self.assertNotIn("start", self.types(self.DashboardBoard({}, self.db)))


class LanguageTest(Base):
    def test_choosing_another_language_asks_for_restart(self):
        from compago import i18n
        flow = OnboardingFlow(self.db)
        fired = []
        flow.restart_requested.connect(lambda: fired.append(1))
        flow.choose_language(i18n.language())                  # same language: nothing
        self.assertEqual(fired, [])
        other = next(c for c in i18n.LANGUAGES if c != i18n.language())
        flow.choose_language(other)
        self.assertEqual(fired, [1])
        self.assertEqual(settings_store.get("language", None, self.db), other)


if __name__ == "__main__":
    unittest.main()
