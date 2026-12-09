"""Phase 41: the package to send contains the program only – no data, no secrets, no dev files."""

import tempfile
import unittest
import zipfile
from pathlib import Path

from tools import make_release


class VersionTest(unittest.TestCase):
    """Phase 45: one version for the Über card, the package name and the git tag."""

    def test_version_parts(self):
        import compago
        self.assertRegex(compago.__version__, r"^0\.\d+\.\d+$")
        self.assertEqual(compago.version_tag(), f"v{compago.__version__}-beta")
        self.assertEqual(compago.version_label(), f"v{compago.__version__} Beta")
        changelog = (Path(make_release.ROOT) / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"| v{compago.__version__} Beta |", changelog)     # every version is listed

    def test_package_named_after_version(self):
        import compago
        with tempfile.TemporaryDirectory() as tmp:
            path = make_release.build(tmp)
            self.assertEqual(path.name, f"Compago-Creator-{compago.version_tag()}.zip")
            readme = zipfile.ZipFile(path).read("Compago/LIESMICH.txt").decode("utf-8")
        self.assertIn(compago.version_label(), readme)


class ReleaseTest(unittest.TestCase):
    def test_only_the_program(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = make_release.build(tmp, "test")
            names = zipfile.ZipFile(path).namelist()
        self.assertIn("Compago/main.py", names)
        self.assertIn("Compago/compago/storage/database.py", names)
        self.assertIn("Compago/Compago starten.bat", names)
        self.assertIn("Compago/compago/features/creator/view.py", names)     # Phase 55: YouTube-Studio is live
        self.assertIn("Compago/compago/features/writing/view.py", names)     # Werkzeuge (not under a /tools/ path)
        for bad in ("/.venv/", "/.git/", "__pycache__", "/tests/", "/tools/", "/docs/"):
            self.assertFalse([n for n in names if bad in n], bad)
        self.assertFalse([n for n in names if n.endswith((".db", ".log", ".pyc"))])

    def test_check_catches_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.zip"
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("Compago/compago.db", "x")
                z.writestr("Compago/compago/__pycache__/a.pyc", "x")
                z.writestr("Compago/main.py", "x")
            self.assertEqual(len(make_release.check(bad)), 2)


if __name__ == "__main__":
    unittest.main()
