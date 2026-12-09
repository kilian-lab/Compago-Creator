"""Numbered schema migrations for the one SQLite file.

How it works:
- The table `schema_version` lists every migration that ran (number, name, time).
- `migrate(conn, path)` runs the missing ones in order, each in its own transaction.
  If one fails, its changes are rolled back and the error is raised. The earlier
  migrations stay applied.
- Before a migration touches a file that already holds tables, the file is copied to
  `<folder>/backups/<name>-v<old>-<time>.db`. So the user's data can always be restored.

Add a migration: write `_m<N>(conn)` below and append `(N, "what it does", _m<N>)`.
Never edit a migration that has shipped. Write a new one instead.
"""

import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


# --- 1: the tables Compago 0.1.0 had (created with IF NOT EXISTS, so old files pass) --
BASELINE = [
    """CREATE TABLE IF NOT EXISTS profile (
        id         INTEGER PRIMARY KEY CHECK (id = 1),
        name       TEXT,
        occupation TEXT,
        goals      TEXT,
        created_at TEXT,
        updated_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS content_items (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        title      TEXT NOT NULL,
        stage      TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS tasks (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        text       TEXT NOT NULL,
        done       INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS launchers (
        id   INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        path TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS workspaces (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        subtitle    TEXT NOT NULL DEFAULT '',
        position    INTEGER NOT NULL DEFAULT 0,
        min_free_gb REAL)""",
    """CREATE TABLE IF NOT EXISTS workspace_items (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        kind         TEXT NOT NULL CHECK (kind IN ('app', 'folder', 'url')),
        name         TEXT NOT NULL,
        path         TEXT NOT NULL)""",
    "CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)",
    "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)",
]


def _m1(conn):
    for statement in BASELINE:
        conn.execute(statement)


