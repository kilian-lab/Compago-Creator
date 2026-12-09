"""App password (Phase 32): storage, onboarding field, lock screen and settings dialog.

Every test uses its own temporary database – the real one is never touched.
"""

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.storage import auth_store, profile_store            # noqa: E402
from compago.ui.main_window import MainWindow                    # noqa: E402
from compago.ui.qt import application                            # noqa: E402
from compago.ui.security_dialog import SecurityDialog            # noqa: E402
from PySide6.QtCore import QEventLoop, QTimer                    # noqa: E402

app = application()


def _spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_idle(flow, timeout_ms=3000):
    """Let Qt run until the onboarding's page fade has finished."""
    waited = 0
    _spin(30)
    while not flow.is_idle() and waited < timeout_ms:
        _spin(20)
        waited += 20
PW = "test-pass-1"           # a throwaway password for the temporary databases only


def _dump(db):
    with closing(sqlite3.connect(db)) as con:
        return "\n".join(con.iterdump())


class TempDb(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "pw.db"

    def tearDown(self):
        self._tmp.cleanup()


class AuthStoreTest(TempDb):
    def test_only_a_salted_hash_is_stored(self):
        self.assertFalse(auth_store.has_password(self.db))
        self.assertTrue(auth_store.check_password("anything", self.db))   # no password: open
        auth_store.set_password(PW, self.db)
        self.assertTrue(auth_store.check_password(PW, self.db))
        self.assertFalse(auth_store.check_password(PW + "x", self.db))
        dump = _dump(self.db)
        self.assertNotIn(PW, dump)
        first = auth_store._record(self.db)["salt"]
        auth_store.set_password(PW, self.db)
        self.assertNotEqual(first, auth_store._record(self.db)["salt"])  # fresh salt each time

    def test_too_short_is_refused(self):
        with self.assertRaises(ValueError):
            auth_store.set_password("abc", self.db)
        self.assertFalse(auth_store.has_password(self.db))

    def test_wait_grows_after_three_failures_and_resets(self):
        waits = [auth_store.register_failure(now=1000, db_path=self.db) for _ in range(6)]
        self.assertEqual(waits, [0, 0, 30, 60, 120, 240])
        self.assertEqual(auth_store.wait_seconds(now=1000, db_path=self.db), 240)
        self.assertEqual(auth_store.wait_seconds(now=1240, db_path=self.db), 0)
        for _ in range(20):
            wait = auth_store.register_failure(now=0, db_path=self.db)
        self.assertEqual(wait, auth_store.MAX_WAIT_S)
        auth_store.reset_failures(self.db)
        self.assertEqual(auth_store.failure_count(self.db), 0)

    def test_recovery_key_is_one_time_and_removes_the_password(self):
        auth_store.set_password(PW, self.db)
        key = auth_store.create_recovery_key(self.db)
        self.assertRegex(key, r"^[A-Z2-9]{5}(-[A-Z2-9]{5}){3}$")
        self.assertNotIn(key.replace("-", ""), _dump(self.db))
        self.assertFalse(auth_store.use_recovery_key("AAAAA-AAAAA-AAAAA-AAAAA", self.db))
        self.assertTrue(auth_store.use_recovery_key(key.lower().replace("-", " "), self.db))
        self.assertFalse(auth_store.has_password(self.db))
        self.assertFalse(auth_store.use_recovery_key(key, self.db))       # used up


class OnboardingPasswordTest(TempDb):
    def _walk(self, window, password, repeat=None):
        flow = window.onboarding
        flow.name_input.setText("Test")
        flow.password_input.setText(password)
        flow.password_repeat.setText(password if repeat is None else repeat)
        flow.submit_button.click()
        wait_idle(flow)
        return flow

    def test_mismatch_stays_on_name_page(self):
        window = MainWindow(db_path=self.db)
        flow = self._walk(window, PW, repeat=PW + "!")
        self.assertIs(flow.stack.currentWidget(), flow.name_page)
        self.assertIn("nicht gleich", flow.name_hint.text())
        window.close()

    def test_password_is_set_on_finish_and_key_offered(self):
        window = MainWindow(db_path=self.db)
        keys = []
        window.onboarding.recovery_key_created.connect(keys.append)
        flow = self._walk(window, PW)
        self.assertFalse(auth_store.has_password(self.db))      # nothing saved before "Fertig"
        flow.occupation_input.setText("Schule")
        flow._go_to(flow.goals_page)
        wait_idle(flow)
        flow.goals_input.setPlainText("Lernen")
        flow.goals_next.click()
        wait_idle(flow)
        flow.finish_button.click()
        self.assertTrue(auth_store.check_password(PW, self.db))
        _spin(flow.FINISH_DELAY_MS + 200)
        self.assertEqual(len(keys), 1)
        self.assertTrue(auth_store.has_recovery_key(self.db))
        window.close()


class LockScreenTest(TempDb):
    def setUp(self):
        super().setUp()
        profile_store.save_profile("Test", "Schule", "Lernen", self.db)
        auth_store.set_password(PW, self.db)

    def test_starts_locked_and_unlocks(self):
        window = MainWindow(db_path=self.db)
        self.assertTrue(window.is_locked())
        window.lock_screen.field.setText(PW)
        window.lock_screen.unlock_button.click()
        self.assertFalse(window.is_locked())
        self.assertIs(window.screens.currentWidget(), window.shell)
        window.lock()                                           # Ctrl+L
        self.assertTrue(window.is_locked())
        window.lock_screen.field.setText(PW)
        window.lock_screen.submit()
        self.assertIs(window.screens.currentWidget(), window.shell)
        window.close()

    def test_three_wrong_passwords_force_a_wait(self):
        window = MainWindow(db_path=self.db)
        screen = window.lock_screen
        for _ in range(3):
            screen.field.setText("wrong")
            screen.submit()
        self.assertTrue(screen.is_waiting())
        self.assertFalse(screen.unlock_button.isEnabled())
        self.assertIn("Nächster Versuch", screen.status.text())
        screen.field.setText(PW)
        screen.submit()                                          # ignored while waiting
        self.assertTrue(window.is_locked())
        window.close()
        # a restart does not skip the wait
        again = MainWindow(db_path=self.db)
        self.assertTrue(again.lock_screen.is_waiting())
        again.close()

    def test_recovery_key_unlocks_and_opens_settings(self):
        key = auth_store.create_recovery_key(self.db)
        window = MainWindow(db_path=self.db)
        screen = window.lock_screen
        self.assertTrue(screen.switch_button.isVisibleTo(window))
        screen.set_recovery_mode(True)
        screen.field.setText(key)
        screen.submit()
        self.assertFalse(window.is_locked())
        self.assertFalse(auth_store.has_password(self.db))
        self.assertIsNotNone(window.security_dialog)
        window.security_dialog.reject()
        window.close()

    def test_no_password_means_no_lock(self):
        auth_store.clear_password(self.db)
        window = MainWindow(db_path=self.db)
        self.assertFalse(window.is_locked())
        window.lock()
        self.assertFalse(window.is_locked())
        window.close()


class SecurityDialogTest(TempDb):
    def test_set_change_and_remove(self):
        dialog = SecurityDialog(self.db)
        self.assertIsNone(dialog.current)
        texts = [lbl.text() for lbl in dialog.findChildren(type(dialog.status))]
        self.assertTrue(any("NICHT verschlüsselt" in t for t in texts))   # the honest note is shown
        dialog.new.setText(PW)
        dialog.repeat.setText(PW)
        dialog.save()
        self.assertTrue(auth_store.check_password(PW, self.db))
        self.assertTrue(auth_store.has_recovery_key(self.db))
        dialog.recovery_dialog.reject()

        dialog = SecurityDialog(self.db)
        dialog.current.setText("wrong")
        dialog.remove()
        self.assertTrue(auth_store.has_password(self.db))
        self.assertIn("stimmt nicht", dialog.status.text())
        dialog.current.setText(PW)
        dialog.remove()
        self.assertFalse(auth_store.has_password(self.db))
        self.assertFalse(auth_store.has_recovery_key(self.db))


if __name__ == "__main__":
    unittest.main()
