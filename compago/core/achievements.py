"""Serien und Erfolge (Phase 47): a streak of days with a finished task, and milestones.

Developer, 05.12.2026: "Serien-Zähler und Erfolge … baue das alles ein". Pure counting from the
database plus one settings entry that remembers when each milestone was reached, so a
milestone stays reached (it is based on the *longest* streak and on totals that only grow).

The first check on a database records what is already reached *silently*: someone who has
used Compago for months does not get twenty pop-ups at once.
"""

from contextlib import closing
from datetime import datetime

from ..storage import settings_store
from ..storage.database import connect
from . import stats
from compago.i18n import tr

KEY = "achievements"                        # {achievement id: "YYYY-MM-DD"}
# kind -> thresholds. Each (kind, n) is one milestone with the id "kind:n".
LEVELS = {
    "tasks": (1, 10, 50, 100, 250, 500, 1000),
    "streak": (3, 7, 14, 30, 60, 100, 365),
    "videos": (1, 5, 10, 25, 50, 100),
    "focus": (1, 10, 50, 100, 250),
    "projects": (1, 5, 10, 25),
    "notes": (10, 50, 100, 500),
}


def _local_day(stamp):
    return datetime.fromisoformat(stamp).astimezone().date()


def facts(db_path=None, now=None):
    """The numbers the milestones are measured on, plus the current task streak."""
    today = (now or datetime.now()).date()
    with closing(connect(db_path)) as conn:
        done_days = {_local_day(r[0]) for r in conn.execute(
            "SELECT completed_at FROM tasks WHERE completed_at IS NOT NULL")}
        one = lambda sql: conn.execute(sql).fetchone()[0]        # noqa: E731
        values = {
            "tasks": one("SELECT COUNT(*) FROM tasks WHERE completed_at IS NOT NULL"),
            "videos": one("SELECT COUNT(*) FROM content_items WHERE kind = 'video' AND stage = 'Veröffentlicht'"),
            "focus": one("SELECT COUNT(*) FROM focus_sessions WHERE ended_at IS NOT NULL"),
            "projects": one("SELECT COUNT(*) FROM projects WHERE status = 'fertig'"),
            "notes": one("SELECT COUNT(*) FROM notes"),
        }
    values["streak"] = stats.longest_streak(done_days)
    values["current_streak"] = stats.streak(done_days, today)
    values["done_today"] = today in done_days
    return values


def title(kind, n):
    """The milestone's name, e.g. '10. Video veröffentlicht'."""
    if kind == "tasks":
        return tr("Erste Aufgabe erledigt") if n == 1 else tr("{n} Aufgaben erledigt", n=n)
    if kind == "streak":
        return tr("{n} Tage in Folge etwas erledigt", n=n)
    if kind == "videos":
        return tr("Erstes Video veröffentlicht") if n == 1 else tr("{n}. Video veröffentlicht", n=n)
    if kind == "focus":
        return tr("Erste Fokus-Session") if n == 1 else tr("{n} Fokus-Sessions geschafft", n=n)
    if kind == "projects":
        return tr("Erstes Projekt fertig") if n == 1 else tr("{n} Projekte abgeschlossen", n=n)
    return tr("{n} Notizen geschrieben", n=n)


def all_milestones(values, reached):
    """Every milestone in LEVELS order: dicts with id, kind, n, title, value, reached (date or None)."""
    out = []
    for kind, levels in LEVELS.items():
        for n in levels:
            mid = f"{kind}:{n}"
            out.append({"id": mid, "kind": kind, "n": n, "title": title(kind, n),
                        "value": min(values[kind], n), "reached": reached.get(mid)})
    return out


def next_goals(values, reached, limit=3):
    """The closest open milestone of each kind, nearest (by share done) first."""
    goals = []
    for kind, levels in LEVELS.items():
        nxt = next((n for n in levels if f"{kind}:{n}" not in reached), None)
        if nxt is not None:
            goals.append({"kind": kind, "n": nxt, "title": title(kind, nxt), "value": values[kind],
                          "share": min(values[kind] / nxt, 1.0)})
    goals.sort(key=lambda g: -g["share"])
    return goals[:limit]


def reached(db_path=None):
    stored = settings_store.get(KEY, None, db_path)
    return dict(stored) if isinstance(stored, dict) else {}


def check(db_path=None, now=None):
    """Record newly reached milestones; returns them (empty on the very first, silent check)."""
    now = now or datetime.now()
    stored = settings_store.get(KEY, None, db_path)
    first = not isinstance(stored, dict)
    known = {} if first else dict(stored)
    values = facts(db_path, now)
    new = []
    for kind, levels in LEVELS.items():
        for n in levels:
            mid = f"{kind}:{n}"
            if values[kind] >= n and mid not in known:
                known[mid] = now.date().isoformat()
                new.append({"id": mid, "kind": kind, "n": n, "title": title(kind, n)})
    if new or first:
        settings_store.set(KEY, known, db_path)
    return [] if first else new
