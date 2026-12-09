"""Suggestions for an empty workspace: programs that are really installed on this PC.

Only known install places are looked at (no search of the whole disk), so it is quick.
A suggestion is (kind, name, path); kind "focus" means "start a focus session of N minutes".
"""

import glob
import os
from compago.i18n import tr

# (name, [patterns below one of the program folders]) – a * covers version numbers
PROGRAMS = {
    "obs": ("OBS Studio", [r"obs-studio\bin\64bit\obs64.exe"]),
    "streamlabs": ("Streamlabs", [r"Streamlabs OBS\Streamlabs OBS.exe", r"Programs\streamlabs-obs\Streamlabs OBS.exe"]),
    "audacity": ("Audacity", [r"Audacity\Audacity.exe"]),
    "resolve": ("DaVinci Resolve", [r"Blackmagic Design\DaVinci Resolve\Resolve.exe"]),
    "premiere": ("Premiere Pro", [r"Adobe\Adobe Premiere Pro*\Adobe Premiere Pro.exe"]),
    "capcut": ("CapCut", [r"CapCut\Apps\CapCut.exe"]),
    "shotcut": ("Shotcut", [r"Shotcut\shotcut.exe"]),
    "photoshop": ("Photoshop", [r"Adobe\Adobe Photoshop*\Photoshop.exe"]),
    "vscode": ("Visual Studio Code", [r"Microsoft VS Code\Code.exe", r"Programs\Microsoft VS Code\Code.exe"]),
    # Phase 40: programs for the non-creator starter workspaces
    "chrome": ("Google Chrome", [r"Google\Chrome\Application\chrome.exe"]),
    "edge": ("Microsoft Edge", [r"Microsoft\Edge\Application\msedge.exe"]),
    "firefox": ("Firefox", [r"Mozilla Firefox\firefox.exe"]),
    "word": ("Word", [r"Microsoft Office\root\Office1*\WINWORD.EXE"]),
    "excel": ("Excel", [r"Microsoft Office\root\Office1*\EXCEL.EXE"]),
    "outlook": ("Outlook", [r"Microsoft Office\root\Office1*\OUTLOOK.EXE"]),
    "thunderbird": ("Thunderbird", [r"Mozilla Thunderbird\thunderbird.exe"]),
    "teams": ("Microsoft Teams", [r"Microsoft\Teams\current\Teams.exe"]),
    "zoom": ("Zoom", [r"Zoom\bin\Zoom.exe"]),
    "obsidian": ("Obsidian", [r"Programs\Obsidian\Obsidian.exe", r"Obsidian\Obsidian.exe"]),
    "notion": ("Notion", [r"Programs\Notion\Notion.exe"]),
}

# workspace name -> what fits. A key matches when it, or its translation, is part of the
# workspace name (case ignored), so the starter workspaces fit in every language.
FITTING = {
    "Aufnahme": ["obs", "streamlabs", "audacity"],
    "Stream": ["obs", "streamlabs"],
    "Schnitt": ["resolve", "premiere", "capcut", "shotcut", "photoshop"],
    "Upload": ["photoshop"],
    "Code": ["vscode"],
    "Recherche": ["chrome", "edge", "firefox", "obsidian"],
    "Lernen": ["obsidian", "notion"],
    "Abgaben": ["word"],
    "Meetings": ["teams", "zoom", "outlook"],
    "Kunden": ["outlook", "thunderbird"],
    "Verwaltung": ["excel", "word"],
    "Akquise": ["chrome", "edge", "firefox", "outlook"],
    "Tagesstart": ["outlook", "thunderbird"],
    "Tiefe Arbeit": ["vscode", "obsidian", "notion"],
}
LINKS = {"Upload": [("YouTube Studio", "https://studio.youtube.com")]}
FOCUS = {"Fokus": 25, "Lernen": 25, "Tiefe Arbeit": 50}


def _fits(key, name):
    return key.lower() in name or tr(key).lower() in name


def program_roots():
    keys = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "ProgramW6432", "APPDATA")
    roots = []
    for key in keys:
        value = os.environ.get(key)
        if value and value not in roots:
            roots.append(value)
    return roots


def find(program, roots=None):
    """Full path of an installed program (newest version first), or None."""
    _, patterns = PROGRAMS[program]
    for root in roots if roots is not None else program_roots():
        for pattern in patterns:
            hits = sorted(glob.glob(os.path.join(root, pattern)), reverse=True)
            if hits:
                return os.path.normpath(hits[0])
    return None


def suggestions(workspace_name, roots=None):
    """[(kind, name, path or minutes)] that fit this workspace and exist on this PC."""
    name = workspace_name.lower()
    out, seen = [], set()
    for key, programs in FITTING.items():
        if _fits(key, name):
            for program in programs:
                path = find(program, roots)
                if path and path not in seen:
                    seen.add(path)
                    out.append(("app", PROGRAMS[program][0], path))
    for key, links in LINKS.items():
        if _fits(key, name):
            out += [("url", title, url) for title, url in links]
    for key, minutes in FOCUS.items():
        if _fits(key, name):
            out.append(("focus", tr("Fokus-Session {n} min", n=minutes), minutes))
    return out
