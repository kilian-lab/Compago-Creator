# Architecture

## Current layout (v0.1.0)

```
main.py ──▶ QApplication + MainWindow
              │
              ├── welcome screen: AuroraBackground + GlassPanel + OnboardingFlow
              │        └── "Fertig" ──▶ profile_store
              │
              └── AppShell (ui/shell.py) ── owns SystemMonitor (1 s), GpuMonitor (2 s),
                    │                         ProcessMonitor (2 s, background thread)
                    ├── Rail: Home | one icon per feature | profile
                    ├── HomeView (ui/home/)  ← start screen, Concept F "Workspaces"
                    │     ├── CommandBar ── core.commands (workspaces, items, features)
                    │     ├── WorkspaceCard × n ── workspace_store, core.launch
                    │     ├── WorkspaceDialog (editor), GreetingOverlay
                    │     ├── SystemCard (rings) ◀── monitors
                    │     ├── ProcessesCard ◀── ProcessMonitor
                    │     └── ChannelCard (placeholder)
                    └── feature pages, created from compago/features (FEATURES registry)
                          ├── youtube_pipeline/  PipelineView ── logic.py, content_store
                          ├── tasks/             TasksView ── task_store
                          └── quickstart/        QuickStartView ── launcher_store
                                   all stores ──▶ compago.db (SQLite)
```

### Features

`compago/features/__init__.py` holds `FEATURES`, a plain list of
`Feature(id, title, keywords, draw_icon, factory)` entries. There is no plugin framework.

| Who reads the registry | What it does with it |
|---|---|
| `ui/rail.py` | one icon button per feature, tooltip = title |
| `ui/shell.py` | calls `factory(db_path)` once per feature and puts the page into its stack. `show_view(id)` calls `page.refresh()` |
| `core/commands.py` | adds "<Title> öffnen" commands that match the title or any keyword. Running one emits `HomeView.feature_requested` |

A feature folder keeps a `view.py` (Qt page, usually a `FeaturePage` from
`ui/widgets/common.py`). If it has rules worth testing, it also gets a `logic.py`
(pure Python). Storage stays in `compago/storage/`. The YouTube-Pipeline still uses the
unchanged `content_items` table, so no data had to move.

**Add a feature:** (1) `features/<name>/view.py` with a `FeaturePage`; (2) a
`draw_…(painter, size, color)` icon; (3) append a `Feature(...)` to `FEATURES`.

### Layers

| Layer | Folder | Rule |
|---|---|---|
| Logic | `compago/core/` | Plain Python, **no Qt**: `commands.py` (command-bar matching), `launch.py` (open apps/folders/links), `greeting.py` (startup greeting: load, time filter, no-repeat pick), `timetext.py` (German day/date texts) |
| Features | `compago/features/` | Registry + one folder per feature (`view.py`, optional pure `logic.py`) |
| Data | `compago/data/` | Files shipped inside the package: `greetings.json`, read via `importlib.resources` (offline) |
| Storage | `compago/storage/` | Plain Python + `sqlite3`, **no Qt**. Every function takes an optional `db_path`, so tests use temporary files |
| System readings | `compago/system/` | Plain functions (`read_stats`, `scan`, `parse_nvidia_smi`, `group_processes`) plus small `QObject` monitors with timers and signals |
| UI | `compago/ui/` | Widgets only. Cards call the store functions and then `refresh()` themselves from the database |

### Key modules

- `main.py`: only starts the app.
- `ui/main_window.py`: `MainWindow` holds a `QStackedWidget` with two screens.
  - Without a saved profile it shows the welcome/onboarding.
  - With a profile it shows the app shell on Home.
  - `OnboardingFlow.finished` switches to the shell.
  - The rail's "Profil neu einrichten" switches back, with the old answers prefilled.
  - Minimizing pauses all readings.
- `ui/shell.py`: `AppShell` holds the rail and a stack with Home and the feature pages.
  - It owns the three monitors.
  - Only Home shows readings, so the monitors run only while Home is visible.
  - **Ctrl+K** switches to Home and focuses the command bar.
