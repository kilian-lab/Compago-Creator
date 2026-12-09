"""Undo for deleted tasks and notes (Ctrl+Z), for as long as Compago is open.

Before a delete the store calls `capture`: every row that will disappear is kept in memory,
and `restore_last` puts them back with their old ids. Nothing is written to disk for this.
"""

import os
from contextlib import closing

from .database import connect

LIMIT = 30
_stacks = {}                # database -> [(title, item_type, item_id, [(table, row dict)])]


def _key(db_path):
    return os.path.normcase(os.path.abspath(str(db_path))) if db_path else ""


def capture(conn, item_type, item_id, title, db_path=None):
    table = {"task": "tasks", "note": "notes"}[item_type]
    ids = [item_id]
    if item_type == "task":
        ids += [r[0] for r in conn.execute("SELECT id FROM tasks WHERE parent_id = ?", (item_id,))]
    rows = []

    def keep(name, where, args):
        rows.extend((name, dict(r)) for r in conn.execute(f"SELECT * FROM {name} WHERE {where}", args))
    for i in ids:                                # the parent first, so its subtasks find it again
        keep(table, "id = ?", (i,))
    for i in ids:
        keep("item_tags", "item_type = ? AND item_id = ?", (item_type, i))
        keep("links", "(source_type = ? AND source_id = ?) OR (target_type = ? AND target_id = ?)",
             (item_type, i, item_type, i))
        if item_type == "task":
            keep("dependencies", "item_type = 'task' AND (item_id = ? OR depends_on = ?)", (i, i))
        else:
            keep("note_versions", "note_id = ?", (i,))
    # a tag may vanish with its last item: keep it, too
    names = {r["tag_id"] for t, r in rows if t == "item_tags"}
    rows[:0] = [("tags", dict(r)) for n in names for r in conn.execute("SELECT * FROM tags WHERE id = ?", (n,))]
    stack = _stacks.setdefault(_key(db_path), [])
    stack.append((title, item_type, item_id, rows))
    del stack[:-LIMIT]


def can_undo(db_path=None):
    return bool(_stacks.get(_key(db_path)))


def restore_last(db_path=None):
    """Put the last deleted item back. Returns (title, type, id) or None."""
    stack = _stacks.get(_key(db_path))
    if not stack:
        return None
    title, item_type, item_id, rows = stack.pop()
    with closing(connect(db_path)) as conn, conn:
        projects = {r[0] for r in conn.execute("SELECT id FROM projects")}
        for table, row in rows:
            row = dict(row)
            if row.get("project_id") is not None and row["project_id"] not in projects:
                row["project_id"] = None         # the project is gone meanwhile
            if table == "links":
                row.pop("id", None)
            if table == "notes":
                n, base = 2, row["title"]
                while conn.execute("SELECT 1 FROM notes WHERE title = ? COLLATE NOCASE", (row["title"],)).fetchone():
                    row["title"] = f"{base} {n}"
                    n += 1
            names = list(row)
            conn.execute(f"INSERT OR IGNORE INTO {table} ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
                         [row[n] for n in names])
    return title, item_type, item_id


def clear(db_path=None):
    """After a database restore the remembered rows no longer fit."""
    _stacks.pop(_key(db_path), None)
