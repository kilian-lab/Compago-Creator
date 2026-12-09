# Roadmap

Compago is a desktop dashboard for content creators and their PC.
See [PROJECT_OVERVIEW.md](PROJECT_OVERVIEW.md) for the vision.

## Phase 1 — Foundation ✔

- [x] Git repository, original `Main.py` preserved in the first commit
- [x] Virtual environment and pinned `requirements.txt`
- [x] Package structure (`main.py` → `compago/ui/main_window.py`)
- [x] Name asked inside the window instead of the terminal
- [x] Welcome screen (first visual direction)
- [x] Onboarding questions (occupation, goals) with summary
- [x] Local profile storage (SQLite in `%APPDATA%\Compago\compago.db`)
- [x] First automated tests (`unittest`)
- [x] README and docs

## Phase 2 — Main dashboard shell + PC overview ✔

- [x] Decide the main-screen concept → **Concept F "Workspaces"** as Home (white accent)
- [x] One theme for the whole app (onboarding, Home, features): black/grey + white accent
- [x] App shell: rail (Home, one icon per feature, profile); onboarding first, returning users start on Home
- [x] Feature registry (`compago/features`): the former "Studio" dashboard was split into
      features — YouTube-Pipeline, Aufgaben, Schnellstart (2026-11-28)
- [x] PC overview: CPU, RAM, free disk space on C: — live rings on Home
- [x] GPU usage, VRAM and temperature via NVIDIA `nvidia-smi` (honest "–" without it)
- [x] Running processes: top 4 by CPU on Home (background thread, every 2 s)
- [x] First justified dependency `psutil` — see [decisions/0001-psutil.md](decisions/0001-psutil.md)
- [x] Live readings pause when not visible / minimized
- [ ] Optional: faster Windows-only process scan (one system query instead of one per process)

## Phase 3 — Creator pipeline + workspaces (mostly done)

- [x] **Workspaces** (Home): named sets of apps, folders and links started with one click;
      editor, real status checks (missing paths, free space), honest "Läuft" state
- [x] **Command bar** (Ctrl+K): start workspaces or open any item by typing
- [x] **YouTube-Pipeline** feature: *Idee → Skript → Aufnahme → Schnitt → Veröffentlicht*
      (saved; add, move, rename, delete; 10 dedicated tests)
- [x] **Aufgaben** feature (saved; add, tick, delete)
- [x] **Schnellstart** feature: single programs, shortcuts or folders (saved)
- [ ] Upload schedule (feeds the "Nächster Upload" pill)
- [ ] Optional: detect common creator apps (OBS, DaVinci Resolve …) automatically
- [ ] More status checks on workspace cards (e.g. microphone/camera ready)
- [ ] Drag & drop between pipeline columns and to reorder workspaces
- [ ] `Node` and `Link` data model + SQLite tables (projects, videos, apps, folders …)

## Phase 4 — Graph + channel stats

- [ ] Graph view with `QGraphicsView`: projects, apps, folders, videos, ideas and
      platforms as nodes, their relationships as links
- [ ] Channel statistics (e.g. YouTube) via the platform's API — needs a sign-in/API key
      flow, done carefully and stored locally (the channel card is a placeholder until then)

## Phase 5 — AI helpers, themes, packaging

- [ ] Optional AI helpers: video ideas, titles, summaries — off by default
- [ ] Themes (accent colour switch — all colours already live in `theme.py`)
- [ ] Windows `.exe` packaging
