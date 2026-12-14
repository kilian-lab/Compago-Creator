"""Tasks: text plus optional description, priority (0–3), start/due date and project.

Subtasks have a `parent_id` (one level only). `stage` is the board column of an open task
("offen" or "arbeit"); finished tasks are in "Erledigt" whatever their stage says.
A repeating task creates its follow-up when it is ticked off.

The original table from 0.1.0 was extended in place by migration 2, so old tasks keep
their ids. `done` stays the source of truth; `completed_at` records when it happened.
Filtering by view (Heute, Überfällig …) lives in core/task_views.py.
"""

from contextlib import closing
from datetime import date, datetime, timedelta

from ..core.calendar import occurrences
from ..core.dates import clean_date, today
from . import activity_store, dependency_store, events, undo
from .database import connect, now
from .entities import TASK, forget, update_row
from compago.i18n import tr

FIELDS = ("text", "description", "priority", "due_date", "start_date", "project_id", "archived",
          "parent_id", "stage", "recurrence", "recur_anchor", "next_task_id", "category", "remind_at")
CHANGE_LABELS = {"text": "Text", "priority": "Priorität", "due_date": "Fällig", "start_date": "Start",
                 "stage": "Spalte", "recurrence": "Wiederholung", "category": "Kategorie",
                 "remind_at": "Erinnerung"}
STAGES = ("offen", "arbeit")
RECURRENCES = ("none", "daily", "weekly", "monthly", "yearly")
PRIORITY_LABEL = {0: tr("Keine"), 1: tr("Niedrig"), 2: tr("Mittel"), 3: tr("Hoch")}

_SELECT = """
    SELECT t.*, p.name AS project_name,
           (SELECT text FROM tasks x WHERE x.id = t.parent_id) AS parent_text,
           (SELECT COUNT(*) FROM tasks s WHERE s.parent_id = t.id AND s.archived = 0) AS sub_total,
           (SELECT COUNT(*) FROM tasks s WHERE s.parent_id = t.id AND s.archived = 0 AND s.done = 1) AS sub_done,
           (SELECT GROUP_CONCAT(w.text, ', ') FROM dependencies d JOIN tasks w ON w.id = d.depends_on
             WHERE d.item_type = 'task' AND d.item_id = t.id AND w.done = 0 AND w.archived = 0) AS waiting_for
    FROM tasks t LEFT JOIN projects p ON p.id = t.project_id
"""


def _clean(fields):
    out = dict(fields)
    if "text" in out:
        out["text"] = (out["text"] or "").strip()
        if not out["text"]:
            raise ValueError("A task needs a text")
    if "priority" in out:
        out["priority"] = int(out["priority"] or 0)
        if not 0 <= out["priority"] <= 3:
            raise ValueError("priority must be 0..3")
    for key in ("due_date", "start_date"):
        if key in out:
            out[key] = clean_date(out[key])
    if "project_id" in out and out["project_id"] in ("", 0):
        out["project_id"] = None
    if "category" in out:
        out["category"] = (out["category"] or "").strip()
    if "remind_at" in out:
        out["remind_at"] = datetime.fromisoformat(out["remind_at"]).isoformat(timespec="minutes") \
            if out["remind_at"] else None
    if "archived" in out:
        out["archived"] = 1 if out["archived"] else 0
    if out.get("stage", "offen") not in STAGES:
        raise ValueError("unknown stage")
    if out.get("recurrence", "none") not in RECURRENCES:
        raise ValueError("unknown recurrence")
    return out


def _row(r):
    return dict(r, done=bool(r["done"]), archived=bool(r["archived"]))


def list_tasks(db_path=None, project_id=None, include_archived=False, due_from=None, due_to=None):
    """Open tasks first, then done ones; each group oldest first.
    due_from/due_to (ISO dates): only tasks due in that range (the calendar, v0.67.11)."""
    sql, args, where = _SELECT, [], []
    if not include_archived:
        where.append("t.archived = 0")
    if project_id is not None:
        where.append("t.project_id = ?")
        args.append(project_id)
    if due_from is not None:
        where.append("t.due_date >= ?")
        args.append(due_from)
    if due_to is not None:
        where.append("t.due_date <= ?")
        args.append(due_to)
    if where:
        sql += " WHERE " + " AND ".join(where)
    with closing(connect(db_path)) as conn:
        rows = conn.execute(sql + " ORDER BY t.done, t.id", args).fetchall()
    return [_row(r) for r in rows]


