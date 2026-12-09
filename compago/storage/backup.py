"""Backups of the database file: make one now, one automatically per day, restore, check.

All copies live in `backups/` next to the database (by default: %APPDATA%\\Compago\\backups).
Copies are made with SQLite's own backup function, so they are consistent even while the
app has the database open. Nothing leaves the PC.

File names say what made them:
  compago-manuell-20261129-201500.db       "Jetzt sichern"
  compago-auto-20261129-090000.db          first start of the day (the newest 14 are kept)
  compago-vor-wiederherstellung-….db       the state just before a restore (so it can be undone)
  compago-v12-20261129-….db                made by a schema migration (migrations.py)
"""

import re
import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from . import migrations, undo
from .database import default_db_path
from compago.i18n import tr

KEEP_AUTO = 14
KINDS = {"manuell": tr("Von Hand"), "auto": tr("Automatisch (täglich)"),
         "vor-wiederherstellung": tr("Vor einer Wiederherstellung"), "migration": tr("Vor einem Update")}
_NAME = re.compile(r"-(manuell|auto|vor-wiederherstellung|v\d+)-(\d{8})-(\d{6})(?:-\d+)?\.db$")


def _db(db_path):
    return Path(db_path if db_path is not None else default_db_path())


def folder(db_path=None):
    return _db(db_path).parent / "backups"


def _copy(source, target):
    """Consistent copy with sqlite3's backup API (works while other connections are open)."""
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)


def create(db_path=None, kind="manuell"):
    """Copy the database now. Returns the backup's path (None if there is no database yet)."""
    db = _db(db_path)
    if not db.exists():
        return None
    out = folder(db_path)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = out / f"{db.stem}-{kind}-{stamp}.db"
    n = 1
    while target.exists():
        target = out / f"{db.stem}-{kind}-{stamp}-{n}.db"
        n += 1
    _copy(db, target)
    return target


def list_backups(db_path=None):
    """Newest first: dicts with path, name, kind, kind_label, created (datetime), size (bytes)."""
    out = []
    base = folder(db_path)
    if not base.exists():
        return out
    for path in base.glob("*.db"):
        m = _NAME.search(path.name)
        if not m:
            continue
        kind = "migration" if m.group(1).startswith("v") else m.group(1)
        created = datetime.strptime(m.group(2) + m.group(3), "%Y%m%d%H%M%S")
        out.append({"path": path, "name": path.name, "kind": kind, "kind_label": KINDS[kind],
                    "created": created, "size": path.stat().st_size})
    out.sort(key=lambda b: (b["created"], b["name"]), reverse=True)
    return out


def auto_daily(db_path=None, today=None, keep=KEEP_AUTO):
    """At most one automatic backup per day; keeps the newest `keep`. Returns the new path or None."""
    today = today or date.today()
    backups = list_backups(db_path)
    made = None
    if not any(b["kind"] == "auto" and b["created"].date() == today for b in backups):
        made = create(db_path, "auto")
        backups = list_backups(db_path)
    for old in [b for b in backups if b["kind"] == "auto"][keep:]:
        old["path"].unlink(missing_ok=True)          # only our own automatic copies are pruned
    return made


def check(path):
    """Is this a healthy Compago database? Returns (ok, text, schema_version)."""
    path = Path(path)
    if not path.exists():
        return False, tr("Datei nicht gefunden."), None
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
            result = conn.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                return False, tr("Datei ist beschädigt: {error}", error=result), None
            broken = conn.execute("PRAGMA foreign_key_check").fetchall()
            version = migrations.current_version(conn)
            tables = conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' "
                                  "AND name NOT LIKE 'sqlite_%'").fetchone()[0]
    except sqlite3.DatabaseError as error:
        return False, tr("Keine lesbare Datenbank ({error}).", error=error), None
    if not tables:
        return False, tr("Die Datei enthält keine Tabellen."), version
    if version > migrations.LATEST:
        return False, tr("Diese Sicherung stammt aus einer neueren Compago-Version (Stand {version}, diese Version kennt {latest}).",
                      version=version, latest=migrations.LATEST), version
    text = tr("In Ordnung · Datenstand {version}", version=version)
    if broken:
        text += " · " + tr("{n} Verweise ins Leere (werden beim Öffnen nicht repariert)", n=len(broken))
    return True, text, version


def restore(backup_path, db_path=None):
    """Replace the database with a backup. The current state is saved first
    ("vor-wiederherstellung"), so a restore can itself be undone. Returns that safety copy.
    Raises ValueError if the backup is not healthy (then nothing is changed)."""
    ok, text, _ = check(backup_path)
    if not ok:
        raise ValueError(text)
    db = _db(db_path)
    safety = create(db_path, "vor-wiederherstellung")
    db.parent.mkdir(parents=True, exist_ok=True)
    _copy(backup_path, db)
    undo.clear(db_path)
    with closing(sqlite3.connect(db)) as conn:          # an older backup gets the newer schema
        migrations.migrate(conn, None)
    return safety


def save_copy(target, db_path=None):
    """Export a copy to a place the user picks (e.g. a USB stick)."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    _copy(_db(db_path), target)
    return target


def summary(db_path=None):
    """Numbers for the page header: database size, how many backups, newest backup."""
    db = _db(db_path)
    backups = list_backups(db_path)
    return {"path": db, "size": db.stat().st_size if db.exists() else 0, "count": len(backups),
            "newest": backups[0] if backups else None,
            "total_size": sum(b["size"] for b in backups)}
