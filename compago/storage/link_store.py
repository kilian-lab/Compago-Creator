"""Links between any two items: the connections across modules.

- kind 'manual': set by the user ("Notiz ↔ Aufgabe", "Projekt ↔ Notiz" …)
- kind 'wikilink': written in a note as [[Titel]]; kept in sync by note_store

Links are directed (source → target). "Backlinks" are the links pointing *to* an item.
Belonging to a project uses the project_id column on tasks/notes instead, because an
item has at most one project.
"""

from contextlib import closing

from .database import connect, now
from .entities import check_type, title_of

KINDS = ("manual", "wikilink")


def add_link(source_type, source_id, target_type, target_id, kind="manual", db_path=None):
    """Create a link (no-op if it exists or would point to itself). Returns True if added."""
    check_type(source_type)
    check_type(target_type)
    if kind not in KINDS:
        raise ValueError(f"Unknown link kind: {kind}")
    if (source_type, source_id) == (target_type, target_id):
        return False
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO links (source_type, source_id, target_type, target_id, kind, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (source_type, source_id, target_type, target_id, kind, now()))
        return cur.rowcount > 0


def remove_link(source_type, source_id, target_type, target_id, kind="manual", db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute(
            "DELETE FROM links WHERE source_type = ? AND source_id = ? AND target_type = ? "
            "AND target_id = ? AND kind = ?",
            (source_type, source_id, target_type, target_id, kind)).rowcount > 0


def _resolve(conn, rows, side):
    out = []
    for r in rows:
        item_type, item_id = r[f"{side}_type"], r[f"{side}_id"]
        title = title_of(conn, item_type, item_id)
        if title is not None:                      # skip links to deleted items
            out.append({"type": item_type, "id": item_id, "title": title, "kind": r["kind"]})
    return out


def links_from(item_type, item_id, db_path=None):
    """Items this item points to: [{type, id, title, kind}]."""
    with closing(connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM links WHERE source_type = ? AND source_id = ? ORDER BY id",
                            (item_type, item_id)).fetchall()
        return _resolve(conn, rows, "target")


def backlinks(item_type, item_id, db_path=None):
    """Items pointing to this item: [{type, id, title, kind}]."""
    with closing(connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM links WHERE target_type = ? AND target_id = ? ORDER BY id",
                            (item_type, item_id)).fetchall()
        return _resolve(conn, rows, "source")


def connected(item_type, item_id, db_path=None):
    """Both directions, without duplicates (an item linked both ways appears once)."""
    seen, out = set(), []
    for entry in links_from(item_type, item_id, db_path) + backlinks(item_type, item_id, db_path):
        key = (entry["type"], entry["id"])
        if key not in seen:
            seen.add(key)
            out.append(entry)
    return out


def all_links(db_path=None):
    """Every link as a dict (for the graph)."""
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM links ORDER BY id")]


def replace_wikilinks(conn, note_id, target_ids):
    """Set the note's outgoing wikilinks to exactly `target_ids` (inside note_store's transaction)."""
    conn.execute("DELETE FROM links WHERE source_type = 'note' AND source_id = ? AND kind = 'wikilink'",
                 (note_id,))
    stamp = now()
    for target in target_ids:
        if target != note_id:
            conn.execute("INSERT OR IGNORE INTO links (source_type, source_id, target_type, target_id, "
                         "kind, created_at) VALUES ('note', ?, 'note', ?, 'wikilink', ?)",
                         (note_id, target, stamp))