def get_task(task_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute(_SELECT + " WHERE t.id = ?", (task_id,)).fetchone()
    return _row(row) if row else None


def add_task(text, db_path=None, **fields):
    """Create a task; extra fields: description, priority, due_date, start_date, project_id,
    parent_id, stage, recurrence. A subtask takes over its parent's project."""
    data = _clean({"text": text, **fields})
    unknown = set(data) - set(FIELDS)
    if unknown:
        raise ValueError(f"Unknown field(s) for tasks: {', '.join(sorted(unknown))}")
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        if data.get("parent_id"):
            parent = conn.execute("SELECT parent_id, project_id FROM tasks WHERE id = ?",
                                  (data["parent_id"],)).fetchone()
            if parent is None or parent["parent_id"]:
                raise ValueError("A subtask needs a top-level task as its parent")
            data["project_id"] = parent["project_id"]
            data["recurrence"] = "none"                 # only the parent repeats
        defaults = {"category": "", "description": "", "priority": 0, "stage": "offen", "recurrence": "none"}
        names = ["text", "description", "priority", "due_date", "start_date", "project_id",
                 "parent_id", "stage", "recurrence", "recur_anchor", "category", "remind_at"]
        values = [data.get(n, defaults.get(n)) for n in names]
        cur = conn.execute(
            f"INSERT INTO tasks ({', '.join(names)}, done, created_at, updated_at) "
            f"VALUES ({', '.join('?' * len(names))}, 0, ?, ?)", values + [stamp, stamp])
        activity_store.log(conn, "created", TASK, cur.lastrowid, data["text"])
        task_id = cur.lastrowid
    events.emit("task_created", {"task_id": task_id, "db_path": db_path})
    return task_id


def update_task(task_id, db_path=None, **fields):
    data = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        before = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if before is not None:
            if any(k in data and data[k] != before[k] for k in ("due_date", "recurrence")):
                data.setdefault("recur_anchor", None)          # the series starts anew from here
            if before["parent_id"]:
                data.pop("recurrence", None)
                if "project_id" in data:                       # always the parent's project
                    data["project_id"] = before["project_id"]
        changed = update_row(conn, "tasks", task_id, data, FIELDS, now())
        if changed and "project_id" in data:
            conn.execute("UPDATE tasks SET project_id = ? WHERE parent_id = ?",
                         (data["project_id"], task_id))
        if changed:
            text = conn.execute("SELECT text FROM tasks WHERE id = ?", (task_id,)).fetchone()[0]
            activity_store.log(conn, "updated", TASK, task_id, text,
                               activity_store.changes(before, data, CHANGE_LABELS))
        return changed


def subtasks(task_id, db_path=None):
    with closing(connect(db_path)) as conn:
        rows = conn.execute(_SELECT + " WHERE t.parent_id = ? AND t.archived = 0 ORDER BY t.id",
                            (task_id,)).fetchall()
    return [_row(r) for r in rows]


def next_due(task, day=None):
    """The next date of a repeating task: after its due date and after today (so a task that
    is weeks late does not come back overdue). Monthly keeps its day: 31.1. → 28.2. → 31.3."""
    day = day or today()
    anchor = task.get("recur_anchor") or task.get("due_date") or day
    after = max(task.get("due_date") or day, day)
    start = date.fromisoformat(after) + timedelta(days=1)
    event = {"start_date": anchor, "recurrence": task["recurrence"]}
    return occurrences(event, start, start + timedelta(days=366 * 2))[0].isoformat()


def _create_next(task, db_path):
    """Follow-up of a finished repeating task: same details, open subtasks, tags."""
    from . import tag_store
    new_id = add_task(task["text"], db_path, description=task["description"], priority=task["priority"],
                      due_date=next_due(task), project_id=task["project_id"],
                      recurrence=task["recurrence"], category=task["category"],
                      recur_anchor=task.get("recur_anchor") or task.get("due_date") or today())
    tag_store.set_tags(TASK, new_id, ", ".join(tag_store.tags_for(TASK, task["id"], db_path)), db_path)
    for sub in subtasks(task["id"], db_path):
        add_task(sub["text"], db_path, description=sub["description"], priority=sub["priority"],
                 parent_id=new_id)
    update_task(task["id"], db_path, next_task_id=new_id)
    return new_id


def set_stage(task_id, stage, db_path=None):
    """Move on the board: 'offen', 'arbeit' or 'erledigt'."""
    task = get_task(task_id, db_path)
    if task is None:
        return
    if stage == "erledigt":
        if not task["done"]:
            set_done(task_id, True, db_path)
        return
    update_task(task_id, db_path, stage=stage)
    if task["done"]:
        set_done(task_id, False, db_path)


def set_done(task_id, done, db_path=None):
    stamp = now()
    before = get_task(task_id, db_path)
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            "UPDATE tasks SET done = ?, completed_at = ?, updated_at = ? WHERE id = ?",
            (1 if done else 0, stamp if done else None, stamp, task_id))
        if cur.rowcount:
            text = conn.execute("SELECT text FROM tasks WHERE id = ?", (task_id,)).fetchone()[0]
            activity_store.log(conn, "done" if done else "reopened", TASK, task_id, text)
    if (done and before and not before["done"] and before["recurrence"] != "none"
            and not before["next_task_id"]):              # reopen + tick again: no second copy
        _create_next(before, db_path)
    if done and cur.rowcount:
        events.emit("task_completed", {"task_id": task_id, "db_path": db_path})


def duplicate_task(task_id, db_path=None):
    """A fresh, open copy (same details, '(Kopie)' appended). Returns the new id."""
    task = get_task(task_id, db_path)
    if task is None:
        return None
    new_id = add_task(f"{task['text']} (Kopie)", db_path, description=task["description"],
                      priority=task["priority"], due_date=task["due_date"],
                      start_date=task["start_date"], project_id=task["project_id"],
                      parent_id=task["parent_id"], recurrence=task["recurrence"],
                      category=task["category"])
    for sub in subtasks(task_id, db_path):
        add_task(sub["text"], db_path, description=sub["description"], priority=sub["priority"],
                 due_date=sub["due_date"], parent_id=new_id)
    return new_id


def delete_task(task_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT text FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if row is None:
            return False
        undo.capture(conn, TASK, task_id, row[0], db_path)
        for sub in conn.execute("SELECT id FROM tasks WHERE parent_id = ?", (task_id,)).fetchall():
            dependency_store.forget(conn, "task", sub[0])
            forget(conn, TASK, sub[0])                     # the rows go with their parent (cascade)
        forget(conn, TASK, task_id)
        dependency_store.forget(conn, "task", task_id)
        conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        activity_store.log(conn, "deleted", TASK, task_id, row[0])
        return True
