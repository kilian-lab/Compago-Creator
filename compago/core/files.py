"""File rules without Qt: categories by extension, folder listings, search, duplicates.

Compago never deletes or moves your files. It lists them, opens them, copies them on
export, and remembers the ones you add to the collection (path + notes about them).
"""

import hashlib
import os
from collections import defaultdict
from datetime import datetime
from pathlib import Path

CATEGORIES = {                    # Phase 55: creator media first (the order of the Mediathek list)
    "Videos": {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".mts", ".m2ts", ".mxf", ".braw", ".r3d"},
    "Bilder": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".psd", ".svg",
               ".raw", ".cr2", ".cr3", ".nef", ".arw", ".dng", ".afphoto", ".xcf", ".kra", ".ai"},
    "Audio": {".mp3", ".wav", ".flac", ".aac", ".ogg", ".m4a", ".aiff", ".aif", ".opus"},
    "Projekte": {".drp", ".prproj", ".aep", ".blend", ".kdenlive", ".veg", ".fcpxml", ".mlt", ".osp", ".tscproj",
                 ".camproj", ".wfp", ".psb"},
    "Untertitel": {".srt", ".vtt", ".ass", ".ssa", ".sbv"},
    "Dokumente": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".xls", ".xlsx", ".csv",
                  ".ppt", ".pptx"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".c", ".cpp", ".cs", ".java", ".sh",
             ".ps1", ".bat", ".yml", ".yaml", ".toml", ".ini"},
    "Archive": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Programme": {".exe", ".msi", ".lnk"},
}
MEDIA = ("Videos", "Bilder", "Audio", "Projekte", "Untertitel")
CATEGORY_NAMES = list(CATEGORIES) + ["Sonstiges"]
TEXT_PREVIEW = {".txt", ".md", ".py", ".json", ".csv", ".log", ".ini", ".yml", ".yaml", ".toml",
                ".html", ".css", ".js", ".ps1", ".bat", ".sh"}
IMAGE_PREVIEW = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}
SEARCH_LIMIT = 300
WALK_LIMIT = 20000


def category(path):
    ext = Path(path).suffix.lower()
    for name, exts in CATEGORIES.items():
        if ext in exts:
            return name
    return "Sonstiges"


def human_size(size):
    if size is None:
        return "–"
    for unit, factor in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if size >= factor:
            return f"{size / factor:.1f} {unit}".replace(".", ",")
    return f"{size} B"


def entry(path):
    """Metadata of one path, or None if it is gone."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return None
    is_dir = p.is_dir()
    return {"path": str(p), "name": p.name or str(p), "is_dir": is_dir,
            "size": None if is_dir else st.st_size,
            "modified": datetime.fromtimestamp(st.st_mtime),
            "category": "Ordner" if is_dir else category(p)}


def list_folder(folder, show_hidden=False):
    """Folders first, then files, both A–Z. Unreadable entries are skipped."""
    out = []
    try:
        with os.scandir(folder) as it:
            for e in it:
                if not show_hidden and (e.name.startswith(".") or e.name.lower() in ("desktop.ini", "thumbs.db")):
                    continue
                item = entry(e.path)
                if item:
                    out.append(item)
    except OSError:
        return []
    out.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return out


def search(folder, query, limit=SEARCH_LIMIT):
    """Files and folders under `folder` whose name contains all words of `query`."""
    words = [w for w in query.lower().split() if w]
    if not words:
        return []
    out, seen = [], 0
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__")]
        for name in dirs + files:
            seen += 1
            if all(w in name.lower() for w in words):
                item = entry(os.path.join(root, name))
                if item:
                    out.append(item)
                    if len(out) >= limit:
                        return out
        if seen > WALK_LIMIT:
            break
    return out


def breadcrumbs(folder):
    """['C:\\', 'C:\\Users', 'C:\\Users\\User'] for clickable path parts."""
    p = Path(folder)
    parts = list(reversed([p] + list(p.parents)))
    return [str(x) for x in parts]


def file_hash(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def duplicates(paths):
    """Groups of identical files (same size, then same SHA-256). Missing files are skipped."""
    by_size = defaultdict(list)
    for path in paths:
        try:
            by_size[os.path.getsize(path)].append(path)
        except OSError:
            continue
    groups = []
    for size, same in by_size.items():
        if len(same) < 2:
            continue
        by_hash = defaultdict(list)
        for path in same:
            try:
                by_hash[file_hash(path)].append(path)
            except OSError:
                continue
        groups += [sorted(g) for g in by_hash.values() if len(g) > 1]
    return groups


def usage(entries):
    """{category: (count, bytes)} for a list of entries (files only)."""
    out = {}
    for e in entries:
        if e.get("is_dir") or e.get("size") is None:
            continue
        count, size = out.get(e["category"], (0, 0))
        out[e["category"]] = (count + 1, size + e["size"])
    return dict(sorted(out.items(), key=lambda kv: -kv[1][1]))


def unique_target(folder, name):
    """A path in `folder` that doesn't exist yet: 'clip.mp4', 'clip (2).mp4' …"""
    target = Path(folder) / name
    n = 2
    while target.exists():
        target = Path(folder) / f"{Path(name).stem} ({n}){Path(name).suffix}"
        n += 1
    return target


def read_text_preview(path, max_chars=4000):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read(max_chars)
    except OSError:
        return None
