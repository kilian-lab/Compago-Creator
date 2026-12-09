"""Notes: Markdown text in folders, tied into projects, tags and [[wikilinks]].

- Titles are unique (ignoring case), so [[Titel]] always means exactly one note.
  `add_note` makes a taken title unique ("Idee 2").
- Saving a body re-reads its [[links]] and stores them as 'wikilink' links. A link to a
  note that doesn't exist yet becomes real as soon as that note is created.
- Renaming a note also updates [[Alt]] → [[Neu]] in every other note.
- Folders are paths like 'Projekte/Solar'. Empty folders are kept in `note_folders`.
"""

import re
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

from ..core import wikilinks
from . import activity_store, events, undo
from .database import connect, now
from .entities import NOTE, forget, update_row
from .link_store import replace_wikilinks

FIELDS = ("title", "body", "folder", "pinned", "favorite", "archived", "project_id")
_SELECT = """
    SELECT n.*, p.name AS project_name
    FROM notes n LEFT JOIN projects p ON p.id = n.project_id
"""


# --- helpers ---------------------------------------------------------------------------
def clean_folder(path):
    """' /Projekte//Solar/ ' -> 'Projekte/Solar'. No '..' or '.' parts."""
    parts = [p.strip() for p in str(path or "").replace("\\", "/").split("/")]
    parts = [p for p in parts if p and p not in (".", "..")]
    return "/".join(parts)


def _clean_title(title):
    title = " ".join((title or "").split())
    title = re.sub(r"[\[\]|#]", "", title).strip()      # would break [[links]]
    if not title:
        raise ValueError("A note needs a title")
    return title


def _row(r):
    d = dict(r)
    for key in ("pinned", "favorite", "archived"):
        d[key] = bool(d[key])
    return d


def _title_taken(conn, title, except_id=None):
    row = conn.execute("SELECT id FROM notes WHERE title = ? COLLATE NOCASE AND id IS NOT ?",
                       (title, except_id)).fetchone()
    return row is not None


def _unique_title(conn, title, except_id=None):
    if not _title_taken(conn, title, except_id):
        return title
    n = 2
    while _title_taken(conn, f"{title} {n}", except_id):
        n += 1
    return f"{title} {n}"


def _sync_links(conn, note_id, body):
    ids = []
    for title in wikilinks.find_titles(body):
        row = conn.execute("SELECT id FROM notes WHERE title = ? COLLATE NOCASE", (title,)).fetchone()
        if row:
            ids.append(row[0])
    replace_wikilinks(conn, note_id, ids)


def _resync_mentions(conn, title):
    """Notes that mention [[title]] may have gained (or lost) a target."""
    for r in conn.execute("SELECT id, body FROM notes WHERE body LIKE ?",
                          (f"%[[%{title}%",)).fetchall():
        _sync_links(conn, r["id"], r["body"])


def _clean(fields):
    out = dict(fields)
    if "title" in out:
        out["title"] = _clean_title(out["title"])
    if "folder" in out:
        out["folder"] = clean_folder(out["folder"])
    if "body" in out:
        out["body"] = out["body"] or ""
    for key in ("pinned", "favorite", "archived"):
        if key in out:
            out[key] = 1 if out[key] else 0
    if "project_id" in out and out["project_id"] in ("", 0):
        out["project_id"] = None
    return out


