"""Phase 52: NodusOS is now called Compago – take the old data along on the first start.

Before: %APPDATA%\\NodusOS\\nodusos.db (+ backups/). Now: %APPDATA%\\Compago\\compago.db.
On the first start of Compago, when the new folder does not exist yet but the old one does:

  1. a backup of the old database (nodusos-v52-….db in the old backups/ folder),
  2. the whole old folder is copied into a temporary folder, the database via sqlite's
     backup API under its new name compago.db,
  3. the temporary folder becomes %APPDATA%\\Compago in one step.

The old folder is never changed or deleted (apart from the backup in 1.) – it stays as a
second safety copy. Old backups keep their name nodusos-….db; the backup list ignores the
prefix, so they can still be restored.

The Windows autostart entry "NodusOS" is moved to "Compago" (only if it was on). Both are
called from main.py only, never from MainWindow, so tests and screenshots leave the real
system alone.
"""

import os
import shutil
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

OLD_NAME, NEW_NAME = "NodusOS", "Compago"
OLD_DB, NEW_DB = "nodusos.db", "compago.db"


def _copy_db(source, target):
    """Consistent copy with sqlite's backup API (also takes along a -wal file). Kept here
    instead of storage.backup: this runs before the language is chosen, and backup translates."""
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)


def _appdata():
    base = os.environ.get("APPDATA")
    return Path(base) if base else None


def migrate_data(appdata=None):
    """Copy the old data folder once. Returns the new folder when it copied, else None."""
    if os.environ.get("COMPAGO_DB") or os.environ.get("NODUSOS_DB"):
        return None                                   # a chosen database: nothing to move
    base = Path(appdata) if appdata else _appdata()
    if base is None:
        return None
    old, new = base / OLD_NAME, base / NEW_NAME
    if new.exists() or not old.is_dir():
        return None
    old_db = old / OLD_DB
    if old_db.exists():                               # 1. backup first (shows up in the restore list)
        (old / "backups").mkdir(exist_ok=True)
        _copy_db(old_db, old / "backups" / f"nodusos-v52-{datetime.now():%Y%m%d-%H%M%S}.db")
    temp = base / (NEW_NAME + ".kopie")
    if temp.exists():
        shutil.rmtree(temp)                           # leftover of an interrupted earlier try
    # 2. everything except the live database files (those go through the backup API)
    shutil.copytree(old, temp, ignore=shutil.ignore_patterns(OLD_DB, OLD_DB + "-*"))
    if old_db.exists():
        _copy_db(old_db, temp / NEW_DB)
    temp.rename(new)                                  # 3. appears complete or not at all
    return new


def migrate_autostart():
    """Move the autostart value "NodusOS" to "Compago", and keep "Compago" pointing at the
    program as it is started now (the folder was renamed too). Returns True when it wrote."""
    if os.environ.get("COMPAGO_DB") or os.environ.get("NODUSOS_DB"):
        return False                                  # a test/demo run: never touch the real autostart
    from compago.system import autostart
    if not autostart.supported():
        return False
    reg = autostart._winreg()
    try:
        key = reg.OpenKey(reg.HKEY_CURRENT_USER, autostart.RUN_KEY, 0, reg.KEY_ALL_ACCESS)
    except OSError:
        return False
    with key:
        values = {}
        for name in (OLD_NAME, autostart.NAME):
            try:
                values[name] = reg.QueryValueEx(key, name)[0]
            except OSError:
                pass
        if not values:
            return False                              # autostart is off: leave it off
        wanted = autostart.command()
        if values.get(autostart.NAME) != wanted:
            reg.SetValueEx(key, autostart.NAME, 0, reg.REG_SZ, wanted)
        if OLD_NAME in values:
            reg.DeleteValue(key, OLD_NAME)
        return values.get(autostart.NAME) != wanted or OLD_NAME in values


def migrate():
    """Both steps; a failure must never stop the app from starting."""
    done = {}
    for name, step in (("data", migrate_data), ("autostart", migrate_autostart)):
        try:
            done[name] = step()
        except Exception as error:                    # noqa: BLE001
            import sys
            print(f"Übernahme von NodusOS ({name}) fehlgeschlagen:", error, file=sys.stderr)
            done[name] = None
    return done
