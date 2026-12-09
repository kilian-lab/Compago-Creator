"""Phase 55: Integrationen page - profiles per platform, honest status, YouTube entry."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt                                               # noqa: E402
from PySide6.QtTest import QTest                                            # noqa: E402

from compago.features.integrations.view import IntegrationsView              # noqa: E402
from compago.integrations import youtube                                    # noqa: E402
from compago.storage import stats_store                                     # noqa: E402
from compago.ui.qt import application                                       # noqa: E402

app = application()


class IntegrationsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "i.db"
        self.page = IntegrationsView(self.db)

    def tearDown(self):
        self.page.deleteLater()
        self._tmp.cleanup()

    def test_every_platform_has_a_card_nothing_set_up(self):
        self.assertNotIn("other", self.page.cards)
        self.assertEqual(len(self.page.cards), 9)
        self.assertEqual(self.page.info_label.text(), "0 von 9 eingerichtet")
        card = self.page.cards["tiktok"]
        self.assertFalse(card.open_button.isEnabled())
        self.assertEqual(card.status.text(), "nicht eingerichtet")

    def test_handle_and_goal_are_saved(self):
        card = self.page.cards["tiktok"]
        card.handle.setText("@sam")
        card.goal.setValue(10000)
        card.save()
        self.assertEqual(stats_store.profiles(self.db)["tiktok"]["goal"], 10000)
        self.assertEqual(card.link(), "https://www.tiktok.com/@sam")
        self.assertTrue(card.open_button.isEnabled())
        self.assertIn("manuell", card.status.text())
        with mock.patch("compago.features.integrations.view.QDesktopServices.openUrl") as opened:
            card.open_profile()
        self.assertEqual(opened.call_args[0][0].toString(), "https://www.tiktok.com/@sam")
        self.page.refresh()
        self.assertEqual(self.page.info_label.text(), "1 von 9 eingerichtet")

    def test_typing_then_clicking_open_works_like_a_person_does(self):
        """Sam (06.12.2026, "this doesnt work"): type a name, click "Profil öffnen" at once."""
        self.page.resize(1300, 700)
        self.page.show()
        card = self.page.cards["instagram"]
        card.handle.setFocus()
        QTest.keyClicks(card.handle, "sam")                       # no Tab, no Enter
        self.assertTrue(card.open_button.isEnabled())
        with mock.patch("compago.features.integrations.view.QDesktopServices.openUrl") as opened:
            QTest.mouseClick(card.open_button, Qt.LeftButton)
        self.assertEqual(opened.call_args[0][0].toString(), "https://www.instagram.com/sam")
        self.assertEqual(stats_store.profiles(self.db)["instagram"]["handle"], "sam")    # saved too
        self.assertEqual(self.page.info_label.text(), "1 von 9 eingerichtet")             # count follows
        self.assertGreaterEqual(card.goal.singleStep(), 100)          # arrows move in useful steps
        studio = self.page.cards["youtube"].extra.itemAt(0).widget()
        self.assertGreaterEqual(studio.width(), studio.sizeHint().width())   # "YouTube verbinden …" not cut

    def test_youtube_status_is_honest_and_opens_the_studio(self):
        sent = []
        self.page.feature_requested.connect(sent.append)
        self.assertNotIn("verbunden", self.page.cards["youtube"].status.text())
        with mock.patch.object(youtube, "active_channel", return_value="UC1"):
            self.page.refresh()
        card = self.page.cards["youtube"]
        self.assertTrue(card.status.text().startswith("verbunden"))
        card.handle.setText("@k")
        card.save()                                       # the connection stays the status
        self.assertTrue(card.status.text().startswith("verbunden"))
        studio = card.extra.itemAt(0).widget()
        studio.click()
        self.assertEqual(sent, ["youtube"])


if __name__ == "__main__":
    unittest.main()
