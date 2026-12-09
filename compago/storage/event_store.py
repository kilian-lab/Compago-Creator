"""Calendar events (appointments). Task and project deadlines are NOT copied here; the
calendar reads them from their own tables (core/calendar.entries)."""

import re
from contextlib import closing

from ..core.dates import clean_date
from . import activity_store
from .database import connect, now
from .entities import EVENT, forget, update_row

FIELDS = ("title", "description", "start_date", "start_time", "end_time", "recurrence",
          "recur_until", "reminder_minutes", "project_id", "task_id")
RECURRENCES = ("none", "daily", "weekly", "monthly", "yearly")
TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _clean(fields):
    out = dict(fields)
    if "title" in out:
        out["title"] = (out["title"] or "").strip()
        if not out["title"]:
            raise ValueError("An event needs a title")
    if "start_date" in out:
        out["start_date"] = clean_date(out["start_date"])
        if not out["start_date"]:
            raise ValueError("An event needs a date")
    if "recur_until" in out:
        out["recur_until"] = clean_date(out["recur_until"])
    for key in ("start_time", "end_time"):
        if key in out:
            out[key] = out[key] or None
            if out[key] and not TIME.match(out[key]):
                raise ValueError(f"{key} must be HH:MM")
    if "recurrence" in out:
        out["recurrence"] = out["recurrence"] or "none"
        if out["recurrence"] not in RECURRENCES:
            raise ValueError(f"Unknown recurrence: {out['recurrence']}")
    for key in ("project_id", "task_id"):
        if key in out and out[key] in ("", 0):
            out[key] = None
    if out.get("start_time") and out.get("end_time") and out["end_time"] < out["start_time"]:
        raise ValueError("end_time is before start_time")
    return out


def add_event(title, start_date, db_path=None, **fields):
    data = _clean({"title": title, "start_date": start_date, **fields})
    stamp = now()
    names = [n for n in FIELDS if n in data]
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            f"INSERT INTO events ({', '.join(names)}, created_at, updated_at) "
            f"VALUES ({', '.join('?' * len(names))}, ?, ?)", [data[n] for n in names] + [stamp, stamp])
        activity_store.log(conn, "created", EVENT, cur.lastrowid, data["title"])
        return cur.lastrowid


def get_event(event_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
    return dict(row) if row else None


def list_events(db_path=None, start=None, end=None, project_id=None):
    """Events that can occur in [start, end] (repeating ones started before `end`)."""
    sql, args, where = "SELECT * FROM events", [], []
    if end:
        where.append("start_date <= ?")
        args.append(clean_date(end))
    if start:
        where.append("(recurrence != 'none' AND (recur_until IS NULL OR recur_until >= ?) "
                     "OR start_date >= ?)")
        args += [clean_date(start)] * 2
    if project_id is not None:
        where.append("project_id = ?")
        args.append(project_id)
    if where:
        sql += " WHERE " + " AND ".join(where)
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY start_date, start_time", args)]


def update_event(event_id, db_path=None, **fields):
    data = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        current = conn.execute("SELECT start_time, end_time FROM events WHERE id = ?", (event_id,)).fetchone()
        if current is None:
            return False
        start = data.get("start_time", current["start_time"])
        end = data.get("end_time", current["end_time"])
        if start and end and end < start:
            raise ValueError("end_time is before start_time")
        return update_row(conn, "events", event_id, data, FIELDS, now())


def move_event(event_id, new_date, db_path=None):
    """Drag & drop: put the event (series start) on another day."""
    return update_event(event_id, db_path, start_date=new_date)


def delete_event(event_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT title FROM events WHERE id = ?", (event_id,)).fetchone()
        if row is None:
            return False
        forget(conn, EVENT, event_id)
        conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
        activity_store.log(conn, "deleted", EVENT, event_id, row[0])
        return True
