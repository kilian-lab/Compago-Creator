"""Headless UI test: walk through the whole onboarding with a temporary database."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")   # no real window needed

from PySide6.QtTest import QTest                         # noqa: E402
from PySide6.QtWidgets import QApplication               # noqa: E402

from compago.storage import profile_store                # noqa: E402
from compago.ui.main_window import MainWindow            # noqa: E402

from compago.ui.qt import application              # noqa: E402

app = application()      # creates the QApplication with a clean shutdown


def wait_idle(flow, timeout_ms=3000):
    """Let Qt run until the page fade has finished."""
    waited = 0
    QTest.qWait(30)
    while not flow.is_idle() and waited < timeout_ms:
        QTest.qWait(20)
        waited += 20


class OnboardingUiTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "ui.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_full_walkthrough_saves_answers(self):
        window = MainWindow(db_path=self.db)
        window.show()
        flow = window.onboarding
        self.assertIs(flow.stack.currentWidget(), flow.name_page)
        self.assertEqual(flow.name_page.graphicsEffect().opacity(), 1.0)  # not dimmed

        # name -> greeting
        flow.name_input.setText("Test")
        flow.submit_button.click()
        wait_idle(flow)
        self.assertIs(flow.stack.currentWidget(), flow.greeting_page)
        self.assertEqual(flow.greeting_label.text(), "Willkommen in Compago Creator, Test.")

        # greeting -> occupation
        flow.start_button.click()
        wait_idle(flow)
        self.assertIs(flow.stack.currentWidget(), flow.occupation_page)

        # empty occupation is rejected (pink flash), then a chip fills the field
        flow.occupation_next.click()
        wait_idle(flow)
        self.assertIs(flow.stack.currentWidget(), flow.occupation_page)
        self.assertTrue(flow.occupation_input.property("error"))
        flow.chips["Schule"].click()
        self.assertEqual(flow.occupation_input.text(), "Schule")
        flow.occupation_next.click()
        wait_idle(flow)
        self.assertIs(flow.stack.currentWidget(), flow.goals_page)

        # empty goals rejected, then filled
        flow.goals_next.click()
        wait_idle(flow)
        self.assertIs(flow.stack.currentWidget(), flow.goals_page)
        flow.goals_input.setPlainText("Ordnung in meine Projekte bringen")
        flow.goals_next.click()
        wait_idle(flow)
        self.assertIs(flow.stack.currentWidget(), flow.summary_page)
        self.assertEqual(flow.summary_title.text(), "Alles klar, Test.")

        # Fertig -> saved
        self.assertIsNone(profile_store.load_profile(self.db))
        flow.finish_button.click()
        self.assertIn("Profil gespeichert.", flow.status_label.text())
        profile = profile_store.load_profile(self.db)
        self.assertEqual(profile["name"], "Test")
        self.assertEqual(profile["occupation"], "Schule")
        self.assertEqual(profile["goals"], "Ordnung in meine Projekte bringen")

        # after a short pause Home takes over, greeting by name
        self.assertIs(window.screens.currentWidget(), window.welcome)
        QTest.qWait(flow.FINISH_DELAY_MS + 200)
        self.assertIs(window.screens.currentWidget(), window.shell)
        self.assertIs(window.shell.views.currentWidget(), window.home)
        self.assertTrue(window.home.greeting.text().endswith(", Test"))
        self.assertEqual(window.shell.rail.avatar.text(), "T")              # rail knows the name
        window.close()

    def test_returning_user_goes_to_home_and_can_restart(self):
        profile_store.save_profile("Sam", "Arbeit", "Ein Ziel", self.db)
        window = MainWindow(db_path=self.db)
        window.show()
        self.assertIs(window.screens.currentWidget(), window.shell)
        self.assertIs(window.shell.views.currentWidget(), window.home)

        # "Profil neu einrichten" in the rail's profile menu
        window.shell.rail.reset_action.trigger()
        flow = window.onboarding
        self.assertIs(window.screens.currentWidget(), window.welcome)
        self.assertIs(flow.stack.currentWidget(), flow.name_page)
        self.assertEqual(flow.name_input.text(), "Sam")          # prefilled
        self.assertTrue(flow.chips["Arbeit"].isChecked())
        window.close()

    def test_chip_toggle_adds_and_removes(self):
        window = MainWindow(db_path=self.db)
        flow = window.onboarding
        flow.occupation_input.setText("Musik")
        flow.chips["Kreativ"].click()
        self.assertEqual(flow.occupation_input.text(), "Musik, Kreativ")
        flow.chips["Kreativ"].click()
        self.assertEqual(flow.occupation_input.text(), "Musik")
        window.close()


if __name__ == "__main__":
    unittest.main()
