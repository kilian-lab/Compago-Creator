"""Notifications: reminders, due tasks, deadlines and system alerts in one list.

Every notification may carry a `dedupe_key` ("event:3:2026-11-29"). A second add with
the same key is ignored, so a reminder never shows up twice, even across restarts.
Preferences (which categories, desktop pop-ups) live in settings ("notification_prefs").
"""

from contextlib import closing

from . import settings_store
from .database import connect, now

CATEGORIES = [("erinnerung", "Erinnerungen"), ("aufgabe", "Aufgaben"), ("projekt", "Projekte"),
              ("system", "System"), ("workflow", "Workflows"), ("erfolg", "Erfolge"), ("aufnahme", "Aufnahme")]
CATEGORY_LABEL = dict(CATEGORIES)
PREFS_KEY = "notification_prefs"
DEFAULT_PREFS = {"erinnerung": True, "aufgabe": True, "projekt": True, "system": True, "workflow": True, "erfolg": True, "aufnahme": True,
                 "toast": True, "desktop": False}


def prefs(db_path=None):
    stored = settings_store.get(PREFS_KEY, {}, db_path) or {}
    return {**DEFAULT_PREFS, **{k: bool(v) for k, v in stored.items() if k in DEFAULT_PREFS}}


def set_pref(key, value, db_path=None):
    if key not in DEFAULT_PREFS:
        raise ValueError(f"Unknown notification setting: {key}")
    current = prefs(db_path)
    current[key] = bool(value)
    settings_store.set(PREFS_KEY, current, db_path)
    return current


def add(category, title, db_path=None, body="", item_type=None, item_id=None, dedupe_key=None):
    """Create a notification. Returns its id, or None if switched off or already there."""
    if category not in CATEGORY_LABEL:
        raise ValueError(f"Unknown category: {category}")
    if not prefs(db_path).get(category, True):
        return None
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO notifications (category, title, body, item_type, item_id, "
            "dedupe_key, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (category, title, body or "", item_type, item_id, dedupe_key, now()))
        return cur.lastrowid if cur.rowcount else None


def get(notification_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notification_id,)).fetchone()
    return dict(row) if row else None


def list_notifications(db_path=None, unread_only=False, category=None, limit=200):
    sql, args, where = "SELECT * FROM notifications", [], ["hidden = 0"]
    if unread_only:
        where.append("read_at IS NULL")
    if category:
        where.append("category = ?")
        args.append(category)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def unread_count(db_path=None):
    with closing(connect(db_path)) as conn:
        return conn.execute("SELECT COUNT(*) FROM notifications WHERE read_at IS NULL AND hidden = 0").fetchone()[0]


def mark_read(notification_id, db_path=None, read=True):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE notifications SET read_at = ? WHERE id = ?",
                     (now() if read else None, notification_id))


def mark_all_read(db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("UPDATE notifications SET read_at = ? WHERE read_at IS NULL",
                            (now(),)).rowcount


def clear_read(db_path=None):
    """Hide read notifications from the list. The rows stay (hidden), so their reminder
    keys stay used and nothing pops up again."""
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("UPDATE notifications SET hidden = 1 WHERE read_at IS NOT NULL "
                            "AND hidden = 0").rowcount
