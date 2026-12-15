"""Activity log: what was created, changed, finished or deleted, and when.

Stores call `log(conn, …)` inside their own transaction, so the log never claims
something that was rolled back.
"""

from contextlib import closing
from functools import lru_cache

from .database import connect, now

MAX_ROWS = 20000           # older rows are trimmed now and then


def log(conn, action, item_type, item_id, title="", detail=""):
    conn.execute("INSERT INTO activity (at, action, item_type, item_id, title, detail) VALUES (?, ?, ?, ?, ?, ?)",
                 (now(), action, item_type, item_id, title or "", detail or ""))
    row_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
    if row_id % 200 == 0:
        conn.execute("DELETE FROM activity WHERE id <= ?", (row_id - MAX_ROWS,))


@lru_cache(maxsize=65536)          # v0.67.16: Verlauf asked 10 000 times per fill (60 ms)
def local_day(stamp):
    """Local date ('YYYY-MM-DD') of a stored UTC timestamp."""
    from datetime import datetime
    return datetime.fromisoformat(stamp).astimezone().date().isoformat()


@lru_cache(maxsize=65536)
def local_time(stamp):
    from datetime import datetime
    return f"{datetime.fromisoformat(stamp).astimezone():%d.%m.%Y %H:%M}"


def changes(before, after, labels, show=lambda key, value: value):
    """'Status: Idee → Aktiv; Deadline: – → 2027-01-05' for the changed fields in `labels`."""
    out = []
    for key, text in labels.items():
        if key in after and before[key] != after[key]:
            old, new = show(key, before[key]), show(key, after[key])
            out.append(f"{text}: {old if old not in (None, '') else '–'} → {new if new not in (None, '') else '–'}")
    return "; ".join(out)


def recent(limit=20, item_type=None, item_id=None, db_path=None):
    """Newest first. Optionally only one item type, or one item."""
    sql, args = "SELECT * FROM activity", []
    where = []
    if item_type:
        where.append("item_type = ?")
        args.append(item_type)
    if item_id is not None:
        where.append("item_id = ?")
        args.append(item_id)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def since(day, db_path=None):
    """Timestamps of everything from the day before `day` on (callers count local days)."""
    from datetime import timedelta
    with closing(connect(db_path)) as conn:
        return [r[0] for r in conn.execute("SELECT at FROM activity WHERE at >= ?",
                                           ((day - timedelta(days=1)).isoformat(),))]
