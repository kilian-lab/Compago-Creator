"""Phase 55: Verlauf and Sicherung have no rail icon any more - Einstellungen leads there."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.features import get_feature                       # noqa: E402
from compago.features.settings.view import SettingsView         # noqa: E402
from compago.ui.qt import application                           # noqa: E402

app = application()


class SettingsLinksTest(unittest.TestCase):
    def test_history_and_backup_buttons(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = SettingsView(Path(tmp) / "s.db")
            sent = []
            page.feature_requested.connect(sent.append)
            page.history_button.click()
            self.assertEqual(sent, ["history"])
            self.assertFalse(get_feature("history").rail)
            self.assertFalse(get_feature("backup").rail)
            page.deleteLater()


if __name__ == "__main__":
    unittest.main()
