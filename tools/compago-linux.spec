# PyInstaller recipe for Linux (v0.65): Compago as a folder with the program "Compago" – no Python
# needed. Built by tools/make_appimage.py, which then wraps the folder into one AppImage file.
# The Windows recipe is tools/compago.spec (icon and version resource are Windows-only).
# -*- mode: python -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent

hidden = collect_submodules("compago")
# keyring finds its back ends (Secret Service = GNOME Keyring / KWallet) through package metadata
hidden += collect_submodules("keyring.backends")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "compago" / "data" / "*.json"), "compago/data"),
           (str(ROOT / "compago" / "assets"), "compago/assets")] + copy_metadata("keyring"),
    hiddenimports=hidden,
    excludes=["tkinter", "unittest", "pydoc", "PySide6.Qt3DCore",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQuick", "PySide6.QtQml",
              "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Compago", console=False, strip=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Compago")
