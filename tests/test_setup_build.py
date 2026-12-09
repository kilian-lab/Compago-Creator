"""Phase 51: pieces of the Setup build that do not need PyInstaller or Inno Setup."""

import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

from compago.system import app_path, autostart
from tools import make_setup

ROOT = Path(__file__).resolve().parents[1]


class SetupBuildTest(unittest.TestCase):
    def test_ico_header_and_entries(self):
        data = make_setup.ico_bytes([(16, b"a" * 10), (256, b"b" * 20)])
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 1, 2))
        w, h, *_rest, size, offset = struct.unpack("<BBBBHHII", data[22:38])
        self.assertEqual((w, h, size, offset), (0, 0, 20, 6 + 32 + 10))     # 256 px is written as 0
        self.assertEqual(data[offset:offset + 20], b"b" * 20)

    def test_start_command_from_source_and_installed(self):
        cmd = app_path.start_command()
        self.assertTrue(cmd[-1].endswith("main.py"))
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", r"C:\Programs\Compago\Compago.exe"):
            self.assertEqual(app_path.start_command(), [r"C:\Programs\Compago\Compago.exe"])
            self.assertEqual(autostart.command(), r'"C:\Programs\Compago\Compago.exe"')

    def test_installer_recipe(self):
        iss = (ROOT / "tools" / "installer.iss").read_text(encoding="utf-8")
        self.assertIn("PrivilegesRequired=lowest", iss)                    # no admin rights
        self.assertIn("AppId={{8E6B5F2A", iss)                              # updates in place
        self.assertNotIn("{userappdata}", iss)                              # never touches the user's data
        self.assertIn("ExpandConstant('{app}')", iss)                    # removes only its own autostart
        self.assertNotIn("reg.exe", iss)
        spec = (ROOT / "tools" / "compago.spec").read_text(encoding="utf-8")
        self.assertNotIn("compago.features.creator", spec)                  # v0.59.1: YouTube-Studio ships

    def test_every_page_module_goes_into_the_setup(self):
        """v0.59.1: each page the rail can open must be importable in the packed app (not excluded)."""
        import ast
        spec = (ROOT / "tools" / "compago.spec").read_text(encoding="utf-8")
        excluded = ast.literal_eval(spec.split("excludes=")[1].split("]")[0] + "]")
        tree = ast.parse((ROOT / "compago" / "features" / "__init__.py").read_text(encoding="utf-8"))
        pages = {"compago.features." + n.module for n in ast.walk(tree)
                 if isinstance(n, ast.ImportFrom) and n.level == 1 and n.module}
        self.assertIn("compago.features.creator.view", pages)
        for page in pages:
            self.assertFalse(any(page == e or page.startswith(e + ".") for e in excluded), page)


if __name__ == "__main__":
    unittest.main()
