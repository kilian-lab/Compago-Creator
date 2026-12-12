"""Phase 55: Content-Planer page."""

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.features.planner.view import PlannerView, PostDialog      # noqa: E402
from compago.storage import post_store                                 # noqa: E402
from compago.ui.qt import application                                  # noqa: E402

app = application()


class PlannerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "p.db"
        self.page = PlannerView(self.db)

    def tearDown(self):
        self.page.deleteLater()
        self._tmp.cleanup()

    def test_board_and_schedule(self):
        today = date.today()
        post_store.add_post("Idee A", db_path=self.db)
        post_store.add_post("Reel", "instagram", "short", "scheduled", self.db, publish_date=today.isoformat())
        post_store.add_post("Alt", "x", "post", "editing", self.db,
                            publish_date=(today - timedelta(days=3)).isoformat())
        self.page.refresh()
        self.assertEqual(self.page.columns["idea"].count_label.text(), "1")
        self.assertEqual(self.page.columns["scheduled"].count_label.text(), "1")
        texts = [self.page.schedule.itemAt(i).widget() for i in range(self.page.schedule.count() - 1)]
        heads = [w.text() for w in texts if w.objectName() == "sectionLabel"]
        self.assertEqual([h.split("  ·")[0] for h in heads], ["Überfällig", "Heute", "Ohne Datum"])
        self.page.set_platform("instagram")
        self.assertEqual(self.page.columns["scheduled"].count_label.text(), "1")
        self.assertEqual(self.page.columns["idea"].count_label.text(), "0")

    def test_dialog_creates_and_checks_limits(self):
        def fill(dialog):
            dialog.title.setText("Thread über Licht")
            dialog.platform.setCurrentIndex(dialog.platform.findData("x"))
            dialog.caption.setPlainText("a" * 300)
            dialog.check()
            self.assertIn("280", dialog.check_label.text())             # too long for X
            dialog.caption.setPlainText("Kurz")
            dialog.hashtags.setText("licht, #setup")
            dialog.time.setText("18")
            return True
        with mock.patch.object(PostDialog, "exec", lambda d: fill(d)):
            pid = self.page.edit_post(None)
        post = post_store.get_post(pid, self.db)
        self.assertEqual((post["platform"], post["hashtags"], post["publish_time"]), ("x", "#licht #setup", "18:00"))
        self.assertEqual(self.page.columns["idea"].count_label.text(), "1")

    def test_copy_text(self):
        dialog = PostDialog(self.db)
        dialog.caption.setPlainText("Hallo\n")
        dialog.hashtags.setText("a b")
        dialog.copy_text()
        self.assertEqual(app.clipboard().text(), "Hallo\n\n#a #b")
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
