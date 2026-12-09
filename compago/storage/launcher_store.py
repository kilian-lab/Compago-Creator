"""Quick-start launchers: a name and a path to a program, shortcut or folder."""

from contextlib import closing

from .database import connect


def list_launchers(db_path=None):
    with closing(connect(db_path)) as conn:
        rows = conn.execute("SELECT * FROM launchers ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def add_launcher(name, path, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute("INSERT INTO launchers (name, path) VALUES (?, ?)", (name, str(path)))
        return cur.lastrowid


def delete_launcher(launcher_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM launchers WHERE id = ?", (launcher_id,))
