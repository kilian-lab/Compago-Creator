"""Small key/value settings (values are stored as JSON text)."""

import json
from contextlib import closing

from .database import connect


def get(key, default=None, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except (TypeError, ValueError):
        return default


def set(key, value, db_path=None):  # noqa: A001  (shadows built-in only inside this module)
    with closing(connect(db_path)) as conn, conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )


def last_greeting(db_path=None):
    """The last shown (greeting_index, quote_index), or None."""
    value = get("last_greeting", None, db_path)
    if isinstance(value, list) and len(value) == 2:
        return tuple(value)
    return None


def remember_greeting(greeting_index, quote_index, db_path=None):
    set("last_greeting", [greeting_index, quote_index], db_path)
