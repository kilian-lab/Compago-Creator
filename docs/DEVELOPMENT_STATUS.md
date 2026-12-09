# Development Status

_Last updated: 2026-11-29 — after the Master Checklist run_

> **2026-11-29:** The Master Checklist run added Projekte, a richer Aufgaben page,
> Notizen, Graph, Listen, the global search and the Home cards Heute/Projekte/Notizen.
> The status of every checklist item is in [CHECKLIST_STATUS.md](CHECKLIST_STATUS.md),
> what changed is in [CHANGELOG.md](CHANGELOG.md), and the data model is in
> [ARCHITECTURE.md](ARCHITECTURE.md). The sections below describe 0.1.0 and are still valid.

**Direction:** a desktop dashboard for content creators and their PC.
**Design:** Concept F "Workspaces" is the home screen. Everything else is a **feature**
with its own page and rail icon: **YouTube-Pipeline**, **Aufgaben**, **Schnellstart**.
The former "Studio" dashboard was dissolved on 2026-11-28; its parts became these
features, and its PC tiles were dropped because Home's System card already shows those
values. Black/grey with **one white accent** (`#EDEDF0`, all colours in `ui/theme.py`).

## Design: Liquid Glass (2026-11-29)

The whole app uses frosted glass: onboarding, greeting card, Home, every feature page,
the rail, the command dropdown, and the dialogs (dialogs only in part, see below).

- **Base:** one animated backdrop (`ui/glass.py`), blurred once per frame and shared by
  all panels.
- **Controls:**
  - pill-shaped buttons (primary: frosted white with dark text; secondary: clear glass)
  - glass inputs, chips, checkboxes and thin scrollbars
  - the rail is a floating glass capsule, with the active item as a lit pill
  - an active workspace card gets brighter glass with a white edge glow
  - the rings have a soft glow
- **Floating glass** (greeting card, command dropdown) blurs the actual content beneath
  it, from one snapshot taken when it appears.
- **CPU on the developer's PC** (Compago process, share of the whole machine):

  | State | Before | After |
  |---|---|---|
  | Home | ~0.8 % | ~2.3 % |
  | Feature page | ~0 % | ~0 % |
  | Minimized | ~0 % | ~0 % |

  - The backdrop drifts at 5 frames/s, and only on Home.
  - One repaint of the whole window takes about 17 ms.
- **Not glass:** dialogs and right-click menus are separate windows, so there is no
  scene behind them to blur. They get a dark smoky gradient instead.

## What works

### Start
- Onboarding on the first start (name, "Was machst du?", "Was möchtest du erreichen?").
  After that, Compago opens on **Home**.
- **Left rail:** Home, then one icon per feature (▶ YouTube-Pipeline, ☑ Aufgaben,
  ⚡ Schnellstart; the title appears as a tooltip), and a profile button with "Profil neu
  einrichten".

### Home (Workspaces)
- **Header:**
  - "COMPAGO**OS**" wordmark and a clock.
  - Centred command bar. **Ctrl+K** focuses it from anywhere (it switches to Home).
  - As you type, a dropdown shows matching features ("YouTube-Pipeline öffnen"), workspaces, their items and Schnellstart
    quick-start entries. Enter runs the top match; ↑/↓/Esc work.
  - Verbs like "Starte …" or "Öffne …" are understood.
- **Greeting:** "Guten Abend, {name}" and "Was machst du jetzt?".
- **Workspace cards (saved):**
  - On the first run, 4 empty defaults are created once: Aufnahme, Schnitt, Upload, Fokus.
    Aufnahme gets a 50 GB minimum-free-space check by default.
  - Each card shows a letter icon, the name, its items, and a **status line from real
    checks**:
    - missing paths, e.g. "1 Pfad fehlt", in the warning colour
    - free space on C: when a minimum is set, e.g. "119 GB frei", or a warning below
      the minimum
    - otherwise the number of entries.
  - **Starten** opens every item: apps and folders via `os.startfile`, links via
    `webbrowser`. The card then turns active (white border, gradient, "Aktiv", "Läuft").
  - **"Läuft" is honest:** it means "started by Compago this session". If the workspace
    has `.exe` apps and none is running any more after 20 s, the card resets.
    `.lnk`/folder/link-only workspaces stay "Läuft" for the session.
  - Starting an empty workspace opens the editor instead.
  - The **editor** (⋯ or right-click → Bearbeiten) has: name, add App (.exe/.lnk) /
    Ordner / Link, remove entries, "Mindestens frei (GB)" (0 = off), and "Workspace
    löschen" (asks first).
  - **+ Neuer Workspace** is a dashed card, shown while there are fewer than 8.
- **System:**
  - Ring gauges for CPU, GPU and RAM.
  - GPU temperature from `nvidia-smi`. Windows has no reliable CPU temperature, so none
    is shown.
  - Free space on C: and the GPU name.
  - **Network row** (`system/network.py`):
    - Wi-Fi: signal bars, network name, signal %, link speed.
    - Otherwise cable: plug icon, "LAN", link speed.
    - Otherwise "Offline", greyed out.
    - Plus live ▾ download and ▴ upload per second.
    - Wi-Fi comes from `netsh wlan show interfaces`, every 5 s in a worker thread with
      no console window. German and English labels are both understood, and "BSSID" is
      never mistaken for the network name.
    - If the PC has no Wi-Fi service at all, it only asks every 30 s.
    - Cable comes from psutil's adapter list. Loopback and virtual adapters (WSL,
      VirtualBox, VMware, VPN …) are skipped.
    - No internet requests.
    - **the developer's PC** has no Wi-Fi in use (the Windows WLAN service is off) and is
      connected by cable, so it shows "LAN · 1 Gbit/s".
