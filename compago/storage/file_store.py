"""The file collection: files you added to Compago (only the path and your notes about it).

The files themselves stay where they are. Each collected file can be a favourite, carry
tags, belong to a project and be linked to notes. `touch()` records "opened in Compago"
for the recent-files list.
"""

import os
from contextlib import closing
from datetime import datetime

from ..core import files as rules
from . import activity_store
from .database import connect, now
from .entities import FILE, forget, update_row

FIELDS = ("name", "note", "favorite", "project_id", "category")


def _row(r):
    d = dict(r, favorite=bool(r["favorite"]))
    d["exists"] = os.path.exists(d["path"])
    return d


def add_file(path, db_path=None, project_id=None):
    """Add a file to the collection (or return the existing id). Raises if it doesn't exist."""
    path = os.path.normpath(str(path))
    if not os.path.isfile(path):
        raise ValueError(f"Not a file: {path}")
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT id FROM files WHERE path = ? COLLATE NOCASE", (path,)).fetchone()
        if row:
            return row[0]
        stamp = now()
        cur = conn.execute(
            "INSERT INTO files (path, name, category, size, project_id, added_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (path, os.path.basename(path), rules.category(path), os.path.getsize(path), project_id,
             stamp, stamp))
        activity_store.log(conn, "created", FILE, cur.lastrowid, os.path.basename(path))
        return cur.lastrowid


def get_file(file_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT f.*, p.name AS project_name FROM files f LEFT JOIN projects p "
                           "ON p.id = f.project_id WHERE f.id = ?", (file_id,)).fetchone()
    return _row(row) if row else None


def find_by_path(path, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT id FROM files WHERE path = ? COLLATE NOCASE",
                           (os.path.normpath(str(path)),)).fetchone()
    return get_file(row[0], db_path) if row else None


def list_files(db_path=None, category=None, favorites=False, project_id=None, query=None,
               recent=False, limit=500):
    sql = ("SELECT f.*, p.name AS project_name FROM files f "
           "LEFT JOIN projects p ON p.id = f.project_id")
    where, args = [], []
    if category:
        where.append("f.category = ?")
        args.append(category)
    if favorites:
        where.append("f.favorite = 1")
    if project_id is not None:
        where.append("f.project_id = ?")
        args.append(project_id)
    if query:
        where.append("(f.name LIKE ? OR f.note LIKE ? OR f.path LIKE ?)")
        args += [f"%{query}%"] * 3
    if recent:
        where.append("f.last_opened IS NOT NULL")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += (" ORDER BY f.last_opened DESC" if recent else " ORDER BY f.favorite DESC, f.name COLLATE NOCASE")
    sql += " LIMIT ?"
    args.append(limit)
    with closing(connect(db_path)) as conn:
        return [_row(r) for r in conn.execute(sql, args)]


def update_file(file_id, db_path=None, **fields):
    data = dict(fields)
    if "favorite" in data:
        data["favorite"] = 1 if data["favorite"] else 0
    if "project_id" in data and data["project_id"] in ("", 0):
        data["project_id"] = None
    if "category" in data and data["category"] not in rules.CATEGORY_NAMES:
        raise ValueError(f"Unknown category: {data['category']}")
    with closing(connect(db_path)) as conn, conn:
        return update_row(conn, "files", file_id, data, FIELDS, now())


def touch(file_id, db_path=None):
    """Remember that the file was opened from Compago (recent files)."""
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE files SET last_opened = ? WHERE id = ?",
                     (datetime.now().isoformat(timespec="seconds"), file_id))


def remove_file(file_id, db_path=None):
    """Take the file out of the collection. The file on disk is NOT touched."""
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT name FROM files WHERE id = ?", (file_id,)).fetchone()
        if row is None:
            return False
        forget(conn, FILE, file_id)
        conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
        activity_store.log(conn, "removed", FILE, file_id, row[0])
        return True


def refresh_sizes(db_path=None):
    """Update stored sizes (files may have changed on disk). Returns missing ids."""
    missing = []
    with closing(connect(db_path)) as conn, conn:
        for r in conn.execute("SELECT id, path FROM files").fetchall():
            try:
                conn.execute("UPDATE files SET size = ? WHERE id = ?", (os.path.getsize(r["path"]), r["id"]))
            except OSError:
                missing.append(r["id"])
    return missing
