"""Project milestones: the big steps of a project, with an optional date."""

from contextlib import closing

from ..core.dates import clean_date
from . import activity_store
from .database import connect, now
from .entities import PROJECT


def add(project_id, title, db_path=None, due_date=None):
    title = (title or "").strip()
    if not title:
        raise ValueError("A milestone needs a title")
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("INSERT INTO project_milestones (project_id, title, due_date, created_at) "
                            "VALUES (?, ?, ?, ?)", (project_id, title, clean_date(due_date), now())).lastrowid


def list_for(project_id, db_path=None):
    """Dated ones first (soonest first), then the rest."""
    with closing(connect(db_path)) as conn:
        return [dict(r, done=bool(r["done"])) for r in conn.execute(
            "SELECT * FROM project_milestones WHERE project_id = ? "
            "ORDER BY due_date IS NULL, due_date, id", (project_id,))]


def open_dated(db_path=None):
    """Open milestones with a date, in projects that are still going (for Home)."""
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT m.* FROM project_milestones m JOIN projects p ON p.id = m.project_id "
            "WHERE m.done = 0 AND m.due_date IS NOT NULL AND p.archived = 0 AND p.status != 'fertig'")]


def update(milestone_id, db_path=None, title=None, due_date=""):
    """due_date='' leaves the date alone, None removes it."""
    with closing(connect(db_path)) as conn, conn:
        if title is not None and title.strip():
            conn.execute("UPDATE project_milestones SET title = ? WHERE id = ?", (title.strip(), milestone_id))
        if due_date != "":
            conn.execute("UPDATE project_milestones SET due_date = ? WHERE id = ?",
                         (clean_date(due_date), milestone_id))


def set_done(milestone_id, done, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT project_id, title FROM project_milestones WHERE id = ?",
                           (milestone_id,)).fetchone()
        if row is None:
            return False
        conn.execute("UPDATE project_milestones SET done = ?, done_at = ? WHERE id = ?",
                     (1 if done else 0, now() if done else None, milestone_id))
        if done:
            activity_store.log(conn, "milestone", PROJECT, row["project_id"], row["title"])
        return True


def delete(milestone_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM project_milestones WHERE id = ?", (milestone_id,)).rowcount > 0
