"""v0.65: where secrets are kept on Linux and macOS (system key store, else a private file)."""

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from compago.integrations import secrets


class FakeKeyring:
    def __init__(self):
        self.items = {}

    def get_password(self, service, account):
        return self.items.get((service, account))

    def set_password(self, service, account, value):
        self.items[(service, account)] = value


class SecretsStoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "s.db"

    def tearDown(self):
        self._tmp.cleanup()

    def test_own_database_never_uses_the_system_key_store(self):
        self.assertIsNone(secrets._store(self.db))
        secrets.put("claude", "sk-test", self.db)
        self.assertEqual(secrets.get("claude", None, self.db), "sk-test")
        if os.name != "nt":                         # the plain file is for this user alone
            mode = stat.S_IMODE(secrets.path(self.db).stat().st_mode)
            self.assertEqual(mode, 0o600)

    @unittest.skipIf(os.name == "nt", "Windows uses DPAPI")
    def test_key_store_takes_over_and_the_old_file_is_moved_in(self):
        secrets.put("obs", "pw1", self.db)                       # written before a key store was there
        ring = FakeKeyring()
        with mock.patch.object(secrets, "_store", return_value=ring):
            self.assertEqual(secrets.get("obs", None, self.db), "pw1")      # moved into the key store
            self.assertFalse(secrets.path(self.db).exists())                # plain file gone
            secrets.put("claude", "sk-2", self.db)
            self.assertEqual(secrets.get("claude", None, self.db), "sk-2")
        self.assertEqual(len(ring.items), 1)                                 # one entry holds the set
        self.assertIn("sk-2", next(iter(ring.items.values())))


if __name__ == "__main__":
    unittest.main()
