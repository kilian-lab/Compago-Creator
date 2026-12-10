"""The one SQLite database file.

Every store module opens the database through `connect()`. It also brings the schema
up to date with the numbered migrations in `migrations.py`, so the file is always
complete, no matter which part of the app touches it first. When nothing is pending,
the check costs one small query.
"""

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from . import migrations


def default_db_path():
    """Where the database lives.

    1. The COMPAGO_DB environment variable, if set (used for screenshots/demos,
       so the user's real data is never touched).
    2. Otherwise compago.db in the data folder of this system (system/desktop.py):
       %APPDATA%\\Compago on Windows, ~/.local/share/Compago on Linux,
       ~/Library/Application Support/Compago on macOS.
    Before v0.65, Linux and macOS used ~/.compago; a database still there is used as it is.
    """
    override = os.environ.get("COMPAGO_DB")
    if override:
        return Path(override)
    from ..system.desktop import WINDOWS, data_dir
    if not WINDOWS and not os.environ.get("APPDATA"):
        old = Path.home() / ".compago" / "compago.db"
        if old.exists():
            return old
    base = os.environ.get("APPDATA")
    folder = Path(base) / "Compago" if base else data_dir()
    return folder / "compago.db"


def connect(db_path=None):
    """Open the database (creating its folder and tables if needed)."""
    path = Path(db_path if db_path is not None else default_db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row      # rows behave like dicts: row["name"]
    conn.execute("PRAGMA foreign_keys = ON")   # deleting a workspace deletes its items
    try:
        migrations.migrate(conn, path)
    except Exception:
        conn.close()
        raise
    return conn


def change_stamp(db_path=None):
    """Changes whenever something was written to the database file (its size and time of
    last change, also of a -wal/-journal file next to it). Pages use it to skip rebuilding
    their lists when nothing changed since they were last shown."""
    path = Path(db_path if db_path is not None else default_db_path())
    stamp = []
    for candidate in (path, path.with_name(path.name + "-wal"), path.with_name(path.name + "-journal")):
        try:
            st = candidate.stat()
        except OSError:
            stamp.append(None)
            continue
        stamp.append((st.st_mtime_ns, st.st_size))
    return tuple(stamp)


def now():
    """Current time as ISO text (UTC), e.g. '2026-11-28T19:54:23+00:00'."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
