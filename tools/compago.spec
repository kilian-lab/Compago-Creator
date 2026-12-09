# PyInstaller recipe (Phase 51): Compago as a folder with Compago.exe – no Python needed.
# Built by tools/make_setup.py; the Setup (tools/installer.iss) then installs this folder.
# -*- mode: python -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
ICON = str(ROOT / "build" / "compago.ico")

# every module of the program (pages are imported inside functions). v0.59.1: the YouTube-Studio
# page (features/creator) is live again since Phase 55 – it was still left out here, so the
# installed app crashed on "YouTube-Studio" (developer: "the full conection with youtube studio doesnt work")
hidden = collect_submodules("compago")

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    datas=[(str(ROOT / "compago" / "data" / "*.json"), "compago/data"),
           (str(ROOT / "compago" / "assets"), "compago/assets")],
    hiddenimports=hidden,
    excludes=["tkinter", "unittest", "pydoc", "PySide6.Qt3DCore",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQuick", "PySide6.QtQml",
              "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts", "PySide6.QtDataVisualization"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Compago", console=False, icon=ICON,
          version=str(ROOT / "build" / "version_info.txt"))
coll = COLLECT(exe, a.binaries, a.datas, name="Compago")
