"""Content pipeline items and general ideas (one table).

kind 'video': moves through the pipeline stages. kind 'allgemein': a general idea, only shown
in Ideen. Both can have a category, priority, description, tags and links.
"""

from contextlib import closing

from . import activity_store
from .database import connect, now
from .entities import IDEA, forget, update_row

STAGES = ["Idee", "Skript", "Aufnahme", "Schnitt", "Veröffentlicht"]
KINDS = ("video", "allgemein")
FIELDS = ("title", "description", "category", "priority", "kind", "archived")


def list_items(db_path=None):
    """The video pipeline (not archived), oldest first, as dicts."""
    with closing(connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM content_items WHERE kind = 'video' AND archived = 0 ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def get_item(item_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM content_items WHERE id = ?", (item_id,)).fetchone()
    return dict(row) if row else None


def add_item(title, stage="Idee", db_path=None):
    """Create an item and return its new id."""
    if stage not in STAGES:
        raise ValueError(f"Unknown stage: {stage}")
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT INTO content_items (title, stage, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (title, stage, stamp, stamp),
        )
        return cur.lastrowid


def move_item(item_id, step, db_path=None):
    """Move one stage forward (step=+1) or back (step=-1). Stops at both ends.

    Returns the new stage, or None if the item doesn't exist.
    """
    item = get_item(item_id, db_path)
    if item is None:
        return None
    index = min(max(STAGES.index(item["stage"]) + step, 0), len(STAGES) - 1)
    new_stage = STAGES[index]
    with closing(connect(db_path)) as conn, conn:
        conn.execute(
            "UPDATE content_items SET stage = ?, updated_at = ? WHERE id = ?",
            (new_stage, now(), item_id),
        )
    return new_stage


def rename_item(item_id, title, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute(
            "UPDATE content_items SET title = ?, updated_at = ? WHERE id = ?",
            (title, now(), item_id),
        )


def delete_item(item_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        forget(conn, IDEA, item_id)
        conn.execute("DELETE FROM content_items WHERE id = ?", (item_id,))


# --- ideas (all kinds) -----------------------------------------------------------------
def _clean(fields):
    out = dict(fields)
    if "title" in out:
        out["title"] = (out["title"] or "").strip()
        if not out["title"]:
            raise ValueError("An idea needs a title")
    if "category" in out:
        out["category"] = (out["category"] or "").strip()
    if "priority" in out:
        out["priority"] = int(out["priority"] or 0)
        if not 0 <= out["priority"] <= 3:
            raise ValueError("priority must be 0..3")
    if out.get("kind", "video") not in KINDS:
        raise ValueError("unknown kind")
    if "archived" in out:
        out["archived"] = 1 if out["archived"] else 0
    return out


def add_idea(db_path=None, **fields):
    data = _clean({"kind": "allgemein", **fields})
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        names = ["title", "description", "category", "priority", "kind"]
        new_id = conn.execute(
            f"INSERT INTO content_items ({', '.join(names)}, stage, created_at, updated_at) "
            f"VALUES ({', '.join('?' * len(names))}, 'Idee', ?, ?)",
            [data["title"], data.get("description", ""), data.get("category", ""),
             data.get("priority", 0), data["kind"], stamp, stamp]).lastrowid
        activity_store.log(conn, "created", IDEA, new_id, data["title"])
        return new_id


def list_ideas(db_path=None, archived=False):
    """General ideas, and videos still in the stage "Idee"; newest first."""
    with closing(connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM content_items WHERE archived = ? AND (kind = 'allgemein' OR stage = 'Idee') "
                            "ORDER BY id DESC", (1 if archived else 0,)).fetchall()
    return [dict(r, archived=bool(r["archived"])) for r in rows]


def idea_categories(db_path=None):
    with closing(connect(db_path)) as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT category FROM content_items WHERE category != '' "
                                           "ORDER BY category COLLATE NOCASE")]


def update_item(item_id, db_path=None, **fields):
    data = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        changed = update_row(conn, "content_items", item_id, data, FIELDS, now())
        if changed:
            title = conn.execute("SELECT title FROM content_items WHERE id = ?", (item_id,)).fetchone()[0]
            activity_store.log(conn, "updated", IDEA, item_id, title)
        return changed


def convert_idea(item_id, kind, db_path=None):
    """Make a 'task' or 'project' of it; the idea is archived and linked to it. Returns the new id
    (the existing one if it was converted to that kind before)."""
    from . import link_store, project_store, task_store
    item = get_item(item_id, db_path)
    if item is None:
        return None
    for linked in link_store.links_from(IDEA, item_id, db_path):
        if item["archived"] and linked["type"] == kind:
            return linked["id"]
    if kind == "task":
        new_id = task_store.add_task(item["title"], db_path, description=item["description"],
                                     priority=item["priority"])
    elif kind == "project":
        new_id = project_store.add_project(item["title"], db_path, description=item["description"],
                                           priority=item["priority"], status="idee", category=item["category"])
    else:
        raise ValueError(f"Cannot convert to {kind}")
    link_store.add_link(IDEA, item_id, kind, new_id, db_path=db_path)
    update_item(item_id, db_path, archived=True)
    return new_id
