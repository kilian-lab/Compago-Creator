"""Workspaces: named groups of apps, folders and URLs that start together.

The subtitle is kept in the database (as the brief asks) but always derived
from the items, e.g. "OBS Studio · Projekte". It is refreshed whenever items change.
"""

from contextlib import closing

from compago.i18n import tr

from .database import connect, now

# Phase 40: the very first workspaces fit what the user said they do ("Was machst du?").
# The names are German keys; they are stored in the language chosen at the first start.
STARTER_SETS = {
    "schule": ["Lernen", "Abgaben", "Recherche", "Fokus"],
    "arbeit": ["Tagesstart", "Meetings", "Tiefe Arbeit", "Fokus"],
    "selbststaendig": ["Kunden", "Verwaltung", "Akquise", "Fokus"],
    "kreativ": ["Aufnahme", "Schnitt", "Upload", "Fokus"],
    "allgemein": ["Tagesstart", "Tiefe Arbeit", "Lernen", "Fokus"],
}
# onboarding chip (German) or a word in the free text -> set; checked in this order
OCCUPATION_WORDS = [
    ("kreativ", ["Kreativ", "youtube", "video", "creator", "stream", "musik", "music", "design", "foto", "photo",
                 "künstler", "artist", "film", "podcast"]),
    ("selbststaendig", ["Selbstständig", "selbstständig", "selbststaendig", "freelance", "freiberuf", "gründer",
                        "founder", "firma", "unternehmer", "kunden"]),
    ("schule", ["Schule", "Studium", "schüler", "schueler", "student", "universit", "abitur", "azubi", "ausbildung"]),
    ("arbeit", ["Arbeit", "job", "büro", "office", "entwickl", "developer", "angestellt", "work"]),
]
DEFAULT_NAMES = STARTER_SETS["kreativ"]  # the set before Phase 40 (kept for reference)
DEFAULT_MIN_FREE = {"Aufnahme": 50.0}   # recordings need space: warn below 50 GB
EMPTY_SUBTITLE = "Noch leer – Apps hinzufügen"
MAX_WORKSPACES = 8
KINDS = ("app", "folder", "url")


def starter_set(occupation):
    """Which STARTER_SETS key fits the onboarding answer (chips in any language, or free text)."""
    text = (occupation or "").lower()
    if not text.strip():
        return "allgemein"
    for key, words in OCCUPATION_WORDS:
        for word in words:
            if word.lower() in text or (word[:1].isupper() and tr(word).lower() in text):
                return key
    return "allgemein"


def ensure_defaults(db_path=None, occupation=None):
    """Create the four starter workspaces once (first run). They start without items.

    `occupation` defaults to the saved profile's answer. A flag in `meta` remembers that
    this happened, so deleting all workspaces later does not bring the defaults back.
    """
    if occupation is None:
        from . import profile_store
        occupation = (profile_store.load_profile(db_path) or {}).get("occupation", "")
    names = STARTER_SETS[starter_set(occupation)]
    with closing(connect(db_path)) as conn, conn:
        if conn.execute("SELECT 1 FROM meta WHERE key = 'workspaces_seeded'").fetchone():
            return False
        for position, name in enumerate(names):
            conn.execute(
                "INSERT INTO workspaces (name, subtitle, position, min_free_gb) VALUES (?, ?, ?, ?)",
                (tr(name), EMPTY_SUBTITLE, position, DEFAULT_MIN_FREE.get(name)),
            )
        conn.execute("INSERT INTO meta (key, value) VALUES ('workspaces_seeded', '1')")
        return True


def list_workspaces(db_path=None):
    """All workspaces in display order, each with its `items` list."""
    with closing(connect(db_path)) as conn:
        spaces = [dict(r) for r in conn.execute(
            "SELECT * FROM workspaces ORDER BY position, id")]
        for ws in spaces:
            ws["items"] = [dict(r) for r in conn.execute(
                "SELECT * FROM workspace_items WHERE workspace_id = ? ORDER BY id", (ws["id"],))]
    return spaces


def get_workspace(workspace_id, db_path=None):
    for ws in list_workspaces(db_path):
        if ws["id"] == workspace_id:
            return ws
    return None


