"""Projects: a name, a status, an optional deadline, and the tasks/notes that belong to it.

Progress is not stored. It is counted from the project's tasks whenever projects
are read, so it can never be out of date.
"""

from contextlib import closing

from ..core.dates import clean_date
from . import activity_store, dependency_store, events
from .database import connect, now
from .entities import PROJECT, forget, update_row

STATUSES = ("idee", "aktiv", "pausiert", "fertig")
STATUS_LABEL = {"idee": "Idee", "aktiv": "Aktiv", "pausiert": "Pausiert", "fertig": "Fertig"}
FIELDS = ("name", "description", "status", "priority", "deadline", "color", "archived",
          "category", "icon", "cover")
CHANGE_LABELS = {"name": "Name", "status": "Status", "priority": "Priorität", "deadline": "Deadline",
                 "category": "Kategorie", "description": "Beschreibung"}

_SELECT = """
    SELECT p.*,
           (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.archived = 0) AS task_total,
           (SELECT COUNT(*) FROM tasks t WHERE t.project_id = p.id AND t.archived = 0
                                         AND t.done = 1) AS task_done,
           (SELECT COUNT(*) FROM notes n WHERE n.project_id = p.id AND n.archived = 0) AS note_count
    FROM projects p
"""


def _clean(fields):
    out = dict(fields)
    if "name" in out:
        out["name"] = (out["name"] or "").strip()
        if not out["name"]:
            raise ValueError("A project needs a name")
    if "status" in out and out["status"] not in STATUSES:
        raise ValueError(f"Unknown status: {out['status']}")
    if "priority" in out:
        out["priority"] = int(out["priority"] or 0)
        if not 0 <= out["priority"] <= 3:
            raise ValueError("priority must be 0..3")
    if "deadline" in out:
        out["deadline"] = clean_date(out["deadline"])
    if "archived" in out:
        out["archived"] = 1 if out["archived"] else 0
    return out


def _row(r):
    d = dict(r)
    d["archived"] = bool(d["archived"])
    total, done = d.get("task_total", 0), d.get("task_done", 0)
    d["progress"] = (done / total) if total else 0.0
    return d


def add_project(name, db_path=None, **fields):
    data = _clean({"name": name, **fields})
    stamp = now()
    names = ["name", "description", "status", "priority", "deadline", "color", "category", "icon", "cover"]
    values = [data.get("name"), data.get("description", ""), data.get("status", "aktiv"),
              data.get("priority", 0), data.get("deadline"), data.get("color"),
              data.get("category", ""), data.get("icon", ""), data.get("cover", "")]
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            f"INSERT INTO projects ({', '.join(names)}, created_at, updated_at) "
            f"VALUES ({', '.join('?' * len(names))}, ?, ?)", values + [stamp, stamp])
        activity_store.log(conn, "created", PROJECT, cur.lastrowid, data["name"])
        project_id = cur.lastrowid
    events.emit("project_created", {"project_id": project_id, "db_path": db_path})
    return project_id


def get_project(project_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute(_SELECT + " WHERE p.id = ?", (project_id,)).fetchone()
    return _row(row) if row else None


def list_projects(db_path=None, archived=False, status=None):
    """Active (not archived) projects by default; archived=True lists only the archive,
    archived=None lists all. Deadline first (soonest), then name."""
    sql, args, where = _SELECT, [], []
    if archived is not None:
        where.append("p.archived = ?")
        args.append(1 if archived else 0)
    if status:
        where.append("p.status = ?")
        args.append(status)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY p.deadline IS NULL, p.deadline, p.name COLLATE NOCASE"
    with closing(connect(db_path)) as conn:
        return [_row(r) for r in conn.execute(sql, args)]


def update_project(project_id, db_path=None, **fields):
    data = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        before = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        changed = update_row(conn, "projects", project_id, data, FIELDS, now())
        if changed:
            name = conn.execute("SELECT name FROM projects WHERE id = ?", (project_id,)).fetchone()[0]
            action = "archived" if data.get("archived") == 1 else (
                "restored" if data.get("archived") == 0 else "updated")
            show = {"status": lambda v: STATUS_LABEL[v], "description": lambda v: "Text" if v else ""}
            detail = activity_store.changes(before, data, CHANGE_LABELS, lambda k, v: show.get(k, lambda x: x)(v))
            activity_store.log(conn, action, PROJECT, project_id, name, detail)
    if changed and before and "status" in data and data["status"] != before["status"]:
        events.emit("project_status_changed", {"project_id": project_id, "old": before["status"],
                                               "new": data["status"], "db_path": db_path})
    return changed


def rename_project(project_id, name, db_path=None):
    return update_project(project_id, db_path, name=name)


def archive_project(project_id, archived=True, db_path=None):
    return update_project(project_id, db_path, archived=archived)


def delete_project(project_id, db_path=None):
    """Delete the project. Its tasks and notes stay and simply lose the project."""
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT name FROM projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            return False
        forget(conn, PROJECT, project_id)
        dependency_store.forget(conn, "project", project_id)
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        activity_store.log(conn, "deleted", PROJECT, project_id, row[0])
        return True