# --- 2: shared entities (projects, richer tasks, lists, notes, tags, links, activity) --
SHARED = [
    """CREATE TABLE projects (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        status      TEXT NOT NULL DEFAULT 'aktiv'
                    CHECK (status IN ('idee', 'aktiv', 'pausiert', 'fertig')),
        priority    INTEGER NOT NULL DEFAULT 0 CHECK (priority BETWEEN 0 AND 3),
        deadline    TEXT,                   -- 'YYYY-MM-DD' or NULL
        color       TEXT,
        archived    INTEGER NOT NULL DEFAULT 0,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL)""",
    """CREATE TABLE lists (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL,
        pinned     INTEGER NOT NULL DEFAULT 0,
        position   INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""",
    """CREATE TABLE list_items (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        list_id     INTEGER NOT NULL REFERENCES lists(id) ON DELETE CASCADE,
        text        TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        done        INTEGER NOT NULL DEFAULT 0,
        priority    INTEGER NOT NULL DEFAULT 0 CHECK (priority BETWEEN 0 AND 3),
        due_date    TEXT,
        position    INTEGER NOT NULL DEFAULT 0,
        task_id     INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
        project_id  INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL)""",
    """CREATE TABLE notes (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        title      TEXT NOT NULL,
        body       TEXT NOT NULL DEFAULT '',   -- Markdown
        folder     TEXT NOT NULL DEFAULT '',   -- '' = top level, 'Projekte/Solar' = subfolder
        pinned     INTEGER NOT NULL DEFAULT 0,
        favorite   INTEGER NOT NULL DEFAULT 0,
        archived   INTEGER NOT NULL DEFAULT 0,
        project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""",
    """CREATE TABLE note_folders (             -- folders that exist even while empty
        path       TEXT PRIMARY KEY,
        created_at TEXT NOT NULL)""",
    """CREATE TABLE tags (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
        created_at TEXT NOT NULL)""",
    """CREATE TABLE item_tags (                -- any item can carry tags
        tag_id    INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
        item_type TEXT NOT NULL,
        item_id   INTEGER NOT NULL,
        PRIMARY KEY (tag_id, item_type, item_id))""",
    """CREATE TABLE links (                    -- any item can point to any other item
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        source_type TEXT NOT NULL,
        source_id   INTEGER NOT NULL,
        target_type TEXT NOT NULL,
        target_id   INTEGER NOT NULL,
        kind        TEXT NOT NULL DEFAULT 'manual' CHECK (kind IN ('manual', 'wikilink')),
        created_at  TEXT NOT NULL,
        UNIQUE (source_type, source_id, target_type, target_id, kind))""",
    """CREATE TABLE activity (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        at        TEXT NOT NULL,
        action    TEXT NOT NULL,              -- 'created', 'updated', 'done', 'deleted' …
        item_type TEXT NOT NULL,
        item_id   INTEGER,
        title     TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX idx_tasks_project ON tasks(project_id)",
    "CREATE INDEX idx_tasks_due ON tasks(due_date)",
    "CREATE INDEX idx_notes_project ON notes(project_id)",
    "CREATE INDEX idx_notes_folder ON notes(folder)",
    "CREATE INDEX idx_list_items_list ON list_items(list_id)",
    "CREATE INDEX idx_item_tags_item ON item_tags(item_type, item_id)",
    "CREATE INDEX idx_links_source ON links(source_type, source_id)",
    "CREATE INDEX idx_links_target ON links(target_type, target_id)",
    "CREATE INDEX idx_activity_at ON activity(at)",
]

TASK_COLUMNS = [            # added to the existing tasks table, rows stay where they are
    ("description", "TEXT NOT NULL DEFAULT ''"),
    ("priority", "INTEGER NOT NULL DEFAULT 0"),
    ("due_date", "TEXT"),
    ("start_date", "TEXT"),
    ("project_id", "INTEGER REFERENCES projects(id) ON DELETE SET NULL"),
    ("completed_at", "TEXT"),
    ("archived", "INTEGER NOT NULL DEFAULT 0"),
    ("updated_at", "TEXT"),
]


def _m2(conn):
    for statement in SHARED[:1]:                 # projects first: tasks reference it
        conn.execute(statement)
    have = {row[1] for row in conn.execute("PRAGMA table_info(tasks)")}
    for name, decl in TASK_COLUMNS:
        if name not in have:
            conn.execute(f"ALTER TABLE tasks ADD COLUMN {name} {decl}")
    conn.execute("UPDATE tasks SET updated_at = created_at WHERE updated_at IS NULL")
    for statement in SHARED[1:]:
        conn.execute(statement)


# --- 3: Universal Inbox --------------------------------------------------------------
INBOX = [
    """CREATE TABLE inbox_items (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        kind           TEXT NOT NULL DEFAULT 'text'
                       CHECK (kind IN ('idee', 'link', 'text', 'datei')),
        title          TEXT NOT NULL,
        content        TEXT NOT NULL DEFAULT '',   -- the URL, file path or full text
        description    TEXT NOT NULL DEFAULT '',
        category       TEXT NOT NULL DEFAULT '',
        source         TEXT NOT NULL DEFAULT '',   -- where it was captured (Home, Inbox …)
        pinned         INTEGER NOT NULL DEFAULT 0,
        processed      INTEGER NOT NULL DEFAULT 0,
        archived       INTEGER NOT NULL DEFAULT 0,
        converted_type TEXT,                       -- what it became: note / task / project
        converted_id   INTEGER,
        created_at     TEXT NOT NULL,
        updated_at     TEXT NOT NULL)""",
    "CREATE INDEX idx_inbox_state ON inbox_items(archived, processed)",
]


def _m3(conn):
    for statement in INBOX:
        conn.execute(statement)


# --- 4: calendar events ---------------------------------------------------------------
EVENTS = [
    """CREATE TABLE events (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        start_date  TEXT NOT NULL,             -- 'YYYY-MM-DD'
        start_time  TEXT,                      -- 'HH:MM', NULL = all day
        end_time    TEXT,
        recurrence  TEXT NOT NULL DEFAULT 'none'
                    CHECK (recurrence IN ('none', 'daily', 'weekly', 'monthly', 'yearly')),
        recur_until TEXT,
        reminder_minutes INTEGER,              -- minutes before start, NULL = none
        project_id  INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        task_id     INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL)""",
    "CREATE INDEX idx_events_start ON events(start_date)",
]


def _m4(conn):
    for statement in EVENTS:
        conn.execute(statement)


# --- 5: notifications -------------------------------------------------------------------
NOTIFICATIONS = [
    """CREATE TABLE notifications (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        category   TEXT NOT NULL,               -- erinnerung, aufgabe, projekt, system …
        title      TEXT NOT NULL,
        body       TEXT NOT NULL DEFAULT '',
        item_type  TEXT,                        -- what clicking opens (event, task, project …)
        item_id    INTEGER,
        dedupe_key TEXT UNIQUE,                 -- the same reminder is never created twice
        created_at TEXT NOT NULL,
        read_at    TEXT,
        hidden     INTEGER NOT NULL DEFAULT 0)   -- cleared from the list, key stays used""",
    "CREATE INDEX idx_notifications_read ON notifications(read_at)",
]


def _m5(conn):
    for statement in NOTIFICATIONS:
        conn.execute(statement)


# --- 6: focus sessions ------------------------------------------------------------------
FOCUS = [
    """CREATE TABLE focus_sessions (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id      INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        planned_minutes INTEGER,                -- NULL = no timer, just count up
        started_at      TEXT NOT NULL,
        ended_at        TEXT,                   -- NULL = running
        note            TEXT NOT NULL DEFAULT '')""",
    "CREATE INDEX idx_focus_started ON focus_sessions(started_at)",
]


def _m6(conn):
    for statement in FOCUS:
        conn.execute(statement)


# --- 7: file collection -----------------------------------------------------------------
FILES = [
    """CREATE TABLE files (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        path        TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- the file stays where it is
        name        TEXT NOT NULL,
        category    TEXT NOT NULL DEFAULT 'Sonstiges',
        size        INTEGER,
        note        TEXT NOT NULL DEFAULT '',
        favorite    INTEGER NOT NULL DEFAULT 0,
        project_id  INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        last_opened TEXT,
        added_at    TEXT NOT NULL,
        updated_at  TEXT NOT NULL)""",
    "CREATE INDEX idx_files_project ON files(project_id)",
]


def _m7(conn):
    for statement in FILES:
        conn.execute(statement)


# --- 8: workflows ------------------------------------------------------------------------
WORKFLOWS = [
    """CREATE TABLE workflows (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        name           TEXT NOT NULL,
        enabled        INTEGER NOT NULL DEFAULT 1,
        trigger_type   TEXT NOT NULL DEFAULT 'manual',
        trigger_config TEXT NOT NULL DEFAULT '{}',     -- JSON
        steps          TEXT NOT NULL DEFAULT '[]',     -- JSON list of steps
        is_template    INTEGER NOT NULL DEFAULT 0,
        created_at     TEXT NOT NULL,
        updated_at     TEXT NOT NULL)""",
    """CREATE TABLE workflow_runs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        workflow_id INTEGER NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
        trigger     TEXT NOT NULL DEFAULT '',
        context     TEXT NOT NULL DEFAULT '{}',        -- JSON (to retry / resume)
        status      TEXT NOT NULL DEFAULT 'running'
                    CHECK (status IN ('running', 'waiting', 'ok', 'skipped', 'failed', 'cancelled')),
        step        INTEGER NOT NULL DEFAULT 0,        -- next step to run (resume)
        log         TEXT NOT NULL DEFAULT '',
        error       TEXT,
        started_at  TEXT NOT NULL,
        finished_at TEXT)""",
    "CREATE INDEX idx_runs_workflow ON workflow_runs(workflow_id)",
]


def _m8(conn):
    for statement in WORKFLOWS:
        conn.execute(statement)


# --- 9: Data Center -----------------------------------------------------------------------
DATASETS = [
    """CREATE TABLE datasets (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        name       TEXT NOT NULL,
        columns    TEXT NOT NULL DEFAULT '[]',      -- JSON [{"name", "type"}]
        project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""",
    """CREATE TABLE dataset_rows (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
        data       TEXT NOT NULL DEFAULT '{}',      -- JSON {column: value}
        created_at TEXT NOT NULL)""",
    "CREATE INDEX idx_dataset_rows ON dataset_rows(dataset_id)",
]


def _m9(conn):
    for statement in DATASETS:
        conn.execute(statement)


# --- 10: goals -----------------------------------------------------------------------------
GOALS = [
    """CREATE TABLE goals (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        description TEXT NOT NULL DEFAULT '',
        deadline    TEXT,
        status      TEXT NOT NULL DEFAULT 'aktiv'
                    CHECK (status IN ('aktiv', 'pausiert', 'erreicht', 'aufgegeben')),
        achieved_at TEXT,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL)""",
    """CREATE TABLE goal_milestones (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        goal_id    INTEGER NOT NULL REFERENCES goals(id) ON DELETE CASCADE,
        title      TEXT NOT NULL,
        due_date   TEXT,
        done       INTEGER NOT NULL DEFAULT 0,
        done_at    TEXT,
        position   INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL)""",
]


def _m10(conn):
    for statement in GOALS:
        conn.execute(statement)


# --- 11: time tracking ---------------------------------------------------------------------
TIME = [
    """CREATE TABLE time_entries (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        task_id    INTEGER REFERENCES tasks(id) ON DELETE SET NULL,
        note       TEXT NOT NULL DEFAULT '',
        started_at TEXT NOT NULL,
        ended_at   TEXT,                        -- NULL = timer running
        source     TEXT NOT NULL DEFAULT 'timer' CHECK (source IN ('timer', 'manual')))""",
    "CREATE INDEX idx_time_started ON time_entries(started_at)",
]


def _m11(conn):
    for statement in TIME:
        conn.execute(statement)


# --- 12: decision log + research center ----------------------------------------------------
RECORDS = [
    """CREATE TABLE decisions (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        title      TEXT NOT NULL,
        context    TEXT NOT NULL DEFAULT '',     -- why, options, reasons
        decided_on TEXT,
        status     TEXT NOT NULL DEFAULT 'offen'
                   CHECK (status IN ('offen', 'entschieden', 'überprüft', 'verworfen')),
        outcome    TEXT NOT NULL DEFAULT '',     -- what happened afterwards
        project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL)""",
    """CREATE TABLE research_sources (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        title       TEXT NOT NULL,
        url         TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        collection  TEXT NOT NULL DEFAULT '',
        status      TEXT NOT NULL DEFAULT 'neu'
                    CHECK (status IN ('neu', 'gelesen', 'verarbeitet', 'verworfen')),
        project_id  INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        created_at  TEXT NOT NULL,
        updated_at  TEXT NOT NULL)""",
]


def _m12(conn):
    for statement in RECORDS:
        conn.execute(statement)


# --- 13: personal CRM ----------------------------------------------------------------------
CRM = [
    """CREATE TABLE contacts (
        id             INTEGER PRIMARY KEY AUTOINCREMENT,
        name           TEXT NOT NULL,
        company        TEXT NOT NULL DEFAULT '',
        role           TEXT NOT NULL DEFAULT '',
        email          TEXT NOT NULL DEFAULT '',
        phone          TEXT NOT NULL DEFAULT '',
        notes          TEXT NOT NULL DEFAULT '',
        kind           TEXT NOT NULL DEFAULT 'Sonstiges',
        next_follow_up TEXT,
        created_at     TEXT NOT NULL,
        updated_at     TEXT NOT NULL)""",
    """CREATE TABLE conversations (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        contact_id INTEGER NOT NULL REFERENCES contacts(id) ON DELETE CASCADE,
        date       TEXT NOT NULL,
        channel    TEXT NOT NULL DEFAULT 'Gespräch',
        summary    TEXT NOT NULL,
        created_at TEXT NOT NULL)""",
    "CREATE INDEX idx_conversations_contact ON conversations(contact_id)",
]


def _m13(conn):
    for statement in CRM:
        conn.execute(statement)


# --- 14: subtasks, repeating tasks, board column; exact end of a workflow delay ----------
TASKS_PLUS = [
    "ALTER TABLE tasks ADD COLUMN parent_id INTEGER REFERENCES tasks(id) ON DELETE CASCADE",
    "ALTER TABLE tasks ADD COLUMN stage TEXT NOT NULL DEFAULT 'offen'",        # offen / arbeit
    "ALTER TABLE tasks ADD COLUMN recurrence TEXT NOT NULL DEFAULT 'none'",
    "ALTER TABLE tasks ADD COLUMN recur_anchor TEXT",      # first due date of the series
    "ALTER TABLE tasks ADD COLUMN next_task_id INTEGER",   # the follow-up that was created
    "CREATE INDEX idx_tasks_parent ON tasks(parent_id)",
    "ALTER TABLE workflow_runs ADD COLUMN resume_at TEXT",
]


def _m14(conn):
    for statement in TASKS_PLUS:
        conn.execute(statement)


# --- 15: project milestones, dependencies, project look ----------------------------------
PROJECTS_PLUS = [
    """CREATE TABLE project_milestones (
        id         INTEGER PRIMARY KEY AUTOINCREMENT,
        project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        title      TEXT NOT NULL,
        due_date   TEXT,
        done       INTEGER NOT NULL DEFAULT 0,
        done_at    TEXT,
        created_at TEXT NOT NULL)""",
    "CREATE INDEX idx_project_milestones ON project_milestones(project_id)",
    """CREATE TABLE dependencies (
        item_type  TEXT NOT NULL CHECK (item_type IN ('task', 'project')),
        item_id    INTEGER NOT NULL,
        depends_on INTEGER NOT NULL,
        PRIMARY KEY (item_type, item_id, depends_on))""",
    "ALTER TABLE projects ADD COLUMN category TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE projects ADD COLUMN icon TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE projects ADD COLUMN cover TEXT NOT NULL DEFAULT ''",
]


def _m15(conn):
    for statement in PROJECTS_PLUS:
        conn.execute(statement)


# --- 16: note versions, ideas, task category + reminder, details in the activity log -------
KNOWLEDGE_PLUS = [
    """CREATE TABLE note_versions (
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        note_id  INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
        title    TEXT NOT NULL,
        body     TEXT NOT NULL,
        saved_at TEXT NOT NULL)""",
    "CREATE INDEX idx_note_versions ON note_versions(note_id)",
    "ALTER TABLE content_items ADD COLUMN kind TEXT NOT NULL DEFAULT 'video'",      # or 'allgemein'
    "ALTER TABLE content_items ADD COLUMN description TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE content_items ADD COLUMN category TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE content_items ADD COLUMN priority INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE content_items ADD COLUMN archived INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE tasks ADD COLUMN category TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE tasks ADD COLUMN remind_at TEXT",                # local 'YYYY-MM-DDTHH:MM'
    "ALTER TABLE activity ADD COLUMN detail TEXT NOT NULL DEFAULT ''",
]


def _m16(conn):
    for statement in KNOWLEDGE_PLUS:
        conn.execute(statement)


# --- 17: YouTube numbers (optional connection, docs/decisions/0002-youtube.md) -----------
YOUTUBE = [
    """CREATE TABLE yt_channels (
        id TEXT PRIMARY KEY, title TEXT, description TEXT, custom_url TEXT, country TEXT,
        avatar_url TEXT, avatar_path TEXT, subscribers INTEGER, views INTEGER, videos INTEGER,
        hidden_subscribers INTEGER NOT NULL DEFAULT 0, uploads_playlist TEXT, published_at TEXT,
        synced_at TEXT NOT NULL)""",
    """CREATE TABLE yt_videos (
        id TEXT PRIMARY KEY, channel_id TEXT NOT NULL, title TEXT, description TEXT, published_at TEXT,
        duration_s INTEGER, privacy TEXT, upload_status TEXT, publish_at TEXT, views INTEGER, likes INTEGER,
        comments INTEGER, thumb_url TEXT, thumb_path TEXT,
        category TEXT NOT NULL DEFAULT '',                                      -- the user's own
        project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL)""",
    "CREATE INDEX idx_yt_videos_channel ON yt_videos(channel_id)",
    """CREATE TABLE yt_days (
        channel_id TEXT NOT NULL, video_id TEXT NOT NULL DEFAULT '', day TEXT NOT NULL,
        views INTEGER, minutes REAL, avg_duration_s REAL, subs_gained INTEGER, subs_lost INTEGER,
        likes INTEGER, comments INTEGER, shares INTEGER,
        PRIMARY KEY (channel_id, video_id, day))""",
    """CREATE TABLE yt_ranking (
        channel_id TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, video_id TEXT NOT NULL,
        views INTEGER, minutes REAL, avg_duration_s REAL, likes INTEGER, comments INTEGER, shares INTEGER)""",
    "CREATE INDEX idx_yt_ranking ON yt_ranking(channel_id, start, end)",
    """CREATE TABLE yt_retention (
        video_id TEXT NOT NULL, position REAL NOT NULL, ratio REAL NOT NULL)""",
    "CREATE INDEX idx_yt_retention ON yt_retention(video_id)",
]


def _m17(conn):
    for statement in YOUTUBE:
        conn.execute(statement)


def _m18(conn):
    """Workspaces become work modes: a project, time tracking, an optional focus session."""
    for statement in (
            "ALTER TABLE workspaces ADD COLUMN project_id INTEGER REFERENCES projects(id) ON DELETE SET NULL",
            "ALTER TABLE workspaces ADD COLUMN track_time INTEGER NOT NULL DEFAULT 1",
            "ALTER TABLE workspaces ADD COLUMN focus_minutes INTEGER",
            "ALTER TABLE workspaces ADD COLUMN last_used_at TEXT",
            "ALTER TABLE time_entries ADD COLUMN workspace_id INTEGER REFERENCES workspaces(id) ON DELETE SET NULL"):
        conn.execute(statement)


# Phase 55 (developer, 06.12.2026): Compago for creators and social media
CREATOR = [
    """CREATE TABLE IF NOT EXISTS posts (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        title        TEXT NOT NULL,
        platform     TEXT NOT NULL DEFAULT 'youtube',
        format       TEXT NOT NULL DEFAULT 'video',
        status       TEXT NOT NULL DEFAULT 'idea',
        publish_date TEXT,
        publish_time TEXT,
        caption      TEXT NOT NULL DEFAULT '',
        hashtags     TEXT NOT NULL DEFAULT '',
        link         TEXT NOT NULL DEFAULT '',
        project_id   INTEGER REFERENCES projects(id) ON DELETE SET NULL,
        source_item  INTEGER,
        archived     INTEGER NOT NULL DEFAULT 0,
        created_at   TEXT NOT NULL,
        updated_at   TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS posts_date ON posts(publish_date)",
    """CREATE TABLE IF NOT EXISTS platform_stats (
        id        INTEGER PRIMARY KEY AUTOINCREMENT,
        platform  TEXT NOT NULL,
        day       TEXT NOT NULL,
        followers INTEGER,
        views     INTEGER,
        likes     INTEGER,
        comments  INTEGER,
        note      TEXT NOT NULL DEFAULT '',
        UNIQUE (platform, day))""",
    """CREATE TABLE IF NOT EXISTS social_profiles (
        platform   TEXT PRIMARY KEY,
        handle     TEXT NOT NULL DEFAULT '',
        goal       INTEGER,
        updated_at TEXT NOT NULL)""",
]
STAGE_TO_STATUS = {"Idee": "idea", "Skript": "script", "Aufnahme": "production", "Schnitt": "editing",
                   "Veröffentlicht": "published"}


def _m19(conn):
    """Posts per platform, platform numbers, profiles. The old YouTube pipeline items are copied
    into the planner once (the originals stay where they were)."""
    for statement in CREATOR:
        conn.execute(statement)
    rows = conn.execute("SELECT id, title, stage, created_at, updated_at FROM content_items "
                        "WHERE kind = 'video' AND archived = 0 ORDER BY id").fetchall()
    for row in rows:
        conn.execute("INSERT INTO posts (title, platform, format, status, source_item, created_at, updated_at) "
                     "VALUES (?, 'youtube', 'video', ?, ?, ?, ?)",
                     (row[1], STAGE_TO_STATUS.get(row[2], "idea"), row[0], row[3], row[4]))


# --- 20: best time to post (Phase 60, 08.12.2026) -------------------------------------------
BEST_TIME = [
    """CREATE TABLE IF NOT EXISTS public_videos (
        id           TEXT PRIMARY KEY,
        channel_id   TEXT NOT NULL,
        title        TEXT,
        published_at TEXT,
        views        INTEGER,
        likes        INTEGER,
        comments     INTEGER,
        synced_at    TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS idx_public_videos_channel ON public_videos(channel_id)",
]


def _m20(conn):
    """The channel's recent uploads read with the public key, and views on published posts – what
    "Beste Zeit zum Posten" learns from."""
    for statement in BEST_TIME:
        conn.execute(statement)
    if "views" not in [r[1] for r in conn.execute("PRAGMA table_info(posts)")]:
        conn.execute("ALTER TABLE posts ADD COLUMN views INTEGER")   # entered by hand once a post is online


MIGRATIONS = [
    (1, "baseline: tables of Compago 0.1.0", _m1),
    (2, "shared entities: projects, tasks+, lists, notes, tags, links, activity", _m2),
    (3, "universal inbox", _m3),
    (4, "calendar events", _m4),
    (5, "notifications", _m5),
    (6, "focus sessions", _m6),
    (7, "file collection", _m7),
    (8, "workflows", _m8),
    (9, "data center", _m9),
    (10, "goals", _m10),
    (11, "time tracking", _m11),
    (12, "decision log + research center", _m12),
    (13, "personal crm", _m13),
    (14, "subtasks, recurring tasks, board, workflow resume time", _m14),
    (15, "project milestones, dependencies, category/icon/cover", _m15),
    (16, "note versions, ideas, task category/reminder, activity details", _m16),
    (17, "youtube numbers", _m17),
    (18, "workspaces as work modes (project, time, focus)", _m18),
    (19, "creator: posts, platform numbers, profiles", _m19),
    (20, "best time to post: public uploads, post views", _m20),
]
LATEST = MIGRATIONS[-1][0]


def current_version(conn):
    try:
        row = conn.execute("SELECT MAX(version) FROM schema_version").fetchone()
    except sqlite3.OperationalError:          # table missing = version 0
        return 0
    return row[0] or 0


def _has_tables(conn):
    return conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE type = 'table' "
        "AND name NOT LIKE 'sqlite_%' AND name != 'schema_version'").fetchone()[0] > 0


def backup_file(path, version):
    """Copy the database file to backups/ next to it; returns the copy's path."""
    path = Path(path)
    folder = path.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = folder / f"{path.stem}-v{version}-{stamp}.db"
    n = 1
    while target.exists():
        target = folder / f"{path.stem}-v{version}-{stamp}-{n}.db"
        n += 1
    shutil.copy2(path, target)
    return target


def migrate(conn, path=None):
    """Bring the open database up to LATEST. Returns the list of versions applied."""
    version = current_version(conn)
    if version >= LATEST:
        return []
    if path is not None and Path(path).exists() and _has_tables(conn):
        backup_file(path, version)
    conn.execute("""CREATE TABLE IF NOT EXISTS schema_version (
        version    INTEGER PRIMARY KEY,
        name       TEXT NOT NULL,
        applied_at TEXT NOT NULL)""")
    conn.commit()
    applied = []
    for number, name, step in MIGRATIONS:
        if number <= version:
            continue
        try:
            conn.execute("BEGIN IMMEDIATE")
            step(conn)
            conn.execute("INSERT INTO schema_version (version, name, applied_at) VALUES (?, ?, ?)",
                         (number, name, datetime.now(timezone.utc).isoformat(timespec="seconds")))
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        applied.append(number)
    return applied