# --- notes -----------------------------------------------------------------------------
def add_note(title, body="", db_path=None, folder="", project_id=None):
    data = _clean({"title": title, "body": body, "folder": folder, "project_id": project_id})
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        data["title"] = _unique_title(conn, data["title"])
        if data["folder"]:
            _ensure_folder(conn, data["folder"])
        cur = conn.execute(
            "INSERT INTO notes (title, body, folder, project_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (data["title"], data["body"], data["folder"], data["project_id"], stamp, stamp))
        note_id = cur.lastrowid
        _sync_links(conn, note_id, data["body"])
        _resync_mentions(conn, data["title"])
        activity_store.log(conn, "created", NOTE, note_id, data["title"])
    events.emit("note_created", {"note_id": note_id, "db_path": db_path})
    return note_id


def get_note(note_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute(_SELECT + " WHERE n.id = ?", (note_id,)).fetchone()
    return _row(row) if row else None


def find_by_title(title, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute(_SELECT + " WHERE n.title = ? COLLATE NOCASE", (title.strip(),)).fetchone()
    return _row(row) if row else None


def list_notes(db_path=None, folder=None, archived=False, query=None, project_id=None,
               subfolders=True, sort="updated"):
    """Notes, pinned first, then newest change (sort='updated') or A–Z (sort='title').

    folder=None: every folder; folder='' with subfolders=False: only the top level.
    archived=None lists everything. query matches title or text.
    """
    sql, args, where = _SELECT, [], []
    if archived is not None:
        where.append("n.archived = ?")
        args.append(1 if archived else 0)
    if folder is not None:
        folder = clean_folder(folder)
        if subfolders and folder:
            where.append("(n.folder = ? OR n.folder LIKE ?)")
            args += [folder, folder + "/%"]
        elif not subfolders or folder:
            where.append("n.folder = ?")
            args.append(folder)
    if project_id is not None:
        where.append("n.project_id = ?")
        args.append(project_id)
    if query:
        where.append("(n.title LIKE ? OR n.body LIKE ?)")
        args += [f"%{query}%"] * 2
    if where:
        sql += " WHERE " + " AND ".join(where)
    order = "n.title COLLATE NOCASE" if sort == "title" else "n.updated_at DESC, n.id DESC"
    sql += f" ORDER BY n.pinned DESC, {order}"
    with closing(connect(db_path)) as conn:
        return [_row(r) for r in conn.execute(sql, args)]


def all_titles(db_path=None):
    """{lowercase title: id} for every note (wikilink resolution in the preview)."""
    with closing(connect(db_path)) as conn:
        return {r[0].lower(): r[1] for r in conn.execute("SELECT title, id FROM notes")}


VERSION_MINUTES = 10            # at most one version per 10 minutes of writing
MAX_VERSIONS = 60               # per note


def _keep_version(conn, note_id, old, force=False):
    """Remember the text as it was before this change."""
    last = conn.execute("SELECT saved_at FROM note_versions WHERE note_id = ? ORDER BY id DESC LIMIT 1",
                        (note_id,)).fetchone()
    stamp = now()
    if last and not force and datetime.fromisoformat(stamp) - datetime.fromisoformat(last[0]) \
            < timedelta(minutes=VERSION_MINUTES):
        return
    conn.execute("INSERT INTO note_versions (note_id, title, body, saved_at) VALUES (?, ?, ?, ?)",
                 (note_id, old["title"], old["body"], stamp))
    conn.execute("DELETE FROM note_versions WHERE note_id = ? AND id NOT IN "
                 "(SELECT id FROM note_versions WHERE note_id = ? ORDER BY id DESC LIMIT ?)",
                 (note_id, note_id, MAX_VERSIONS))


def versions(note_id, db_path=None):
    """Earlier texts, newest first: {id, title, body, saved_at}."""
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM note_versions WHERE note_id = ? ORDER BY id DESC", (note_id,))]


def restore_version(note_id, version_id, db_path=None):
    """Put an earlier text back (the current one becomes a version first)."""
    with closing(connect(db_path)) as conn, conn:
        v = conn.execute("SELECT * FROM note_versions WHERE id = ? AND note_id = ?",
                         (version_id, note_id)).fetchone()
        old = conn.execute("SELECT title, body FROM notes WHERE id = ?", (note_id,)).fetchone()
        if v is None or old is None:
            return False
        body = v["body"]
        if body != old["body"]:
            _keep_version(conn, note_id, old, force=True)
    update_note(note_id, db_path, body=body)
    return True


def update_note(note_id, db_path=None, **fields):
    """Change fields. A new title is made unique and updates [[links]] in other notes."""
    data = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        old = conn.execute("SELECT title, body FROM notes WHERE id = ?", (note_id,)).fetchone()
        if old is None:
            return False
        if "title" in data:
            data["title"] = _unique_title(conn, data["title"], except_id=note_id)
        if data.get("folder"):
            _ensure_folder(conn, data["folder"])
        if "body" in data and data["body"] != old["body"] and old["body"].strip():
            _keep_version(conn, note_id, old)
        changed = update_row(conn, "notes", note_id, data, FIELDS, now())
        renamed = "title" in data and data["title"] != old["title"]
        if renamed:
            for r in conn.execute("SELECT id, body FROM notes WHERE id != ? AND body LIKE ?",
                                  (note_id, f"%[[%{old['title']}%")).fetchall():
                body = wikilinks.rename_in(r["body"], old["title"], data["title"])
                if body != r["body"]:
                    conn.execute("UPDATE notes SET body = ? WHERE id = ?", (body, r["id"]))
            _resync_mentions(conn, data["title"])
        if "body" in data:
            _sync_links(conn, note_id, data["body"])
        if changed and (renamed or set(data) - {"body"}):
            activity_store.log(conn, "updated", NOTE, note_id, data.get("title", old["title"]))
        return changed


def rename_note(note_id, title, db_path=None):
    update_note(note_id, db_path, title=title)
    note = get_note(note_id, db_path)
    return note["title"] if note else None


def duplicate_note(note_id, db_path=None):
    note = get_note(note_id, db_path)
    if note is None:
        return None
    return add_note(f"{note['title']} Kopie", note["body"], db_path, folder=note["folder"],
                    project_id=note["project_id"])


def archive_note(note_id, archived=True, db_path=None):
    ok = update_note(note_id, db_path, archived=archived)
    return ok


def delete_note(note_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT title FROM notes WHERE id = ?", (note_id,)).fetchone()
        if row is None:
            return False
        undo.capture(conn, NOTE, note_id, row[0], db_path)
        forget(conn, NOTE, note_id)
        conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        activity_store.log(conn, "deleted", NOTE, note_id, row[0])
        return True


# --- folders ---------------------------------------------------------------------------
def _ensure_folder(conn, path):
    parts = path.split("/")
    for i in range(1, len(parts) + 1):
        conn.execute("INSERT OR IGNORE INTO note_folders (path, created_at) VALUES (?, ?)",
                     ("/".join(parts[:i]), now()))


def add_folder(path, db_path=None):
    path = clean_folder(path)
    if not path:
        raise ValueError("A folder needs a name")
    with closing(connect(db_path)) as conn, conn:
        _ensure_folder(conn, path)
    return path


def list_folders(db_path=None):
    """All folder paths (sorted), including parents of note folders."""
    with closing(connect(db_path)) as conn:
        paths = {r[0] for r in conn.execute("SELECT path FROM note_folders")}
        paths |= {r[0] for r in conn.execute("SELECT DISTINCT folder FROM notes WHERE folder != ''")}
    full = set()
    for p in paths:
        parts = p.split("/")
        full |= {"/".join(parts[:i]) for i in range(1, len(parts) + 1)}
    return sorted(full, key=str.lower)


def rename_folder(old, new, db_path=None):
    """Rename/move a folder with its subfolders and notes. Returns the new path."""
    old, new = clean_folder(old), clean_folder(new)
    if not old or not new:
        raise ValueError("Folder names must not be empty")
    if new == old or new.startswith(old + "/"):
        raise ValueError("A folder cannot move into itself")
    with closing(connect(db_path)) as conn, conn:
        stamp = now()
        for r in conn.execute("SELECT id, folder FROM notes WHERE folder = ? OR folder LIKE ?",
                              (old, old + "/%")).fetchall():
            conn.execute("UPDATE notes SET folder = ?, updated_at = ? WHERE id = ?",
                         (new + r["folder"][len(old):], stamp, r["id"]))
        for (path,) in conn.execute("SELECT path FROM note_folders WHERE path = ? OR path LIKE ?",
                                    (old, old + "/%")).fetchall():
            conn.execute("DELETE FROM note_folders WHERE path = ?", (path,))
            _ensure_folder(conn, new + path[len(old):])
        _ensure_folder(conn, new)
    return new


def delete_folder(path, db_path=None):
    """Delete an empty folder (no notes, no subfolders, archived notes count). Returns True if gone."""
    path = clean_folder(path)
    with closing(connect(db_path)) as conn, conn:
        busy = conn.execute("SELECT 1 FROM notes WHERE folder = ? OR folder LIKE ? LIMIT 1",
                            (path, path + "/%")).fetchone()
        sub = conn.execute("SELECT 1 FROM note_folders WHERE path LIKE ? LIMIT 1",
                           (path + "/%",)).fetchone()
        if busy or sub:
            return False
        conn.execute("DELETE FROM note_folders WHERE path = ?", (path,))
        return True


# --- Markdown files --------------------------------------------------------------------
def import_markdown(file_path, db_path=None, folder=""):
    """Read a .md file into a new note (title = file name). Returns the note id."""
    file_path = Path(file_path)
    body = file_path.read_text(encoding="utf-8", errors="replace")
    first = body.lstrip().splitlines()[0] if body.strip() else ""
    title = file_path.stem
    if first.startswith("# ") and first[2:].strip().lower() == title.lower():
        body = body.lstrip()[len(first):].lstrip("\n")       # don't repeat the title
    return add_note(title, body, db_path, folder=folder)


def safe_filename(title):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", title).strip(" .")
    return (name or "Notiz")[:120]


def export_markdown(note_id, folder, db_path=None):
    """Write the note as '<title>.md' (with '# Title' on top) into `folder`. Returns the path."""
    note = get_note(note_id, db_path)
    if note is None:
        return None
    target = Path(folder) / f"{safe_filename(note['title'])}.md"
    target.write_text(f"# {note['title']}\n\n{note['body']}".rstrip() + "\n", encoding="utf-8")
    return target
