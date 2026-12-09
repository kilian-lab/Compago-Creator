"""v0.59.2: the YouTube-Studio page speaks the app language (Sam's app runs in English and the
page was still all German)."""

import importlib
import os
import tempfile
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QAbstractButton, QCheckBox, QComboBox, QLabel, QLineEdit, QListWidget  # noqa: E402

from compago import i18n                                            # noqa: E402
from compago.integrations import google, youtube                    # noqa: E402
from compago.storage import youtube_store as store                  # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
GERMAN = ("Aufrufe", "Abonnenten", "Zeitraum", "Kanal ", "Verbinden", "verbinden", "Schlüssel", "Wiedergabe",
          "Videos pro Woche", "Noch ", "Übersicht", "Planung", "öffentlich", "Stand:")


def texts(widget):
    out = []
    for w in widget.findChildren(QLabel):
        out.append(w.text())
    for w in widget.findChildren(QAbstractButton):
        out += [w.text(), w.toolTip()]
    for w in widget.findChildren(QLineEdit):
        out.append(w.placeholderText())
    for w in widget.findChildren(QComboBox):
        out += [w.itemText(i) for i in range(w.count())]
    for w in widget.findChildren(QListWidget):
        out += [w.item(i).text() for i in range(w.count())]
    return [t for t in out if t]


class EnglishPageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "c.db"
        i18n.set_language("en")
        from compago.features.creator import view
        self.view = importlib.reload(view)                   # module-level labels follow the language

    def tearDown(self):
        i18n.set_language("de")
        importlib.reload(self.view)
        self._tmp.cleanup()

    def test_setup_page_is_english(self):
        page = self.view.CreatorView(self.db)
        found = [t for t in texts(page) if any(g in t for g in GERMAN)]
        self.assertEqual(found, [])
        self.assertIn("How to get the app key", self.view.STEPS)
        page.close()

    def test_connected_page_is_english(self):
        cid = "UCtest"
        store.save_channel(cid, {"title": "Test", "subscribers": 5_800_000, "views": 6_000_000_000, "videos": 12,
                                 "custom_url": "@test", "hidden_subscribers": 0}, self.db)
        today = date.today()
        store.save_videos(cid, [{"id": "v1", "title": "First", "privacy": "public", "views": 10, "likes": 2,
                                 "comments": 1, "published_at": f"{today}T10:00:00Z"},
                                {"id": "v2", "title": "Soon", "privacy": "private", "views": 0}], self.db)
        store.save_days(cid, [{"day": str(today - timedelta(days=n)), "views": 100 + n, "minutes": 60,
                               "subs_gained": 3, "subs_lost": 1} for n in range(1, 40)], self.db)
        with mock.patch.object(youtube, "active_channel", return_value=cid), \
                mock.patch.object(youtube, "connected", return_value=[cid]), \
                mock.patch.object(youtube, "due", return_value=False), \
                mock.patch.object(youtube, "last_sync", return_value=time.time()):
            page = self.view.CreatorView(self.db)
            page.resize(1300, 900)
            page.show()
            app.processEvents()
            all_texts = texts(page) + [page.info_label.text()]
            page.close()
        found = [t for t in all_texts if any(g in t for g in GERMAN)]
        self.assertEqual(found, [])
        self.assertTrue(any("subscribers" in t for t in all_texts))
        self.assertTrue(any("views" in t for t in all_texts))

    def test_google_errors_are_translated(self):
        tables = set()
        for table in i18n.TABLES:
            tables |= set(table)
        for text in google.EXPLAIN.values():
            self.assertIn(text, tables)
        self.assertEqual(i18n.tr(google.EXPLAIN["offline"]), "No internet connection.")


if __name__ == "__main__":
    unittest.main()
