"""Phase 55: Dateien became the Mediathek - creator formats and media first."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt                                       # noqa: E402

from compago.core import files as rules                            # noqa: E402
from compago.features.files.view import FilesView                  # noqa: E402
from compago.ui.qt import application                              # noqa: E402

app = application()


class MediathekTest(unittest.TestCase):
    def test_creator_formats(self):
        for name, cat in (("a.braw", "Videos"), ("b.MTS", "Videos"), ("c.srt", "Untertitel"), ("d.cr3", "Bilder"),
                          ("e.aiff", "Audio"), ("f.fcpxml", "Projekte"), ("g.pdf", "Dokumente"), ("h.xyz", "Sonstiges")):
            self.assertEqual(rules.category(name), cat, name)
        self.assertEqual(rules.CATEGORY_NAMES[:len(rules.MEDIA)], list(rules.MEDIA))
        self.assertEqual(rules.CATEGORY_NAMES[-1], "Sonstiges")

    def test_media_first_in_the_side_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = FilesView(Path(tmp) / "m.db", start_folder=tmp)
            data = [page.places.item(i).data(Qt.UserRole) for i in range(page.places.count())]
            self.assertEqual(page.title_label.text(), "Mediathek")
            self.assertEqual(data[0], ("collection", "alle"))
            self.assertEqual([d[1] for d in data[3:3 + len(rules.MEDIA)]], list(rules.MEDIA))
            first_folder = next(i for i, d in enumerate(data) if d and d[0] == "folder")
            last_collection = max(i for i, d in enumerate(data) if d and d[0] == "collection")
            self.assertGreater(first_folder, last_collection)
            page.deleteLater()


if __name__ == "__main__":
    unittest.main()
