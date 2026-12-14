"""Phase 51: build the Setup – Compago installs like a browser, no Python needed.

    python tools/make_setup.py      -> dist/Compago-Creator-Setup.exe (v0.67.9: same name for every version)

Steps:
  1. the Compago mark as Compago.ico and a version resource (build/)
  2. PyInstaller packs main.py + the compago package + Python + Qt into build/pyi/Compago/
  3. Inno Setup (ISCC.exe) turns that folder into one Setup.exe (tools/installer.iss)

Needs (free): PyInstaller in the .venv (`pip install pyinstaller`) and Inno Setup 6.
Nothing of your data goes in: it lives in %APPDATA%\\Compago, not in this folder (since
v0.59.1 the YouTube-Studio page is packed too). The zip from tools/make_release.py stays as the
"from source" alternative.
"""

import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from compago import __version__, version_label  # noqa: E402

BUILD = ROOT / "build"
ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)


def ico_bytes(pngs):
    """An .ico file from (size, png bytes) pairs (PNG entries, allowed since Windows Vista)."""
    header = struct.pack("<HHH", 0, 1, len(pngs))
    entries, data = b"", b""
    offset = 6 + 16 * len(pngs)
    for size, png in pngs:
        s = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    return header + entries + data


def make_icon(path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([])     # noqa: F841 – Qt needs one
    from compago.ui.brand import mark_pixmap
    pngs = []
    for size in ICO_SIZES:
        raw = QByteArray()
        buf = QBuffer(raw)
        buf.open(QIODevice.WriteOnly)
        mark_pixmap(size, ratio=1.0).toImage().scaled(size, size).save(buf, "PNG")
        pngs.append((size, bytes(raw)))
    path.write_bytes(ico_bytes(pngs))


def version_info(path):
    nums = tuple(int(x) for x in __version__.split(".")) + (0,)
    path.write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040704b0', [
      StringStruct('FileDescription', 'Compago'), StringStruct('ProductName', 'Compago'),
      StringStruct('FileVersion', '{__version__}'), StringStruct('ProductVersion', '{version_label()}'),
      StringStruct('OriginalFilename', 'Compago.exe')])]),
        VarFileInfo([VarStruct('Translation', [1031, 1200])])])
""", encoding="utf-8")


def find_iscc():
    found = shutil.which("ISCC")
    if found:
        return found
    for base in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles(x86)", ""),
                 os.environ.get("ProgramFiles", "")):
        for sub in ("Programs/Inno Setup 6", "Inno Setup 6"):
            candidate = Path(base) / sub / "ISCC.exe"
            if base and candidate.exists():
                return str(candidate)
    return None


def build():
    BUILD.mkdir(exist_ok=True)
    icon = BUILD / "compago.ico"
    make_icon(icon)
    version_info(BUILD / "version_info.txt")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(BUILD / "pyi"), "--workpath", str(BUILD / "work"),
                    str(ROOT / "tools" / "compago.spec")], check=True, cwd=ROOT)
    packed = BUILD / "pyi" / "Compago"
    leaked = [p for p in packed.rglob("*") if p.suffix.lower() in (".db", ".log", ".env")]
    if leaked:
        raise RuntimeError("Nicht zum Programm gehoerend: " + ", ".join(map(str, leaked[:5])))
    iscc = find_iscc()
    if not iscc:
        raise SystemExit("Inno Setup 6 (ISCC.exe) nicht gefunden – das gepackte Programm liegt in " + str(packed))
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    subprocess.run([iscc, f"/DAppVersion={__version__}", f"/DAppLabel={version_label()}",
                    f"/DSourceDir={packed}", f"/DOutputDir={out}", f"/DIconFile={icon}",
                    str(ROOT / "tools" / "installer.iss")], check=True, cwd=ROOT)
    return out / SETUP_NAME


SETUP_NAME = "Compago-Creator-Setup.exe"     # v0.67.9: a stable download link (releases/latest/download/…)


def changelog_line(version=__version__):
    """The CHANGELOG text of one version (shown in the update note)."""
    text = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    found = re.search(rf"^\| v{re.escape(version)} [^|]*\|[^|]*\| (.*?) \|$", text, re.M)
    return found.group(1) if found else ""


def write_feed(setup, out=None):
    """Phase 59: latest.json next to the Setup – what the app's updater reads. Upload both files
    to the same folder of the update server (the address in compago.UPDATE_FEED)."""
    digest = hashlib.sha256(setup.read_bytes()).hexdigest()
    from release_notes import feed_fields                    # v0.67.7: notes in all seven languages
    feed = {"version": __version__, "label": version_label(), "file": setup.name, "sha256": digest,
            "size": setup.stat().st_size, **feed_fields(fallback=changelog_line())}
    path = (out or setup.parent) / "latest.json"
    path.write_text(json.dumps(feed, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    setup = build()
    print(f"{setup}  ({setup.stat().st_size / 1e6:.1f} MB)")
    print(write_feed(setup))
