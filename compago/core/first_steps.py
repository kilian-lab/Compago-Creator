"""Phase 40: "Erste Schritte" – what a new user does first, ticked off from real data.

`status(db_path)` returns [(key, title, hint, done)] in order. Nothing is ticked by hand:
a step counts as done as soon as the thing exists (a project, a task, a focus session …).
"""

from contextlib import closing

from compago.i18n import tr

STEPS = [  # key, title, hint (what the click does)
    ("language", "Sprache wählen", "Einstellungen → Allgemein → Sprache"),
    ("look", "Aussehen anpassen", "Darstellung: Stil, Akzentfarbe, Hintergrund"),
    ("project", "Erstes Projekt anlegen", "Ein Projekt bündelt Aufgaben, Notizen und Zeit"),
    ("task", "Erste Aufgabe anlegen", "Sie erscheint unter „Jetzt dran“"),
    ("workspace", "Einen Arbeitsbereich einrichten", "Auf einer Karte oben „Einrichten“ oder einen Vorschlag übernehmen"),
    ("blitz", "„Kurz notiert“ ausprobieren", "Etwas eintippen und Enter drücken"),
    ("focus", "Eine Fokus-Session starten", "25 Minuten ohne Ablenkung"),
]
BLITZ_KEY = "blitz_recent"     # same key as ui/home/work_cards.BLITZ_RECENT_KEY


def _exists(conn, sql):
    try:
        return conn.execute(sql).fetchone() is not None
    except Exception:                 # a table that is not there yet counts as "not done"
        return False


def done_keys(db_path=None):
    """The keys of the steps that are already done."""
    from ..storage import settings_store
    from ..storage.database import connect
    with closing(connect(db_path)) as conn:
        done = {
            "language": _exists(conn, "SELECT 1 FROM settings WHERE key = 'language'"),
            "look": _exists(conn, "SELECT 1 FROM settings WHERE key = 'appearance'"),
            "project": _exists(conn, "SELECT 1 FROM projects LIMIT 1"),
            "task": _exists(conn, "SELECT 1 FROM tasks LIMIT 1"),
            "workspace": _exists(conn, "SELECT 1 FROM workspace_items LIMIT 1"),
            "focus": _exists(conn, "SELECT 1 FROM focus_sessions LIMIT 1"),
        }
    done["blitz"] = bool(settings_store.get(BLITZ_KEY, [], db_path))
    return {k for k, v in done.items() if v}


def status(db_path=None):
    done = done_keys(db_path)
    return [(key, tr(title), tr(hint), key in done) for key, title, hint in STEPS]


def all_done(db_path=None):
    return len(done_keys(db_path)) == len(STEPS)
