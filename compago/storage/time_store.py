"""Time tracking: timer runs and manual entries per project/task.

At most one timer runs (`running()`); starting a new one stops the old one.
Reports also count Focus sessions (they are time spent, too), marked as source "Fokus".
"""

from contextlib import closing
from datetime import datetime, timedelta, timezone

from .database import connect, now


def _utc(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _row(r):
    d = dict(r)
    start = datetime.fromisoformat(d["started_at"])
    end = datetime.fromisoformat(d["ended_at"]) if d["ended_at"] else datetime.now(timezone.utc)
    d["seconds"] = max(int((end - start).total_seconds()), 0)
    d["running"] = d["ended_at"] is None
    return d


_SELECT = ("SELECT e.*, p.name AS project_name, t.text AS task_text FROM time_entries e "
           "LEFT JOIN projects p ON p.id = e.project_id LEFT JOIN tasks t ON t.id = e.task_id")


def start(project_id=None, task_id=None, note="", db_path=None, workspace_id=None):
    """Start the timer (stops a running one). `workspace_id`: started by a Home workspace."""
    stop(db_path)
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("INSERT INTO time_entries (project_id, task_id, note, started_at, source, workspace_id) "
                            "VALUES (?, ?, ?, ?, 'timer', ?)",
                            (project_id, task_id, note or "", now(), workspace_id)).lastrowid


def stop(db_path=None):
    """Stop the running timer. Returns the finished entry or None."""
    current = running(db_path)
    if current is None:
        return None
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE time_entries SET ended_at = ? WHERE id = ?", (now(), current["id"]))
    return get(current["id"], db_path)


def running(db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute(_SELECT + " WHERE e.ended_at IS NULL ORDER BY e.id DESC LIMIT 1").fetchone()
    return _row(row) if row else None


def get(entry_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute(_SELECT + " WHERE e.id = ?", (entry_id,)).fetchone()
    return _row(row) if row else None


def add_manual(started, ended, db_path=None, project_id=None, task_id=None, note=""):
    """A manual entry; started/ended are local datetimes. Raises if the end is not after the start."""
    if ended <= started:
        raise ValueError("Das Ende muss nach dem Start liegen")
    if ended - started > timedelta(hours=24):
        raise ValueError("Ein Eintrag darf höchstens 24 Stunden lang sein")
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("INSERT INTO time_entries (project_id, task_id, note, started_at, ended_at, source) "
                            "VALUES (?, ?, ?, ?, ?, 'manual')",
                            (project_id, task_id, note or "", _utc(started), _utc(ended))).lastrowid


def update_note(entry_id, note, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE time_entries SET note = ? WHERE id = ?", (note or "", entry_id))


def delete(entry_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM time_entries WHERE id = ?", (entry_id,)).rowcount > 0


def entries(db_path=None, since=None, until=None, project_id=None, include_focus=True):
    """Entries in [since, until) (local datetimes), newest first; focus sessions included."""
    where, args = [], []
    if since:
        where.append("e.started_at >= ?")
        args.append(_utc(since))
    if until:
        where.append("e.started_at < ?")
        args.append(_utc(until))
    if project_id is not None:
        where.append("e.project_id = ?")
        args.append(project_id)
    sql = _SELECT + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY e.started_at DESC"
    with closing(connect(db_path)) as conn:
        out = [_row(r) for r in conn.execute(sql, args)]
        if include_focus:
            fsql = ("SELECT s.id, s.project_id, NULL AS task_id, NULL AS workspace_id, s.note, s.started_at, s.ended_at, 'focus' AS source, "
                    "p.name AS project_name, NULL AS task_text FROM focus_sessions s "
                    "LEFT JOIN projects p ON p.id = s.project_id")
            fwhere = [w.replace("e.", "s.") for w in where]
            if fwhere:
                fsql += " WHERE " + " AND ".join(fwhere)
            out += [dict(_row(r), focus=True) for r in conn.execute(fsql, args)]
    out.sort(key=lambda e: e["started_at"], reverse=True)
    return out
