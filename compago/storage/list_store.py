"""Custom lists (shopping, gear, ideas …) and their items.

An item can be turned into a task or a project. The item stays in its list, is ticked
off, and remembers what it became (`task_id` / `project_id`).
"""

from contextlib import closing

from ..core.dates import clean_date
from . import activity_store, project_store, task_store
from .database import connect, now
from .entities import LIST, LIST_ITEM, forget, update_row

ITEM_FIELDS = ("text", "description", "done", "priority", "due_date", "position")


# --- lists -----------------------------------------------------------------------------
def list_lists(db_path=None):
    """Pinned lists first, then by position. Each with `open_count` and `item_count`."""
    with closing(connect(db_path)) as conn:
        rows = conn.execute("""
            SELECT l.*,
                   (SELECT COUNT(*) FROM list_items i WHERE i.list_id = l.id) AS item_count,
                   (SELECT COUNT(*) FROM list_items i WHERE i.list_id = l.id AND i.done = 0) AS open_count
            FROM lists l ORDER BY l.pinned DESC, l.position, l.id""").fetchall()
    return [dict(r, pinned=bool(r["pinned"])) for r in rows]


def get_list(list_id, db_path=None):
    return next((l for l in list_lists(db_path) if l["id"] == list_id), None)


def _name(name):
    name = (name or "").strip()
    if not name:
        raise ValueError("A list needs a name")
    return name


def add_list(name, db_path=None):
    name, stamp = _name(name), now()
    with closing(connect(db_path)) as conn, conn:
        position = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM lists").fetchone()[0]
        cur = conn.execute("INSERT INTO lists (name, position, created_at, updated_at) "
                           "VALUES (?, ?, ?, ?)", (name, position, stamp, stamp))
        activity_store.log(conn, "created", LIST, cur.lastrowid, name)
        return cur.lastrowid


def rename_list(list_id, name, db_path=None):
    name = _name(name)
    with closing(connect(db_path)) as conn, conn:
        return update_row(conn, "lists", list_id, {"name": name}, ("name",), now())


def set_pinned(list_id, pinned, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return update_row(conn, "lists", list_id, {"pinned": 1 if pinned else 0}, ("pinned",), now())


def move_list(list_id, step, db_path=None):
    """Swap with the neighbour above (step=-1) or below (+1) among lists with the same pin state."""
    lists = list_lists(db_path)
    index = next((i for i, l in enumerate(lists) if l["id"] == list_id), None)
    if index is None:
        return False
    other = index + step
    if not 0 <= other < len(lists) or lists[other]["pinned"] != lists[index]["pinned"]:
        return False
    with closing(connect(db_path)) as conn, conn:
        for i, l in enumerate(lists):             # normalise positions, then swap
            conn.execute("UPDATE lists SET position = ? WHERE id = ?", (i, l["id"]))
        conn.execute("UPDATE lists SET position = ? WHERE id = ?", (other, lists[index]["id"]))
        conn.execute("UPDATE lists SET position = ? WHERE id = ?", (index, lists[other]["id"]))
    return True


def delete_list(list_id, db_path=None):
    """Delete a list and its items (tasks made from items stay)."""
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT name FROM lists WHERE id = ?", (list_id,)).fetchone()
        if row is None:
            return False
        for (item_id,) in conn.execute("SELECT id FROM list_items WHERE list_id = ?", (list_id,)).fetchall():
            forget(conn, LIST_ITEM, item_id)
        forget(conn, LIST, list_id)
        conn.execute("DELETE FROM lists WHERE id = ?", (list_id,))
        activity_store.log(conn, "deleted", LIST, list_id, row[0])
        return True


# --- items -----------------------------------------------------------------------------
def list_items(list_id, db_path=None):
    """Open items first (by position), then done ones."""
    with closing(connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM list_items WHERE list_id = ? "
                            "ORDER BY done, position, id", (list_id,)).fetchall()
    return [dict(r, done=bool(r["done"])) for r in rows]


def get_item(item_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM list_items WHERE id = ?", (item_id,)).fetchone()
    return dict(row, done=bool(row["done"])) if row else None


def _clean_item(fields):
    out = dict(fields)
    if "text" in out:
        out["text"] = (out["text"] or "").strip()
        if not out["text"]:
            raise ValueError("A list item needs a text")
    if "priority" in out:
        out["priority"] = int(out["priority"] or 0)
        if not 0 <= out["priority"] <= 3:
            raise ValueError("priority must be 0..3")
    if "due_date" in out:
        out["due_date"] = clean_date(out["due_date"])
    if "done" in out:
        out["done"] = 1 if out["done"] else 0
    return out


def add_item(list_id, text, db_path=None, **fields):
    data, stamp = _clean_item({"text": text, **fields}), now()
    with closing(connect(db_path)) as conn, conn:
        position = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM list_items "
                                "WHERE list_id = ?", (list_id,)).fetchone()[0]
        cur = conn.execute(
            "INSERT INTO list_items (list_id, text, description, priority, due_date, position, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (list_id, data["text"], data.get("description", ""), data.get("priority", 0),
             data.get("due_date"), position, stamp, stamp))
        conn.execute("UPDATE lists SET updated_at = ? WHERE id = ?", (stamp, list_id))
        return cur.lastrowid


def update_item(item_id, db_path=None, **fields):
    data = _clean_item(fields)
    with closing(connect(db_path)) as conn, conn:
        return update_row(conn, "list_items", item_id, data, ITEM_FIELDS, now())


def set_item_done(item_id, done, db_path=None):
    return update_item(item_id, db_path, done=done)


def delete_item(item_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        forget(conn, LIST_ITEM, item_id)
        return conn.execute("DELETE FROM list_items WHERE id = ?", (item_id,)).rowcount > 0


def convert_to_task(item_id, db_path=None, project_id=None):
    """Create a task from the item (text, description, priority, due date). Returns the task id."""
    item = get_item(item_id, db_path)
    if item is None:
        return None
    if item["task_id"] and task_store.get_task(item["task_id"], db_path):
        return item["task_id"]                     # already converted
    task_id = task_store.add_task(item["text"], db_path, description=item["description"],
                                  priority=item["priority"], due_date=item["due_date"],
                                  project_id=project_id)
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE list_items SET task_id = ?, done = 1, updated_at = ? WHERE id = ?",
                     (task_id, now(), item_id))
    return task_id


def convert_to_project(item_id, db_path=None):
    """Create a project named like the item. Returns the project id."""
    item = get_item(item_id, db_path)
    if item is None:
        return None
    if item["project_id"] and project_store.get_project(item["project_id"], db_path):
        return item["project_id"]
    project_id = project_store.add_project(item["text"], db_path, description=item["description"],
                                           priority=item["priority"], deadline=item["due_date"])
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE list_items SET project_id = ?, done = 1, updated_at = ? WHERE id = ?",
                     (project_id, now(), item_id))
    return project_id
