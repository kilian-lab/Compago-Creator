"""Phase 46: F11 switches full screen on and off; leaving it restores maximized if it was."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt                                       # noqa: E402
from PySide6.QtTest import QTest                                    # noqa: E402

from compago.storage import profile_store                           # noqa: E402
from compago.ui import shortcuts                                    # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class FullscreenTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "full.db"
        profile_store.save_profile("Alex", "Kreativ", "Videos", self.db)
        self.w = MainWindow(db_path=self.db)
        self.w.resize(1200, 800)
        self.w.show()
        QTest.qWait(50)

    def tearDown(self):
        self.w.close()
        self.w.deleteLater()
        QTest.qWait(50)
        self._tmp.cleanup()

    def test_f11_toggles(self):
        self.assertFalse(self.w.isFullScreen())
        QTest.keyClick(self.w, Qt.Key_F11)
        self.assertTrue(self.w.isFullScreen())
        QTest.keyClick(self.w, Qt.Key_F11)
        self.assertFalse(self.w.isFullScreen())
        self.assertFalse(self.w.isMaximized())

    def test_back_to_maximized(self):
        self.w.showMaximized()
        self.w.toggle_fullscreen()
        self.assertTrue(self.w.isFullScreen())
        self.w.toggle_fullscreen()
        self.assertTrue(self.w.isMaximized())

    def test_title_bar(self):
        """Phase 50: own title bar – hidden in F11 full screen, ‹ › follow the page history."""
        bar = self.w.titlebar
        self.assertTrue(bar.isVisible())
        self.w.toggle_fullscreen()
        self.assertFalse(bar.isVisible())
        self.w.toggle_fullscreen()
        self.assertTrue(bar.isVisible())
        self.assertFalse(bar.back.isEnabled())
        self.w.shell.show_view("tasks")
        self.assertTrue(bar.back.isEnabled())
        bar.back.click()
        self.assertEqual(self.w.shell.current_key(), "home")
        self.assertTrue(bar.forward.isEnabled())
        bar.max_button.click()
        self.assertTrue(self.w.isMaximized())
        self.assertTrue(bar.max_button.maximized)

    def test_listed_in_help(self):
        keys = [k for _, rows in shortcuts.SHORTCUTS for k, _ in rows]
        self.assertIn("F11", keys)


if __name__ == "__main__":
    unittest.main()
