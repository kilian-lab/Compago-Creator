"""Phase 44: the greeting and a quote appear only at login – on the lock screen card.

Sam, 04.12.2026: "mach die Begrüßung aber nur beim Login, also bei der Passwort-Eingabe".
Home shows no greeting card any more. Passwords here live only in temporary test databases.
"""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                    # noqa: E402

from compago.core import user_settings                              # noqa: E402
from compago.storage import auth_store, profile_store, settings_store  # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
PASSWORD = "test-pass-1"                    # temporary test database only


class LoginGreetingTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "greet.db"
        profile_store.save_profile("Sam", "Kreativ", "Videos", self.db)
        self.windows = []

    def tearDown(self):
        for window in self.windows:               # close and really delete, then let Qt settle
            window.close()
            window.deleteLater()
        QTest.qWait(50)
        self._tmp.cleanup()

    def launch(self):
        window = MainWindow(db_path=self.db)
        window.show()
        QTest.qWait(50)
        self.windows.append(window)
        return window

    def unlock(self, window):
        window.lock_screen.field.setText(PASSWORD)
        window.lock_screen.submit()
        QTest.qWait(400)

    def test_lock_screen_greets_with_name_and_quote(self):
        auth_store.set_password(PASSWORD, self.db)
        w = self.launch()
        screen = w.lock_screen
        self.assertTrue(w.is_locked())
        self.assertRegex(screen.title.text(), r"^Guten (Morgen|Tag|Abend), Sam\.$")
        self.assertTrue(screen.quote.isVisibleTo(screen))
        self.assertTrue(screen.quote.text().startswith("„"))
        self.assertIsNotNone(settings_store.last_greeting(self.db))
        self.assertEqual(screen.greetings_shown, 1)

    def test_home_shows_no_greeting_card(self):
        auth_store.set_password(PASSWORD, self.db)
        w = self.launch()
        self.unlock(w)
        self.assertFalse(w.is_locked())
        QTest.qWait(900)
        self.assertFalse(w.home.greeting_overlay.isVisible())

    def test_without_password_no_greeting_at_all(self):
        w = self.launch()
        QTest.qWait(900)
        self.assertFalse(w.is_locked())
        self.assertFalse(w.home.greeting_overlay.isVisible())
        self.assertEqual(w.lock_screen.greetings_shown, 0)

    def test_new_quote_each_login(self):
        auth_store.set_password(PASSWORD, self.db)
        w = self.launch()
        first = w.lock_screen.quote.text()
        self.unlock(w)
        w.lock()                                         # Ctrl+L
        self.assertTrue(w.is_locked())
        self.assertNotEqual(w.lock_screen.quote.text(), first)
        self.assertEqual(w.lock_screen.greetings_shown, 2)

    def test_switched_off_and_recovery_mode(self):
        auth_store.set_password(PASSWORD, self.db)
        user_settings.save("greeting", False, self.db)
        w = self.launch()
        self.assertEqual(w.lock_screen.title.text(), "Gesperrt")
        self.assertFalse(w.lock_screen.quote.isVisibleTo(w.lock_screen))
        user_settings.save("greeting", True, self.db)
        w.lock_screen.start()
        self.assertTrue(w.lock_screen.quote.isVisibleTo(w.lock_screen))
        w.lock_screen.set_recovery_mode(True)            # the card is about the key then
        self.assertFalse(w.lock_screen.quote.isVisibleTo(w.lock_screen))


if __name__ == "__main__":
    unittest.main()
