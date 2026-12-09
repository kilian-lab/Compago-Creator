"""Phase 41: build a clean Compago package to send to someone else.

    python tools/make_release.py            -> dist/Compago-Creator-v0.45.0-beta.zip (version from compago/__init__.py)

Only the program goes in: main.py, the `compago` package, requirements.txt and a short
start guide. Never in it: your data (it lives in %APPDATA%\\Compago, not in this folder),
.venv, .git, __pycache__, tests, tools, docs, and any file that
looks like data or a secret (*.db, *.log, .env, …). The zip is checked again at the end;
if something that does not belong to the program slipped in, the build fails.
"""

import fnmatch
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from compago import version_label, version_tag  # noqa: E402
INCLUDE = ["main.py", "requirements.txt", "compago"]
SKIP_DIRS = {"__pycache__", ".git", ".venv", "venv", "dist"}           # Phase 55: creator ships again (YouTube-Studio)
SKIP_FILES = ["*.pyc", "*.pyo", "*.db", "*.db-*", "*.sqlite*", "*.log", "*.bak", ".env", "*.env", "*.key",
              "*.pem", "secrets*", "token*", "*.tmp", ".DS_Store", "Thumbs.db", "desktop.ini"]
TOP = "Compago"

START = """Compago {version}
=====================

So startest du Compago (Windows, Python 3.12 oder neuer):

1. Doppelklick auf "Compago starten.bat".
   Beim ersten Mal richtet es Python-Pakete ein (einmalig, braucht Internet).
2. Danach fuehrt dich die Einrichtung durch den Start (Name, Sprache, was du machst).

Deine Daten liegen nur bei dir: %APPDATA%\\Compago
In diesem Ordner hier steht nur das Programm. Du kannst ihn jederzeit weitergeben.
"""

STARTER = """@echo off
cd /d "%~dp0"
if not exist ".venv\\Scripts\\pythonw.exe" (
    echo Compago wird eingerichtet ...
    py -3 -m venv .venv || python -m venv .venv
    ".venv\\Scripts\\python.exe" -m pip install --upgrade pip
    ".venv\\Scripts\\python.exe" -m pip install -r requirements.txt
)
start "" ".venv\\Scripts\\pythonw.exe" main.py
"""


def skipped(path):
    rel = path.relative_to(ROOT)
    if any(part in SKIP_DIRS for part in rel.parts[:-1]):
        return True
    return any(fnmatch.fnmatch(rel.name.lower(), p.lower()) for p in SKIP_FILES)


def program_files():
    for name in INCLUDE:
        path = ROOT / name
        if path.is_file():
            yield path
        else:
            for f in sorted(path.rglob("*")):
                if f.is_file() and not skipped(f):
                    yield f


def check(zip_path):
    """Everything in the zip must be program text; returns the problems found."""
    problems = []
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            parts = name.split("/")
            if any(p in SKIP_DIRS for p in parts[:-1]) or any(
                    fnmatch.fnmatch(parts[-1].lower(), p.lower()) for p in SKIP_FILES):
                problems.append(name)
    return problems


def build(out_dir=None, stamp=None):
    out_dir = Path(out_dir or ROOT / "dist")
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"Compago-Creator-{stamp or version_tag()}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for f in program_files():
            z.write(f, f"{TOP}/{f.relative_to(ROOT).as_posix()}")
        z.writestr(f"{TOP}/LIESMICH.txt", START.replace("{version}", version_label()))
        z.writestr(f"{TOP}/Compago starten.bat", STARTER.replace("\n", "\r\n"))
    problems = check(target)
    if problems:
        target.unlink()
        raise RuntimeError("Nicht zum Programm gehoerende Dateien im Paket: " + ", ".join(problems))
    return target


if __name__ == "__main__":
    path = build(*sys.argv[1:2])
    with zipfile.ZipFile(path) as z:
        count = len(z.namelist())
    print(f"{path}  ({count} Dateien, {path.stat().st_size / 1e6:.1f} MB)")
