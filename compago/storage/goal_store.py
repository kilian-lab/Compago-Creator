"""Goals: long-term targets with milestones, broken down into tasks, linked to projects.

Progress = done items / all items, where items are the goal's milestones plus the tasks
linked to it (links goal → task). Nothing is estimated: no items means 0 %.
"""

from contextlib import closing

from ..core.dates import clean_date
from . import activity_store, link_store, task_store
from .database import connect, now
from .entities import GOAL, forget, update_row

STATUSES = ("aktiv", "pausiert", "erreicht", "aufgegeben")
STATUS_LABEL = {"aktiv": "Aktiv", "pausiert": "Pausiert", "erreicht": "Erreicht", "aufgegeben": "Aufgegeben"}
FIELDS = ("title", "description", "deadline", "status")


def _clean(fields):
    out = dict(fields)
    if "title" in out:
        out["title"] = (out["title"] or "").strip()
        if not out["title"]:
            raise ValueError("A goal needs a title")
    if "status" in out and out["status"] not in STATUSES:
        raise ValueError(f"Unknown status: {out['status']}")
    if "deadline" in out:
        out["deadline"] = clean_date(out["deadline"])
    return out


def add_goal(title, db_path=None, **fields):
    data = _clean({"title": title, **fields})
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute("INSERT INTO goals (title, description, deadline, status, created_at, updated_at) "
                           "VALUES (?, ?, ?, ?, ?, ?)", (data["title"], data.get("description", ""),
                                                         data.get("deadline"), data.get("status", "aktiv"),
                                                         stamp, stamp))
        activity_store.log(conn, "created", GOAL, cur.lastrowid, data["title"])
        return cur.lastrowid


def _progress(goal_id, conn, db_path):
    ms = conn.execute("SELECT COUNT(*), COALESCE(SUM(done), 0) FROM goal_milestones WHERE goal_id = ?",
                      (goal_id,)).fetchone()
    task_ids = [r[0] for r in conn.execute("SELECT target_id FROM links WHERE source_type = 'goal' "
                                           "AND source_id = ? AND target_type = 'task'", (goal_id,))]
    done_tasks = total_tasks = 0
    for tid in task_ids:
        row = conn.execute("SELECT done FROM tasks WHERE id = ?", (tid,)).fetchone()
        if row:
            total_tasks += 1
            done_tasks += row[0]
    total, done = ms[0] + total_tasks, ms[1] + done_tasks
    return {"items": total, "done": done, "progress": done / total if total else 0.0,
            "milestones": ms[0], "milestones_done": ms[1], "tasks": total_tasks, "tasks_done": done_tasks}


def get_goal(goal_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM goals WHERE id = ?", (goal_id,)).fetchone()
        return {**dict(row), **_progress(goal_id, conn, db_path)} if row else None


def list_goals(db_path=None, status=None):
    sql, args = "SELECT * FROM goals", []
    if status:
        sql += " WHERE status = ?"
        args.append(status)
    sql += " ORDER BY status = 'aktiv' DESC, deadline IS NULL, deadline, title COLLATE NOCASE"
    with closing(connect(db_path)) as conn:
        return [{**dict(r), **_progress(r["id"], conn, db_path)} for r in conn.execute(sql, args)]


def update_goal(goal_id, db_path=None, **fields):
    data = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        before = conn.execute("SELECT status, title FROM goals WHERE id = ?", (goal_id,)).fetchone()
        if before is None:
            return False
        changed = update_row(conn, "goals", goal_id, data, FIELDS, now())
        if "status" in data and data["status"] != before["status"]:
            conn.execute("UPDATE goals SET achieved_at = ? WHERE id = ?",
                         (now() if data["status"] == "erreicht" else None, goal_id))
            activity_store.log(conn, "achieved" if data["status"] == "erreicht" else "updated", GOAL, goal_id,
                               data.get("title", before["title"]))
        elif changed:
            activity_store.log(conn, "updated", GOAL, goal_id, data.get("title", before["title"]))
        return changed


def delete_goal(goal_id, db_path=None):
    """Delete the goal and its milestones. Linked tasks/projects stay."""
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT title FROM goals WHERE id = ?", (goal_id,)).fetchone()
        if row is None:
            return False
        forget(conn, GOAL, goal_id)
        conn.execute("DELETE FROM goals WHERE id = ?", (goal_id,))
        activity_store.log(conn, "deleted", GOAL, goal_id, row[0])
        return True


# --- milestones --------------------------------------------------------------------------
def add_milestone(goal_id, title, db_path=None, due_date=None):
    title = (title or "").strip()
    if not title:
        raise ValueError("A milestone needs a title")
    with closing(connect(db_path)) as conn, conn:
        position = conn.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM goal_milestones WHERE goal_id = ?",
                                (goal_id,)).fetchone()[0]
        return conn.execute("INSERT INTO goal_milestones (goal_id, title, due_date, position, created_at) "
                            "VALUES (?, ?, ?, ?, ?)", (goal_id, title, clean_date(due_date), position, now())).lastrowid


def milestones(goal_id, db_path=None):
    with closing(connect(db_path)) as conn:
        return [dict(r, done=bool(r["done"])) for r in conn.execute(
            "SELECT * FROM goal_milestones WHERE goal_id = ? ORDER BY position, id", (goal_id,))]


def set_milestone_done(milestone_id, done, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT goal_id, title FROM goal_milestones WHERE id = ?", (milestone_id,)).fetchone()
        if row is None:
            return False
        conn.execute("UPDATE goal_milestones SET done = ?, done_at = ? WHERE id = ?",
                     (1 if done else 0, now() if done else None, milestone_id))
        if done:
            activity_store.log(conn, "milestone", GOAL, row["goal_id"], row["title"])
        return True


def delete_milestone(milestone_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM goal_milestones WHERE id = ?", (milestone_id,)).rowcount > 0


# --- tasks and projects ------------------------------------------------------------------
def add_task(goal_id, text, db_path=None, **fields):
    """Break the goal down: a new task, linked to the goal."""
    task_id = task_store.add_task(text, db_path, **fields)
    link_store.add_link(GOAL, goal_id, "task", task_id, db_path=db_path)
    return task_id


def link(goal_id, item_type, item_id, db_path=None):
    return link_store.add_link(GOAL, goal_id, item_type, item_id, db_path=db_path)


def unlink(goal_id, item_type, item_id, db_path=None):
    return link_store.remove_link(GOAL, goal_id, item_type, item_id, db_path=db_path)


def tasks(goal_id, db_path=None):
    ids = [l["id"] for l in link_store.links_from(GOAL, goal_id, db_path) if l["type"] == "task"]
    return [t for t in (task_store.get_task(i, db_path) for i in ids) if t]


def projects(goal_id, db_path=None):
    return [l for l in link_store.links_from(GOAL, goal_id, db_path) if l["type"] == "project"]


def stats(db_path=None):
    goals = list_goals(db_path)
    active = [g for g in goals if g["status"] == "aktiv"]
    return {"total": len(goals), "active": len(active),
            "achieved": sum(g["status"] == "erreicht" for g in goals),
            "avg_progress": sum(g["progress"] for g in active) / len(active) if active else 0.0}
