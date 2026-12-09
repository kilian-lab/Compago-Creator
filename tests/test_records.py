"""Phase 19: Decision Log + Research Center (store + pages)."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.storage import activity_store, link_store, note_store   # noqa: E402
from compago.storage import profile_store, project_store             # noqa: E402
from compago.storage import record_store as store                    # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402

app = application()


class RecordStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "r.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_decisions(self):
        pid = project_store.add_project("Kanal", self.db)
        d = store.add("decision", "Nur noch 1 Video pro Woche", self.db, context="Qualität statt Menge",
                      decided_on="2026-11-29", project_id=pid)
        self.assertEqual(store.get("decision", d, self.db)["status"], "offen")
        store.update("decision", d, self.db, status="entschieden")
        store.update("decision", d, self.db, status="überprüft", outcome="Mehr Aufrufe pro Video")
        self.assertEqual([r["id"] for r in store.list_records("decision", self.db, query="aufrufe")], [d])
        self.assertEqual(len(store.list_records("decision", self.db, project_id=pid)), 1)
        actions = [a["action"] for a in activity_store.recent(5, "decision", d, self.db)]
        self.assertEqual(actions[:2], ["status:überprüft", "status:entschieden"])
        with self.assertRaises(ValueError):
            store.update("decision", d, self.db, status="vielleicht")
        nid = note_store.add_note("Analyse", "", self.db)
        link_store.add_link("decision", d, "note", nid, db_path=self.db)
        store.delete("decision", d, self.db)
        self.assertEqual(link_store.all_links(self.db), [])

    def test_sources_collections_report(self):
        a = store.add("source", "Solarzellen erklärt", self.db, url="example.org/solar", collection="Solar")
        store.add("source", "Motorbau", self.db, url="https://x.de", collection="Solar", status="gelesen",
                  description="Gute Skizzen")
        store.add("source", "Kamera-Tipps", self.db, collection="Kanal")
        self.assertEqual(store.get("source", a, self.db)["url"], "https://example.org/solar")
        self.assertEqual(store.collections(self.db), ["Kanal", "Solar"])
        self.assertEqual(len(store.list_records("source", self.db, collection="Solar")), 2)
        nid = store.research_report("Solar", self.db)
        body = note_store.get_note(nid, self.db)["body"]
        self.assertIn("## Neu", body)
        self.assertIn("[Motorbau](https://x.de) – Gute Skizzen", body)
        self.assertNotIn("Kamera", body)
        self.assertIn("Solarzellen", store.export_json("source", self.db))


if __name__ == "__main__":
    unittest.main()
