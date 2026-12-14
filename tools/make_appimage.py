"""v0.65: build the Linux download – one AppImage file, no Python and no installing needed.

    python tools/make_appimage.py [--appimagetool PATH]
        -> dist/Compago-Creator-x86_64.AppImage
        -> dist/latest-linux.json (what the app's updater reads on Linux)

Steps:
  1. PyInstaller packs main.py + the compago package + Python + Qt into build/pyi-linux/Compago/
  2. that folder becomes an AppDir (usr/bin/, AppRun, compago.desktop, the Compago mark as icon)
  3. appimagetool turns the AppDir into one AppImage file

Runs on Linux (normally in GitHub Actions, see .github/workflows/linux.yml). Build on the oldest
system that should run it: PySide6 6.12 needs glibc 2.34 (Ubuntu 22.04, Debian 12, Fedora 35 …).
Needs: PyInstaller (`pip install pyinstaller`) and appimagetool
(https://github.com/AppImage/appimagetool/releases). Nothing of your data goes in: it lives in
~/.local/share/Compago, not in this folder.
"""

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from compago import APP_NAME, __version__, version_label, version_tag  # noqa: E402

BUILD = ROOT / "build"
DIST = ROOT / "dist"
ARCH = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "aarch64", "arm64": "aarch64"}.get(
    platform.machine().lower(), platform.machine())
FEED_NAME = "latest-linux.json"

APPRUN = """#!/bin/sh
# AppImage entry point: start the packed Compago that lies next to this script.
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/Compago" "$@"
"""


def desktop_entry():
    """The freedesktop entry: name and icon in menus and the taskbar (StartupWMClass + the
    desktop file name set in main.py make the window show the Compago mark, Wayland too)."""
    return ("[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={APP_NAME}\n"
            "GenericName=Creator Dashboard\n"
            "Comment=Desktop dashboard for content creators and their PC\n"
            "Exec=Compago %U\n"
            "Icon=compago\n"
            "Terminal=false\n"
            "Categories=AudioVideo;Utility;\n"
            "StartupWMClass=Compago\n"
            f"X-AppImage-Version={__version__}\n")


def appimage_name():
    return f"Compago-Creator-{ARCH}.AppImage"          # v0.67.9: same name for every version (stable link)


def make_icon(path, size=256):
    """The Compago mark as PNG (as in tools/make_setup.py, there as .ico)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication.instance() or QGuiApplication([])     # noqa: F841 – Qt needs one
    from compago.ui.brand import mark_pixmap
    if not mark_pixmap(size, ratio=1.0).toImage().scaled(size, size).save(str(path), "PNG"):
        raise RuntimeError(f"Icon konnte nicht gespeichert werden: {path}")


def pack():
    """Step 1: PyInstaller -> build/pyi-linux/Compago/"""
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--distpath", str(BUILD / "pyi-linux"), "--workpath", str(BUILD / "work-linux"),
                    str(ROOT / "tools" / "compago-linux.spec")], check=True, cwd=ROOT)
    packed = BUILD / "pyi-linux" / "Compago"
    leaked = [p for p in packed.rglob("*") if p.suffix.lower() in (".db", ".log", ".env")]
    if leaked:
        raise RuntimeError("Nicht zum Programm gehoerend: " + ", ".join(map(str, leaked[:5])))
    return packed


def make_appdir(packed, appdir=None):
    """Step 2: the AppDir layout appimagetool expects."""
    appdir = Path(appdir or BUILD / "Compago.AppDir")
    if appdir.exists():
        shutil.rmtree(appdir)
    shutil.copytree(packed, appdir / "usr" / "bin", symlinks=True)
    (appdir / "AppRun").write_text(APPRUN, encoding="utf-8")
    (appdir / "AppRun").chmod(0o755)
    (appdir / "compago.desktop").write_text(desktop_entry(), encoding="utf-8")
    icons = appdir / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icons.mkdir(parents=True)
    make_icon(icons / "compago.png")
    shutil.copy(icons / "compago.png", appdir / "compago.png")
    (appdir / ".DirIcon").symlink_to("compago.png")
    apps = appdir / "usr" / "share" / "applications"
    apps.mkdir(parents=True)
    shutil.copy(appdir / "compago.desktop", apps / "compago.desktop")
    return appdir


def find_appimagetool(given=None):
    for candidate in (given, os.environ.get("APPIMAGETOOL"), shutil.which("appimagetool"),
                      shutil.which("appimagetool-x86_64.AppImage")):
        if candidate and Path(candidate).exists():
            return str(candidate)
    return None


def make_appimage(appdir, tool):
    """Step 3: appimagetool. --appimage-extract-and-run: works without FUSE (CI, containers)."""
    DIST.mkdir(exist_ok=True)
    out = DIST / appimage_name()
    out.unlink(missing_ok=True)
    env = dict(os.environ, ARCH=ARCH)
    command = [tool, "--appimage-extract-and-run"] if tool.endswith(".AppImage") else [tool]
    subprocess.run(command + ["--no-appstream", str(appdir), str(out)], check=True, env=env, cwd=ROOT)
    out.chmod(0o755)
    return out


def write_feed(appimage, out=None, notes=None):
    """latest-linux.json next to the AppImage – what the Linux app's updater reads
    (compago.UPDATE_FEED_LINUX). Same fields as latest.json for Windows."""
    from make_setup import changelog_line
    from release_notes import feed_fields                    # v0.67.7: notes in all seven languages
    fields = feed_fields(fallback=changelog_line())
    if notes is not None:
        fields["notes"] = notes
    digest = hashlib.sha256(Path(appimage).read_bytes()).hexdigest()
    feed = {"version": __version__, "label": version_label(), "file": Path(appimage).name, "sha256": digest,
            "size": Path(appimage).stat().st_size, **fields}
    path = Path(out or Path(appimage).parent) / FEED_NAME
    path.write_text(json.dumps(feed, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--appimagetool", help="path to appimagetool (else $APPIMAGETOOL or PATH)")
    args = parser.parse_args(argv)
    if not sys.platform.startswith("linux"):
        raise SystemExit("Die AppImage wird unter Linux gebaut (z. B. GitHub Actions, WSL2).")
    tool = find_appimagetool(args.appimagetool)
    if not tool:
        raise SystemExit("appimagetool nicht gefunden: https://github.com/AppImage/appimagetool/releases")
    appdir = make_appdir(pack())
    appimage = make_appimage(appdir, tool)
    print(f"{appimage}  ({appimage.stat().st_size / 1e6:.1f} MB)")
    print(write_feed(appimage))


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "tools"))
    main()