- `ui/home/`: Concept F.
  - `home_view.py`: layout, starting workspaces, the honest "Läuft" state, clock.
    - "Läuft" means "started by Compago this session".
    - If none of a workspace's `.exe` apps appears in the process list 20 s after start,
      it resets.
  - `workspace_card.py`: one card. `status_text()` builds the status line from real
    checks: missing paths, free space against `min_free_gb`, entry count.
  - `workspace_dialog.py`: the editor.
  - `command_bar.py`: the bar plus a floating result list, a child of the window, so it
    sits above the cards.
  - `ring.py`: the ring gauge widget.
  - `system_card.py`, `processes_card.py`: the two bottom cards.
- `system/processes.py`: why the process list runs in a background thread.
  - `scan()` takes about 0.6 s with ~300 processes: psutil queries Windows once per
    process.
  - So it runs in a `ThreadPoolExecutor`.
  - The result returns to the UI thread through a Qt signal (queued connection).
- `ui/onboarding.py`: `OnboardingFlow` is a `QStackedWidget` of pages with fades.
  - `start(profile)` shows the first page.
  - `finished` fires after "Fertig" has saved the profile.
- `ui/dashboard/`: one module per card.
  - `dashboard.py`: layout. The rail sits on the left. On the right is a scroll area with
    the header, the PC tiles, and a 4-column grid:
    - pipeline (3 columns) and channel card (1 column, 2 rows tall)
    - quick start (2 columns) and tasks (1 column)
  - `pc_tiles.py` + `sparkline.py`: the tiles show real readings. The sparkline paints
    the last 60 samples with `QPainter`; the GPU line uses the accent colour.
  - `pipeline_card.py`: five stage columns. "+" opens an inline field. The right-click
    menu moves, renames or deletes an item (with a confirm dialog).
  - `tasks_card.py`, `quickstart_card.py`, `channel_card.py`, `header.py`, `rail.py`,
    `common.py` (the `Card` base class and small helpers).
- `system/monitor.py`:
  - `psutil.cpu_percent(interval=None)` compares with the previous call, so it never
    blocks.
  - Memory, and disk usage of the system drive.
  - Keeps the last 60 samples per value.
- `system/gpu.py`: runs `nvidia-smi --query-gpu=…` asynchronously with `QProcess`. If
  it isn't found, the GPU ring shows "–".
- Design ("Liquid Glass"): `ui/theme.py` holds **all** colours and glass settings and
  the Qt stylesheet.
- `ui/glass.py`:
  - `Backdrop` is the window's central widget, so every screen sits on top of it. It
    drifts at 5 fps, only on Home, and pauses when minimized. `blurred()` returns ONE
    cached blurred frame.
  - `paint_glass()` draws a panel: a piece of that frame, tint, top highlight, gradient
    edge, shadow or glow. The blurred piece is drawn as a plain rectangle; clip masks
    and texture brushes measured 4–13× slower.
  - `GlassFrame` is the base of every panel (`Card`, workspace cards, greeting card,
    pipeline columns, command dropdown). `capture_behind()` gives floating glass one
    blurred snapshot of the content beneath it.
- `ui/qt.py`: creates the QApplication and deletes leftover windows at exit, so Qt
  never crashes during Python's shutdown.
- Worker threads (process scan, `netsh`) never touch Qt. The main thread collects their
  results.

### Performance

- Readings run only while visible, and pause when minimized. The aurora animation runs
  only on the welcome screen.
- Measured on the developer's PC (share of the whole machine, 10-second average), RAM about 95 MB:

  | State | CPU |
  |---|---|
  | Home | ~0.75 % (mostly the process scan) |
  | Feature page | near 0 % (readings paused) |
  | Minimized | ~0.01 % |

- Possible later improvement: one Windows system query (`NtQuerySystemInformation`)
  instead of psutil's per-process reads.

