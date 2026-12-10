"""Phase 62: hand recordings to the editing program (Sam: "and video cutting services")."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.integrations import editors                           # noqa: E402
from compago.storage import settings_store                          # noqa: E402
from compago.system import desktop                                  # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class EditorsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.db = base / "e.db"
        self.roots = {"pf": str(base / "pf"), "pf86": str(base / "pf86"), "local": str(base / "local"), "appdata": ""}
        for rel in (r"pf\Blackmagic Design\DaVinci Resolve\Resolve.exe", r"pf\Shotcut\shotcut.exe",
                    r"pf\VEGAS\VEGAS Pro 20.0\vegas200.exe", r"pf\VEGAS\VEGAS Pro 21.0\vegas210.exe",
                    r"local\CapCut\Apps\CapCut.exe"):
            exe = base / rel
            exe.parent.mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b"MZ")
        self.video = base / "clip.mkv"
        self.video.write_bytes(b"x")

    def tearDown(self):
        self._tmp.cleanup()

    def test_finds_installed_editors_newest_version(self):
        found = {e.id: exe for e, exe in editors.installed(self.roots)}
        self.assertEqual(list(found), ["resolve", "capcut", "vegas", "shotcut"])
        self.assertTrue(found["vegas"].endswith("vegas210.exe"))
        self.assertEqual(editors.installed({"pf": str(Path(self._tmp.name) / "nothing"), "pf86": "", "local": "",
                                            "appdata": ""}), [])

    def test_hand_over_depends_on_the_editor(self):
        calls = []
        self.assertEqual(editors.open_in(self.video, self.db, calls.append, self.roots), "DaVinci Resolve")
        self.assertEqual(len(calls), 2)                          # Resolve ignores files: start it + Explorer
        self.assertTrue(calls[0][0].endswith("Resolve.exe"))
        self.assertEqual(calls[1], desktop.reveal_command(self.video))
        calls.clear()
        editors.choose("shotcut", self.db)
        self.assertEqual(editors.open_in(self.video, self.db, calls.append, self.roots), "Shotcut")
        self.assertEqual(calls, [[calls[0][0], str(self.video)]])  # Shotcut opens the file itself

    def test_custom_program_and_nothing_installed(self):
        none = {"pf": "", "pf86": "", "local": "", "appdata": ""}
        self.assertIsNone(editors.open_in(self.video, self.db, lambda c: None, none))
        with self.assertRaises(ValueError):
            editors.set_custom(str(self.video), self.db)          # not a program
        exe = Path(self._tmp.name) / "MyCutter.exe"
        exe.write_bytes(b"MZ")
        exe.chmod(0o755)                                          # Linux/macOS: a program is executable
        editors.set_custom(str(exe), self.db)
        self.assertEqual(editors.chosen(self.db, none)[:2], ("custom", "MyCutter"))
        exe.unlink()                                              # uninstalled later: falls back quietly
        self.assertIsNone(editors.chosen(self.db, none))

    def test_integrations_card(self):
        from compago.features.integrations.editor_card import EditorCard
        card = EditorCard(self.db, roots=self.roots)
        self.assertEqual([card.box.itemText(i) for i in range(card.box.count())],
                         ["DaVinci Resolve", "CapCut", "VEGAS Pro", "Shotcut"])
        card.box.setCurrentIndex(3)
        card._chosen()
        self.assertEqual(editors.chosen(self.db, self.roots)[0], "shotcut")
        self.assertIn("Shotcut", card.status.text())
        self.assertFalse(card.pick_program(str(self.video)))
        empty = EditorCard(self.db, roots={"pf": "", "pf86": "", "local": "", "appdata": ""})
        self.assertIn("DaVinci Resolve", empty.status.text())    # suggests free ones

    def test_obs_card_cuts_the_last_recording(self):
        from compago.ui.home import obs_card
        card = obs_card.ObsCard()
        card.load(self.db)
        self.assertFalse(card.last_row.isVisibleTo(card))
        card._recorded(str(self.video))
        card._show()
        self.assertTrue(card.last_row.isVisibleTo(card))
        self.assertIn("clip.mkv", card.last_label.text())
        calls = []
        original = editors._roots
        editors._roots = lambda: self.roots
        try:
            self.assertEqual(card.cut_last(calls.append), "DaVinci Resolve")
        finally:
            editors._roots = original
        self.assertEqual(calls[-1], desktop.reveal_command(self.video))
        self.assertEqual(settings_store.get(obs_card.LAST_KEY, None, self.db), str(self.video))
        card.close()


if __name__ == "__main__":
    unittest.main()
