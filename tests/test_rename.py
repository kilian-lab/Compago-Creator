"""Phase 52: NodusOS -> Compago. Old data, old exports and old links keep working."""

import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest import mock

from compago import __version__
from compago.core import wikilinks
from compago.integrations import secrets
from compago.system import autostart, legacy
from compago.ui import appearance


def make_db(path, text):
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE t (x TEXT)")
        db.execute("INSERT INTO t VALUES (?)", (text,))
        db.commit()


def read_db(path):
    with closing(sqlite3.connect(path)) as db:
        return db.execute("SELECT x FROM t").fetchone()[0]


class DataMigrationTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.old = self.base / "NodusOS"
        (self.old / "backups").mkdir(parents=True)
        make_db(self.old / "nodusos.db", "meine Daten")
        make_db(self.old / "backups" / "nodusos-auto-20261204-090000.db", "gestern")
        (self.old / "fehler.log").write_text("alt", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("COMPAGO_DB", "NODUSOS_DB")}
        self._env = mock.patch.dict(os.environ, env, clear=True)
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()

    def test_copies_everything_and_keeps_the_original(self):
        new = legacy.migrate_data(self.base)
        self.assertEqual(new, self.base / "Compago")
        self.assertEqual(read_db(new / "compago.db"), "meine Daten")
        self.assertFalse((new / "nodusos.db").exists())                    # only under the new name
        self.assertEqual(read_db(new / "backups" / "nodusos-auto-20261204-090000.db"), "gestern")
        self.assertEqual((new / "fehler.log").read_text(encoding="utf-8"), "alt")
        # the original is still there, plus a backup made before copying
        self.assertEqual(read_db(self.old / "nodusos.db"), "meine Daten")
        made = list((self.old / "backups").glob("nodusos-v52-*.db"))
        self.assertEqual(len(made), 1)
        self.assertEqual(read_db(made[0]), "meine Daten")
        self.assertFalse((self.base / "Compago.kopie").exists())

    def test_only_once_and_never_over_new_data(self):
        self.assertIsNotNone(legacy.migrate_data(self.base))
        make_db(self.base / "Compago" / "neu.db", "x")
        self.assertIsNone(legacy.migrate_data(self.base))                  # second start: nothing
        self.assertTrue((self.base / "Compago" / "neu.db").exists())

    def test_skipped_without_old_folder_or_with_chosen_db(self):
        self.assertIsNone(legacy.migrate_data(self.base / "leer"))
        with mock.patch.dict(os.environ, {"COMPAGO_DB": str(self.base / "demo.db")}):
            self.assertIsNone(legacy.migrate_data(self.base))
        self.assertFalse((self.base / "Compago").exists())

    def test_leftover_of_an_interrupted_try_is_replaced(self):
        (self.base / "Compago.kopie").mkdir()
        (self.base / "Compago.kopie" / "halb.txt").write_text("x")
        new = legacy.migrate_data(self.base)
        self.assertFalse((new / "halb.txt").exists())


class FakeReg:
    """Just enough of winreg for the Run key."""
    HKEY_CURRENT_USER, KEY_ALL_ACCESS, REG_SZ = 1, 2, 3

    def __init__(self, values):
        self.values = dict(values)

    def OpenKey(self, *args):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def QueryValueEx(self, key, name):
        if name not in self.values:
            raise OSError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, key, name, _reserved, _kind, value):
        self.values[name] = value

    def DeleteValue(self, key, name):
        del self.values[name]


class AutostartMigrationTest(unittest.TestCase):
    def run_with(self, values):
        reg = FakeReg(values)
        env = {k: v for k, v in os.environ.items() if k not in ("COMPAGO_DB", "NODUSOS_DB")}
        if "COMPAGO_DB" in os.environ and os.environ["COMPAGO_DB"] == "demo.db":
            env["COMPAGO_DB"] = "demo.db"
        with mock.patch.object(autostart, "supported", return_value=True), \
                mock.patch.object(autostart, "_winreg", return_value=reg), \
                mock.patch.object(autostart, "command", return_value='"neu.exe"'),                 mock.patch.dict(os.environ, env, clear=True):
            return legacy.migrate_autostart(), reg.values

    def test_moves_the_old_value(self):
        self.assertEqual(self.run_with({"NodusOS": '"alt.exe"', "OneDrive": "x"}),
                         (True, {"Compago": '"neu.exe"', "OneDrive": "x"}))

    def test_off_stays_off_and_current_stays(self):
        self.assertEqual(self.run_with({"OneDrive": "x"}), (False, {"OneDrive": "x"}))
        self.assertEqual(self.run_with({"Compago": '"neu.exe"'}), (False, {"Compago": '"neu.exe"'}))
        self.assertEqual(self.run_with({"Compago": '"verschoben.exe"'}), (True, {"Compago": '"neu.exe"'}))

    def test_demo_run_leaves_autostart_alone(self):
        with mock.patch.dict(os.environ, {"COMPAGO_DB": "demo.db"}):
            self.assertEqual(self.run_with({"NodusOS": '"alt.exe"'}), (False, {"NodusOS": '"alt.exe"'}))

    def test_migrate_never_raises(self):
        with mock.patch.object(legacy, "migrate_data", side_effect=PermissionError("gesperrt")), \
                mock.patch.object(legacy, "migrate_autostart", return_value=False), \
                mock.patch("sys.stderr"):
            self.assertEqual(legacy.migrate(), {"data": None, "autostart": False})


class OldFormatsTest(unittest.TestCase):
    def test_old_links_exports_and_preset(self):
        self.assertEqual(wikilinks.title_from_url("nodus-note:Solar%20Technik"), "Solar Technik")
        self.assertEqual(wikilinks.title_from_url(wikilinks.SCHEME + "A"), "A")
        self.assertIsNone(wikilinks.title_from_url("https://x.de"))
        old = json.dumps({"nodusos_appearance": 1, "preset": "nodus"})
        self.assertEqual(appearance.import_json(old)["preset"], "compago")

    def test_old_template_export(self):
        from compago.storage import template_store
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "t.db"
            name = template_store.import_json(json.dumps({"nodusos_template": 1, "name": "Alt"}), db)
            self.assertEqual(name, "Alt")

    def test_kept_on_purpose(self):
        # changing the entropy would make every stored secret unreadable
        self.assertEqual(secrets.ENTROPY, b"NodusOS secrets v1")
        self.assertGreaterEqual(tuple(map(int, __version__.split("."))), (0, 52, 0))


if __name__ == "__main__":
    unittest.main()