### Database (current)

One SQLite file. It is the `COMPAGO_DB` file if that environment variable is set,
otherwise `%APPDATA%\Compago\compago.db`. `storage/database.py` creates all tables:

```sql
profile       (id INTEGER PRIMARY KEY CHECK (id = 1), name, occupation, goals,
               created_at, updated_at)                      -- at most one row
content_items (id INTEGER PRIMARY KEY AUTOINCREMENT, title, stage, created_at, updated_at)
              -- stage ∈ Idee, Skript, Aufnahme, Schnitt, Veröffentlicht
tasks         (id INTEGER PRIMARY KEY AUTOINCREMENT, text, done, created_at)
launchers     (id INTEGER PRIMARY KEY AUTOINCREMENT, name, path)
workspaces    (id INTEGER PRIMARY KEY AUTOINCREMENT, name, subtitle, position,
               min_free_gb REAL NULL)                       -- subtitle derived from items
workspace_items (id INTEGER PRIMARY KEY AUTOINCREMENT,
               workspace_id → workspaces ON DELETE CASCADE,
               kind CHECK IN ('app','folder','url'), name, path)
meta          (key PRIMARY KEY, value)                      -- e.g. 'workspaces_seeded'
settings      (key PRIMARY KEY, value JSON)                 -- e.g. 'last_greeting' = [g, q]
```

The four default workspaces (Aufnahme, Schnitt, Upload, Fokus) are created **once**,
when Home first opens. A `meta` flag remembers this, so deleting them doesn't bring them
back. Existing databases simply gain the new tables (`CREATE TABLE IF NOT EXISTS`).

### Tests

`tests/` uses the standard library's `unittest`:

- `test_profile_store.py`, `test_stores.py`: storage.
- `test_system_monitor.py`: real psutil values are in range, and the `nvidia-smi` output
  parser works.
- `test_onboarding_ui.py`, `test_dashboard_ui.py`: headless UI with
  `QT_QPA_PLATFORM=offscreen` and temporary databases.

## Proposed future layout (not built yet)

> Everything in this section is a **proposal**. It will be built step by step and may change.

```
compago/
├── core/       # data model and logic without UI: Node, Link, workspaces
├── storage/    # exists; nodes/links tables to come
├── system/     # exists; running-processes list to come
├── services/   # external connections: channel stats APIs, optional AI helpers
└── ui/         # exists; graph view, more dashboard views to come
```

### Proposed data model

- **Node**: `id`, `kind`, `title`, `content`, `created_at`, `updated_at`.
  - `kind` is one of: **project, video, idea, app, folder, platform**.
  - Examples: the video "Setup-Tour" (video), DaVinci Resolve (app),
    `D:\Videos\Setup-Tour` (folder), YouTube (platform).
- **Link**: `id`, `source_id`, `target_id`, optional `label`. For example:
  - video —*edited in*→ DaVinci Resolve
  - video —*published on*→ YouTube
- The existing `content_items` and `launchers` are the first steps toward video/idea and
  app/folder nodes. They may be migrated into `nodes` once the graph arrives.
- A workspace then becomes "open all app/folder nodes linked to this project".
- The onboarding answers will later become the first nodes.

### Proposed technology

- Graph view: `QGraphicsView` / `QGraphicsScene` (built into Qt).
- Channel stats: the platform's official API (needs a careful sign-in/key flow).

### Dependency rule

Add a dependency only when a concrete feature needs it and the standard library or Qt
cannot reasonably do the job.

- PySide6: the UI.
- psutil (since Phase 2): see [decisions/0001-psutil.md](decisions/0001-psutil.md).

## Data model (since the Master Checklist run, schema version 2)

All data lives in one SQLite file. `storage/database.connect()` opens it and runs
`storage/migrations.migrate()`.

### Migrations

- `schema_version(version, name, applied_at)` lists every migration that ran.
- `migrations.MIGRATIONS` is a numbered list: **1** = the 0.1.0 tables, **2** = the
  shared entities below.
