"""Video editing programs (Phase 62, 08.12.2026 – the developer: "and video cutting services").

Compago does not cut videos itself. It finds the editors installed on this PC and hands a
recording over: DaVinci Resolve, Premiere Pro, CapCut, Filmora, VEGAS Pro, Shotcut, Kdenlive,
HitFilm, Lightworks – or any program the creator picks. Some editors open a file given on the
command line (Shotcut, Kdenlive, VEGAS, Filmora); the others ignore it, so for them Compago starts
the editor and shows the file selected in Explorer, ready to drag into the timeline.
Only reads the disk; nothing is installed or changed. No Qt here.
"""

import glob
import os
import subprocess
import sys
from pathlib import Path

from ..storage import settings_store

CHOSEN_KEY = "editor_chosen"            # id of the editor to use
CUSTOM_KEY = "editor_custom"            # path of a program picked by hand
VIDEO = (".mp4", ".mkv", ".mov", ".avi", ".flv", ".webm", ".m4v", ".ts")


class Editor:
    def __init__(self, id, name, patterns, takes_file):       # noqa: A002
        self.id, self.name, self.patterns, self.takes_file = id, name, patterns, takes_file


def _roots():
    env = os.environ
    return {"pf": env.get("ProgramFiles", r"C:\Program Files"),
            "pf86": env.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
            "local": env.get("LOCALAPPDATA", ""), "appdata": env.get("APPDATA", "")}


EDITORS = [
    Editor("resolve", "DaVinci Resolve", [r"{pf}\Blackmagic Design\DaVinci Resolve\Resolve.exe"], False),
    Editor("premiere", "Adobe Premiere Pro", [r"{pf}\Adobe\Adobe Premiere Pro*\Adobe Premiere Pro.exe"], False),
    Editor("capcut", "CapCut", [r"{local}\CapCut\Apps\CapCut.exe", r"{pf}\CapCut\Apps\CapCut.exe"], False),
    Editor("filmora", "Wondershare Filmora", [r"{pf}\Wondershare\Wondershare Filmora*\Wondershare Filmora*.exe",
                                              r"{pf}\Wondershare\Filmora*\Filmora*.exe"], True),
    Editor("vegas", "VEGAS Pro", [r"{pf}\VEGAS\VEGAS Pro*\vegas*.exe"], True),
    Editor("shotcut", "Shotcut", [r"{pf}\Shotcut\shotcut.exe"], True),
    Editor("kdenlive", "Kdenlive", [r"{pf}\kdenlive\bin\kdenlive.exe"], True),
    Editor("hitfilm", "HitFilm", [r"{pf}\FXHOME\HitFilm*\HitFilm*.exe"], False),
    Editor("lightworks", "Lightworks", [r"{pf}\Lightworks\lightworks.exe"], False),
]


def _find(editor, roots):
    for pattern in editor.patterns:
        if "{local}" in pattern and not roots["local"]:
            continue
        hits = sorted(glob.glob(pattern.format(**roots)), reverse=True)     # newest version first
        hits = [h for h in hits if os.path.isfile(h)]
        if hits:
            return hits[0]
    return None


def installed(roots=None):
    """[(editor, exe path)] of the editors found on this PC, in the order above."""
    roots = roots or _roots()
    out = []
    for editor in EDITORS:
        exe = _find(editor, roots)
        if exe:
            out.append((editor, exe))
    return out


def custom(db_path=None):
    path = settings_store.get(CUSTOM_KEY, "", db_path) or ""
    return path if path and os.path.isfile(path) else ""


def set_custom(path, db_path=None):
    path = (path or "").strip()
    if path and (not os.path.isfile(path) or not path.lower().endswith(".exe")):
        raise ValueError("not a program")
    settings_store.set(CUSTOM_KEY, path, db_path)
    if path:
        settings_store.set(CHOSEN_KEY, "custom", db_path)


def choices(db_path=None, roots=None):
    """[(id, name, exe, takes_file)] – the found editors and the hand-picked program."""
    out = [(e.id, e.name, exe, e.takes_file) for e, exe in installed(roots)]
    path = custom(db_path)
    if path:
        out.append(("custom", Path(path).stem, path, True))
    return out


def chosen(db_path=None, roots=None):
    """The editor to use: the one picked, else the first found. None when there is none."""
    options = choices(db_path, roots)
    wanted = settings_store.get(CHOSEN_KEY, None, db_path)
    return next((c for c in options if c[0] == wanted), options[0] if options else None)


def choose(editor_id, db_path=None):
    settings_store.set(CHOSEN_KEY, editor_id, db_path)


def commands(choice, video):
    """The commands that hand `video` to the editor: [[editor, file?], [explorer /select, file]?]."""
    _, _, exe, takes_file = choice
    if takes_file:
        return [[exe, str(video)]]
    return [[exe], ["explorer", f"/select,{video}"]]


def open_in(video, db_path=None, launcher=None, roots=None):
    """Hand the video over. Returns the editor's name, or None if no editor is there."""
    choice = chosen(db_path, roots)
    if choice is None:
        return None
    launcher = launcher or _launch
    for command in commands(choice, video):
        launcher(command)
    return choice[1]


def _launch(command):
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(command, creationflags=flags if sys.platform == "win32" else 0,    # noqa: S603
                     close_fds=True)


def show_in_folder(path, launcher=None):
    """Explorer with the file selected."""
    if path:
        (launcher or _launch)(["explorer", f"/select,{path}"])


def is_video(path):
    return str(path).lower().endswith(VIDEO)


__all__ = ["EDITORS", "installed", "choices", "chosen", "choose", "custom", "set_custom", "commands", "open_in", "show_in_folder",
           "is_video"]
