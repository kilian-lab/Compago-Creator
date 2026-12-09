"""Focus sessions: when you worked on what, for how long.

At most one session runs at a time (`active()`); starting a new one ends the old one.
Times are stored as UTC ISO text like everything else.
"""

from contextlib import closing
from datetime import datetime, timezone

from . import activity_store
from .database import connect, now


def _now():
    return datetime.now(timezone.utc)


def _parse(text):
    return datetime.fromisoformat(text) if text else None


def _row(r):
    d = dict(r)
    start, end = _parse(d["started_at"]), _parse(d["ended_at"])
    d["seconds"] = int(((end or _now()) - start).total_seconds())
    return d


def start(project_id=None, planned_minutes=None, db_path=None):
    """Start a session (ends a running one first). Returns its id."""
    stop(db_path=db_path)
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute("INSERT INTO focus_sessions (project_id, planned_minutes, started_at) "
                           "VALUES (?, ?, ?)", (project_id, planned_minutes, now()))
        name = conn.execute("SELECT name FROM projects WHERE id = ?", (project_id,)).fetchone() \
            if project_id else None
        activity_store.log(conn, "focus_started", "project" if project_id else "focus",
                           project_id, name[0] if name else "Fokus")
        return cur.lastrowid


def stop(session_id=None, db_path=None, note=""):
    """End the running session (or a given one). Returns the finished session or None."""
    current = get(session_id, db_path) if session_id else active(db_path)
    if current is None or current["ended_at"]:
        return None
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE focus_sessions SET ended_at = ?, note = ? WHERE id = ?",
                     (now(), note or "", current["id"]))
    return get(current["id"], db_path)


def get(session_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT s.*, p.name AS project_name FROM focus_sessions s "
                           "LEFT JOIN projects p ON p.id = s.project_id WHERE s.id = ?",
                           (session_id,)).fetchone()
    return _row(row) if row else None


def active(db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT s.*, p.name AS project_name FROM focus_sessions s "
                           "LEFT JOIN projects p ON p.id = s.project_id WHERE s.ended_at IS NULL "
                           "ORDER BY s.id DESC LIMIT 1").fetchone()
    return _row(row) if row else None


def sessions(db_path=None, since=None, project_id=None, limit=200):
    """Finished and running sessions, newest first. since: UTC ISO text."""
    sql, args, where = ("SELECT s.*, p.name AS project_name FROM focus_sessions s "
                        "LEFT JOIN projects p ON p.id = s.project_id"), [], []
    if since:
        where.append("s.started_at >= ?")
        args.append(since)
    if project_id is not None:
        where.append("s.project_id = ?")
        args.append(project_id)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY s.id DESC LIMIT ?"
    args.append(limit)
    with closing(connect(db_path)) as conn:
        return [_row(r) for r in conn.execute(sql, args)]


def delete(session_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM focus_sessions WHERE id = ?", (session_id,)).rowcount > 0