- Each migration runs in its own transaction. If it fails, it is rolled back and the
  error is raised.
- Before migrating a file that already holds tables, Compago copies it to
  `backups/<name>-v<old>-<time>.db` next to the database.
- Add a migration by appending `(N, "name", function)`. Never change a shipped migration.

### Entities

Every entity has an integer `id` that never changes, plus `created_at` and `updated_at`.

| Table | What | Belongs to |
|---|---|---|
| `projects` | name, description, status (idee/aktiv/pausiert/fertig), priority 0–3, deadline, colour, archived | — |
| `tasks` | the 0.1.0 table extended in place: description, priority, due/start date, project_id, completed_at, archived | project (SET NULL on delete) |
| `lists`, `list_items` | custom lists; items with done, priority, due date, and the task/project they became | list (CASCADE) |
| `notes`, `note_folders` | Markdown notes, folder path like `Projekte/Solar`, pinned, favourite, archived; empty folders | project (SET NULL) |
| `tags`, `item_tags` | tags on any `(item_type, item_id)` | — |
| `links` | any item → any item, kind `manual` or `wikilink` | — |
| `activity` | log of created/updated/done/deleted … | — |

`item_type` is one of `project`, `task`, `note`, `list`, `list_item` (`storage/entities.py`).
Generic pairs cannot carry foreign keys, so every delete calls `entities.forget()`. It
removes the item's tags and links in the same transaction.

### Stores (repository style, no Qt)

`project_store`, `task_store`, `list_store`, `note_store`, `tag_store`, `link_store` and
`activity_store` all follow the same pattern: `add_…`, `get_…`, `list_…`, `update_…(id, **fields)`
and `delete_…`. Each function takes an optional `db_path`. Invalid values raise `ValueError`.

## Features after the Master Checklist run (2026-11-29)

Rail order: Home, Projekte, Aufgaben, Notizen, Graph, Listen, YouTube-Pipeline, Schnellstart.

| Feature | Folder | Pure logic | Stores |
|---|---|---|---|
| Projekte (+ workspace page) | `features/projects/` | — | project, task, note, link, activity |
| Aufgaben | `features/tasks/` | `core/task_views.py` | task, tag |
| Notizen | `features/notes/` | `features/notes/logic.py`, `core/wikilinks.py` | note, tag, link |
| Graph | `features/graph/` | `core/graph.py` (model + force layout) | note, project, link, tag, settings |
| Listen | `features/lists/` | — | list, task, project |

### Moving between modules

- Every `FeaturePage` has a signal `open_requested(item_type, item_id)` and a method
  `open_item(id)`.
- `AppShell.open_item(type, id)` looks up the owning feature in
  `features.ITEM_FEATURE` (`project`, `task`, `note`, `list`, `graph_note`), shows that
  feature, and calls `open_item`.
- Home (cards + command bar) uses the same path.

### Global search

`core/commands.search_commands()` ranks workspaces, features, workspace items, projects,
tasks, notes (also their text) and lists. It groups the results by category and appends
"Neue Aufgabe/Notiz/Projekt" entries. The command bar on Home is the only search UI.

### Lazy feature pages (since Phase 21)

`AppShell.pages` is a `LazyPages` dict. `pages["notes"]`, `pages.get(...)` and
`"notes" in pages` build the page on first use and wire it up (`_create_page`: open
requests, monitors, workflow runner, notification/briefing/focus/time signals).
`pages.created(key)` returns a page only if it already exists. Fokus and Zeit are built
at start (`EAGER_PAGES`).

### Appearance (since Phase 21)

`ui/appearance.py` turns the saved settings (preset, accent, glass, blur, animation,
reduced motion, text size) into token overrides in `appearance.CURRENT`, then reloads
`ui/theme.py`, which builds every colour/glass constant and the stylesheet from them.
`MainWindow` applies the saved look before any widget is created. The Darstellung page
applies changes live.
