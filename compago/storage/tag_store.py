"""Tags that any item can carry (notes, tasks, projects …).

Names are case-insensitive ("Video" = "video"); the first spelling is kept.
"""

from contextlib import closing

from .database import connect, now
from .entities import check_type


def clean_names(names):
    """'#video, Schnitt ,video' -> ['video', 'Schnitt'] (no '#', no blanks, no duplicates)."""
    if isinstance(names, str):
        names = names.replace(";", ",").split(",")
    out, seen = [], set()
    for name in names:
        name = name.strip().lstrip("#").strip()
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out


def _tag_id(conn, name):
    row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
    if row:
        return row[0]
    return conn.execute("INSERT INTO tags (name, created_at) VALUES (?, ?)", (name, now())).lastrowid


def set_tags(item_type, item_id, names, db_path=None):
    """Replace the item's tags with `names`. Returns the cleaned list."""
    check_type(item_type)
    names = clean_names(names)
    with closing(connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM item_tags WHERE item_type = ? AND item_id = ?", (item_type, item_id))
        for name in names:
            conn.execute("INSERT OR IGNORE INTO item_tags (tag_id, item_type, item_id) VALUES (?, ?, ?)",
                         (_tag_id(conn, name), item_type, item_id))
        _drop_unused(conn)
    return names


def tags_for(item_type, item_id, db_path=None):
    with closing(connect(db_path)) as conn:
        return [r[0] for r in conn.execute(
            "SELECT t.name FROM tags t JOIN item_tags it ON it.tag_id = t.id "
            "WHERE it.item_type = ? AND it.item_id = ? ORDER BY t.name COLLATE NOCASE",
            (item_type, item_id))]


def tags_by_item(item_type, db_path=None):
    """{item_id: [tag, …]} for every item of one type (one query, for lists and search)."""
    out = {}
    with closing(connect(db_path)) as conn:
        for item_id, name in conn.execute(
                "SELECT it.item_id, t.name FROM item_tags it JOIN tags t ON t.id = it.tag_id "
                "WHERE it.item_type = ? ORDER BY t.name COLLATE NOCASE", (item_type,)):
            out.setdefault(item_id, []).append(name)
    return out


def all_tags(item_type=None, db_path=None):
    """[(name, count)] by name; counts only `item_type` when given."""
    sql = ("SELECT t.name, COUNT(it.item_id) FROM tags t JOIN item_tags it ON it.tag_id = t.id "
           + ("WHERE it.item_type = ? " if item_type else "")
           + "GROUP BY t.id ORDER BY t.name COLLATE NOCASE")
    with closing(connect(db_path)) as conn:
        return [(r[0], r[1]) for r in conn.execute(sql, (item_type,) if item_type else ())]


def items_with_tag(name, item_type=None, db_path=None):
    """[(item_type, item_id)] carrying the tag."""
    sql = ("SELECT it.item_type, it.item_id FROM item_tags it JOIN tags t ON t.id = it.tag_id "
           "WHERE t.name = ?" + (" AND it.item_type = ?" if item_type else ""))
    args = (name.lstrip("#"),) + ((item_type,) if item_type else ())
    with closing(connect(db_path)) as conn:
        return [(r[0], r[1]) for r in conn.execute(sql, args)]


def _drop_unused(conn):
    conn.execute("DELETE FROM tags WHERE id NOT IN (SELECT tag_id FROM item_tags)")