def add_workspace(name, db_path=None):
    """Append a new empty workspace; returns its id (None if the limit is reached)."""
    with closing(connect(db_path)) as conn, conn:
        count = conn.execute("SELECT COUNT(*) FROM workspaces").fetchone()[0]
        if count >= MAX_WORKSPACES:
            return None
        cur = conn.execute(
            "INSERT INTO workspaces (name, subtitle, position) VALUES (?, ?, ?)",
            (name, EMPTY_SUBTITLE, count),
        )
        return cur.lastrowid


def rename_workspace(workspace_id, name, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE workspaces SET name = ? WHERE id = ?", (name, workspace_id))


def set_min_free(workspace_id, gigabytes, db_path=None):
    """None or 0 switches the disk-space check off."""
    value = gigabytes if gigabytes else None
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE workspaces SET min_free_gb = ? WHERE id = ?", (value, workspace_id))


def delete_workspace(workspace_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM workspaces WHERE id = ?", (workspace_id,))


def add_item(workspace_id, kind, name, path, db_path=None):
    if kind not in KINDS:
        raise ValueError(f"Unknown item kind: {kind}")
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT INTO workspace_items (workspace_id, kind, name, path) VALUES (?, ?, ?, ?)",
            (workspace_id, kind, name, str(path)),
        )
        _refresh_subtitle(conn, workspace_id)
        return cur.lastrowid


def remove_item(item_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute(
            "SELECT workspace_id FROM workspace_items WHERE id = ?", (item_id,)).fetchone()
        conn.execute("DELETE FROM workspace_items WHERE id = ?", (item_id,))
        if row:
            _refresh_subtitle(conn, row["workspace_id"])


def subtitle_for(names):
    return " · ".join(names) if names else EMPTY_SUBTITLE


def _refresh_subtitle(conn, workspace_id):
    names = [r["name"] for r in conn.execute(
        "SELECT name FROM workspace_items WHERE workspace_id = ? ORDER BY id", (workspace_id,))]
    conn.execute("UPDATE workspaces SET subtitle = ? WHERE id = ?",
                 (subtitle_for(names), workspace_id))


# --- work modes (Phase 34): a workspace can belong to a project, track time, start focus --------
def set_link(workspace_id, project_id=None, track_time=True, focus_minutes=None, db_path=None):
    """Project (None = none), time tracking on/off, focus minutes (None/0 = no focus session)."""
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE workspaces SET project_id = ?, track_time = ?, focus_minutes = ? WHERE id = ?",
                     (project_id or None, 1 if track_time else 0, focus_minutes or None, workspace_id))


def mark_used(workspace_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE workspaces SET last_used_at = ? WHERE id = ?", (now(), workspace_id))


def can_start(workspace):
    """Something to do when "Starten" is pressed: programs, a project or a focus session."""
    return bool(workspace["items"] or workspace.get("project_id") or workspace.get("focus_minutes"))


def stats(workspace, db_path=None):
    """Real numbers for the card: open tasks and the next deadline of its project, time today."""
    from datetime import datetime, timezone
    out = {"open_tasks": 0, "next_due": None, "seconds_today": 0, "project_name": None}
    midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    with closing(connect(db_path)) as conn:
        project_id = workspace.get("project_id")
        if project_id:
            row = conn.execute("SELECT name FROM projects WHERE id = ? AND archived = 0", (project_id,)).fetchone()
            out["project_name"] = row[0] if row else None
            row = conn.execute("SELECT COUNT(*), MIN(due_date) FROM tasks WHERE project_id = ? AND done = 0 "
                               "AND archived = 0", (project_id,)).fetchone()
            out["open_tasks"], out["next_due"] = row[0], row[1]
        for start, end in conn.execute("SELECT started_at, ended_at FROM time_entries WHERE workspace_id = ? "
                                       "AND started_at >= ?",
                                       (workspace["id"], midnight.astimezone(timezone.utc).isoformat(
                                           timespec="seconds"))):
            stop = datetime.fromisoformat(end) if end else datetime.now(timezone.utc)
            out["seconds_today"] += max(0, int((stop - datetime.fromisoformat(start)).total_seconds()))
    return out
