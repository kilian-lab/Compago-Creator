"""Dependencies: "this task waits for that task", "this project waits for that project".

Only shown as a hint: a waiting task can still be ticked off. Circles are refused.
Rows disappear together with either item (task_store/project_store call `forget`).
"""

from contextlib import closing

from .database import connect

TYPES = {"task": ("tasks", "text", "done = 1"), "project": ("projects", "name", "status = 'fertig'")}


def add(item_type, item_id, depends_on, db_path=None):
    """`item_id` waits for `depends_on`. True if added, False if it already existed.
    ValueError for itself, a missing item, or a circle."""
    table, _, _ = TYPES[item_type]
    with closing(connect(db_path)) as conn, conn:
        for i in (item_id, depends_on):
            if conn.execute(f"SELECT 1 FROM {table} WHERE id = ?", (i,)).fetchone() is None:
                raise ValueError("Das gibt es nicht mehr.")
        edges = {}
        for a, b in conn.execute("SELECT item_id, depends_on FROM dependencies WHERE item_type = ?",
                                 (item_type,)):
            edges.setdefault(a, []).append(b)
        todo, seen = [depends_on], set()
        while todo:
            current = todo.pop()
            if current == item_id:
                raise ValueError("Das wäre ein Kreis: Beide würden aufeinander warten.")
            if current not in seen:
                seen.add(current)
                todo += edges.get(current, [])
        return conn.execute("INSERT OR IGNORE INTO dependencies (item_type, item_id, depends_on) "
                            "VALUES (?, ?, ?)", (item_type, item_id, depends_on)).rowcount > 0


def remove(item_type, item_id, depends_on, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM dependencies WHERE item_type = ? AND item_id = ? AND depends_on = ?",
                            (item_type, item_id, depends_on)).rowcount > 0


def _rows(sql, args, db_path):
    with closing(connect(db_path)) as conn:
        return [dict(r, done=bool(r["done"])) for r in conn.execute(sql, args)]


def waits_for(item_type, item_id, db_path=None):
    """What this item waits for: [{id, title, done}]."""
    table, title, done = TYPES[item_type]
    return _rows(f"SELECT x.id, x.{title} AS title, x.{done} AS done FROM dependencies d "
                 f"JOIN {table} x ON x.id = d.depends_on WHERE d.item_type = ? AND d.item_id = ? ORDER BY x.id",
                 (item_type, item_id), db_path)


def needed_by(item_type, item_id, db_path=None):
    """Who waits for this item: [{id, title, done}]."""
    table, title, done = TYPES[item_type]
    return _rows(f"SELECT x.id, x.{title} AS title, x.{done} AS done FROM dependencies d "
                 f"JOIN {table} x ON x.id = d.item_id WHERE d.item_type = ? AND d.depends_on = ? ORDER BY x.id",
                 (item_type, item_id), db_path)


def edges(item_type, db_path=None):
    """All (item_id, depends_on) pairs (for the timeline)."""
    with closing(connect(db_path)) as conn:
        return [tuple(r) for r in conn.execute(
            "SELECT item_id, depends_on FROM dependencies WHERE item_type = ?", (item_type,))]


def forget(conn, item_type, item_id):
    conn.execute("DELETE FROM dependencies WHERE item_type = ? AND (item_id = ? OR depends_on = ?)",
                 (item_type, item_id, item_id))
