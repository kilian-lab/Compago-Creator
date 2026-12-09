"""Phase 20: Personal CRM (store, reminders, page)."""

import os
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import reminders                                  # noqa: E402
from compago.storage import contact_store as store                  # noqa: E402
from compago.storage import notification_store, profile_store, project_store, task_store  # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()
TODAY = date.today().isoformat()


class ContactStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "c.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_contacts_conversations_follow_ups(self):
        cid = store.add_contact("Lena Berg", self.db, company="Studio Nord", email="lena@example.org",
                                kind="Kunde", next_follow_up=TODAY)
        with self.assertRaises(ValueError):
            store.add_contact("X", self.db, email="kein-mail")
        with self.assertRaises(ValueError):
            store.update_contact(cid, self.db, kind="Feind")
        store.add_conversation(cid, "Angebot besprochen", self.db, date="2026-11-20", channel="Telefon")
        store.add_conversation(cid, "Kurzes Update", self.db, date="2026-11-25")
        self.assertEqual(store.get_contact(cid, self.db)["last_contact"], "2026-11-25")
        self.assertEqual(store.conversations(cid, self.db)[0]["summary"], "Kurzes Update")
        tid = store.add_follow_up(cid, "Angebot schicken", self.db, due_date=TODAY)
        self.assertEqual([t["id"] for t in store.follow_ups(cid, self.db)], [tid])
        task_store.set_done(tid, True, self.db)
        self.assertEqual(store.follow_ups(cid, self.db), [])
        pid = project_store.add_project("Website", self.db)
        store.link_project(cid, pid, self.db)
        self.assertEqual(store.projects(cid, self.db)[0]["title"], "Website")
        self.assertEqual([c["id"] for c in store.list_contacts(self.db, query="nord")], [cid])
        self.assertEqual(len(store.list_contacts(self.db, due_only=True)), 1)
        store.delete_contact(cid, self.db)
        self.assertIsNotNone(task_store.get_task(tid, self.db))                 # task stays

    def test_follow_up_reminder(self):
        out = reminders.due(datetime(2026, 11, 29, 9), contacts=[
            {"id": 1, "name": "Lena", "company": "", "next_follow_up": "2026-11-28"},
            {"id": 2, "name": "Tom", "company": "", "next_follow_up": "2026-12-05"}])
        self.assertEqual([(c["title"], c["item_type"]) for c in out], [("Nachfassen: Lena", "contact")])


if __name__ == "__main__":
    unittest.main()