- **Prozesse:** the top 4 programs by CPU (grouped by name), with CPU % and RAM in GB.
  Refreshed every 2 s in a background thread. "System Idle Process" is ignored.
- **Kanal heute:** honest placeholder "Kanal noch nicht verbunden". No numbers.

### Startup greeting + motivation
- **Once per launch,** for users who already have a profile, a welcome card slides onto
  Home (fade + 12 px slide, 350 ms).
  - It shows "COMPAGO · hh:mm", a greeting in caps with the name filled in, and a quote
    in „…“.
  - If the greeting doesn't end with "?", it adds "Was möchtest du als Nächstes tun?" and
    a Ctrl+K hint.
- **Dismiss:** click, Esc, or Ctrl+K (which also focuses the command bar). It auto-fades
  after about 9 s and never blocks the rest of Home.
- **Texts:** 15 greetings and 42 quotes in `compago/data/greetings.json`, loaded offline
  from the package. Time-of-day greetings only appear in their slot (morning / day /
  evening).
- **Selection:** a random pick that never repeats the previous greeting or the previous
  quote. The last pick is stored in the `settings` table, so this also holds across
  restarts.
- **Not on the very first run:** the onboarding has just welcomed the user, and
  "WILLKOMMEN ZURÜCK" would be wrong.
- **Never on switches between Home and the features:** the flag lives on `MainWindow`.

### Features (registry: `compago/features/__init__.py`)
- **YouTube-Pipeline:** its own full-width page.
  - Header "YouTube-Pipeline" with a subtitle and the item count.
  - Five columns: Idee → Skript → Aufnahme → Schnitt → Veröffentlicht.
  - "+" in Idee adds an idea; empty or whitespace-only titles are ignored.
  - Right-click a card: Weiter →, ← Zurück, Umbenennen, Löschen (asks first).
  - Pure rules (stage order, next/previous, title check, counts) live in
    `features/youtube_pipeline/logic.py`.
  - Same `content_items` table as before, so existing entries stay.
- **Aufgaben:** the task list on its own page (same `tasks` table).
- **Schnellstart:** single programs or folders on its own page (same `launchers` table).
  Its entries are also found by the command bar.
- **Command bar:** opens features too. "YouTube", "Pipeline" or "Ideen" →
  "YouTube-Pipeline öffnen".

### Performance (measured on the developer's PC, share of the whole machine)

| State | Compago CPU |
|---|---|
| Home (with process list) | ~0.75 % |
| Feature page | near 0 % (all readings paused) |
| Minimized | ~0.01 % |

- Live readings (CPU/RAM/disk, GPU, process list) only run while Home is visible,
  because only Home shows them.
- The process scan is the expensive part: about 0.6 s of work per scan.
- RAM is about 95 MB.

### Quality
- 85 `unittest` tests pass, and the run exits cleanly (exit code 0).
  - **5 glass tests** (`tests/test_glass.py`).
  - **1 command-bar test:** a workspace beats a feature on a tie ("Starte Auf" →
    Aufnahme, not Aufgaben).
  - Earlier full runs printed "OK" but crashed during Python's shutdown (left-over Qt
    windows). This is fixed by `ui/qt.py`.
  - Process and Wi-Fi scans no longer send Qt signals from worker threads. That could
    crash when a window closed mid-scan.
- **10 for the network status** (`tests/test_network.py`):
  - German and English `netsh` samples, BSSID vs SSID, disconnected / no service,
    garbled output → "unknown", cp850 umlauts
  - LAN fallback ignoring virtual adapters, Wi-Fi → LAN → Offline order
  - speed formatting and per-second deltas
  - the headless Home row, including greyed offline.
- **10 for the YouTube-Pipeline** (`tests/test_youtube_pipeline.py`): logic, storage
  through the feature, registry + command bar, and headless "open from rail, add, count
  updates".
- The old Studio tests were adapted to the new feature pages (`tests/test_features_ui.py`).
  The PC-tile test was dropped together with the tiles; Home's ring test covers those
  values.
- The rest covers storage, command matching, launching, monitors, greeting, onboarding
  and Home. UI tests use `COMPAGO_DB` temp databases and a mocked `os.startfile`.
- Screenshots: `docs/screenshot-home-network.png`, `docs/screenshot-home-workspaces.png`, `docs/screenshot-pipeline-feature.png`,
  `docs/screenshot-greeting.png`. Older ones (`screenshot-studio.png`,
  `screenshot-dashboard-1.png`, …) show earlier designs.

## Not done yet

- Upload schedule (the pill and "Kanal heute" have no data source).
- Channel statistics, the graph view, AI helpers.
- Automatic detection of installed apps (OBS, DaVinci Resolve …). Items are added by hand.
- Status checks such as "Mikro bereit" (device checks). Only paths and disk space are
  checked so far.
- Drag & drop: in the pipeline, and to reorder workspaces.
- GPU readings for AMD/Intel graphics (NVIDIA only, via `nvidia-smi`).
- Faster process scan: psutil reads each process separately. A single Windows system
  query (`NtQuerySystemInformation`) would cost much less, but needs low-level Windows
  code.
- In narrow windows (about 1100 px) Home scrolls sideways a little, and the temperature
  line gets cut off.

## Open decisions

- **Onboarding questions:** should they become creator-specific (platforms, content type,
  upload rhythm)?
- **Upload schedule:** a date on pipeline items, or its own planner?
- **Workspaces ↔ pipeline:** should a pipeline item ("Setup-Tour") link to a workspace?
  This is the first step toward the Node/Link graph.
- **Channel stats:** which platform first (YouTube?), and how to store API access safely.
- **Process scan:** worth switching to the faster Windows-only method?
