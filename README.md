# Compago Creator

![Compago Creator](docs/social-preview.png)

## Download

| | |
|---|---|
| **Windows 10/11** | [**Compago-Creator-Setup.exe**](https://github.com/kilian-lab/Compago-Creator/releases/latest/download/Compago-Creator-Setup.exe): download it and double-click |
| **Linux** | [**Compago-Creator-x86_64.AppImage**](https://github.com/kilian-lab/Compago-Creator/releases/latest/download/Compago-Creator-x86_64.AppImage): make it executable, then double-click |

There is also a download page you can send to friends, in all seven languages:
**[kilian-lab.github.io/Compago-Creator](https://kilian-lab.github.io/Compago-Creator/)**.

You only need that one file. No Python, no source code. After the first install Compago updates
itself (*Settings → About Compago*). Windows may show a blue SmartScreen box because the Setup
is not signed yet. Click *More info*, then *Run anyway*.

Compago Creator is a desktop app for people who make videos and posts. You plan your uploads in
it, keep ideas and projects together, track your channel numbers and write titles and
descriptions, with AI help if you want it. It can also start OBS recordings and open your video
editor. It works offline and keeps your data on your own PC. Runs on Windows and Linux.

> Status: **v0.69.0 Beta** (Windows 10/11 and Linux). The app is available in German, English,
> Spanish, French, Italian, Portuguese and Turkish.

![Home page with the studio dashboard](docs/screenshots/home.png)

## Features

The app has three parts: Create, Manage and Grow.

### Create
- **Ideas**: collect video and post ideas with categories and priority, turn them into posts.
- **Content Planner**: every post from idea → script → production → editing → scheduled →
  published, as a board and a calendar, per platform (YouTube, TikTok, Instagram, X,
  Threads, LinkedIn, Facebook, Twitch, Pinterest) and format (video, short, story, post,
  carousel, live, thread). Suggests the **best time to post** from your own upload history.
- **Media Library**: browse your footage, thumbnails and project files; tag them and link
  them to projects. Compago never deletes your files.
- **Tools**: helpers for titles, descriptions (with chapters), hashtags and captions.
  Optional **AI assistant**: either the Anthropic API with your own key, or a fully local
  model via [Ollama](https://ollama.com) (no account, nothing leaves your PC).
- **AI chat**: ask about your week, your numbers, your focus time or your Mediathek. Switch on
  "May act" (Claude only, off by default) and the assistant also gets things done: add projects,
  tasks, appointments, notes, posts and goals, change projects, tasks and posts, move
  appointments, start the focus timer, open
  pages and play files from the Mediathek. Everything it did is listed under its answer, and it
  never deletes on its own: a delete waits for your click. A local model only looks.

### Manage
- **Projects** with milestones, board and plan view; **Tasks** with subtasks, repeats and
  Kanban; a **Calendar** for posts, tasks and deadlines; a **Focus** timer.
- **OBS Studio**: start, stop and pause recording or streaming and switch scenes from the
  Home card (obs-websocket v5, built into OBS 28+).
- **Video editors**: Compago finds installed editors (DaVinci Resolve, Premiere Pro,
  CapCut, Filmora, VEGAS, Shotcut, Kdenlive, HitFilm, Lightworks) or any `.exe` you pick,
  and opens your latest recording there.

### Grow
- **Analytics**: followers, views, likes and comments per platform with growth charts,
  goals and history. Enter numbers by hand or fetch them.
- **YouTube**: public channel numbers with a free YouTube Data API key, or the full
  YouTube-Studio page after signing in with your own Google OAuth client.

### Everywhere
- A customisable **Home dashboard** (studio cards, KPIs, growth chart, upcoming posts, OBS).
- **Command bar** (Ctrl+K) to search and open anything, undo (Ctrl+Z), all shortcuts (F1).
- **Appearance**: several looks (Compago sage, Burgundy studio, Liquid Glass, Matt glass,
  Grey-white light mode …), accent colour, rounded corners, motion settings.
- Optional **app password** with lock screen, automatic daily **backups**, in-app
  **updates**, achievements and a posting streak.

## Screenshots

| | |
|---|---|
| ![Content Planner](docs/screenshots/planner.png) | ![Analytics](docs/screenshots/analytics.png) |
| **Content Planner** | **Analytics** |
| ![Tools](docs/screenshots/tools.png) | ![Integrations](docs/screenshots/integrations.png) |
| **Tools and AI assistant** | **Integrations (OBS, editors, YouTube)** |

All screenshots show demo data from a temporary database.

## Installation

### Option 1: Setup (recommended)
Download [`Compago-Creator-Setup.exe`](https://github.com/kilian-lab/Compago-Creator/releases/latest/download/Compago-Creator-Setup.exe)
(always the newest version) and run it. No Python needed.
The Setup is not code-signed yet, so Windows SmartScreen may warn you: click
*More info → Run anyway*.

### Linux: AppImage
Download [`Compago-Creator-x86_64.AppImage`](https://github.com/kilian-lab/Compago-Creator/releases/latest/download/Compago-Creator-x86_64.AppImage)
(always the newest version), make it executable and start it.
No installing, no Python needed. Runs on 64-bit Linux with glibc 2.35 or newer (Ubuntu 22.04+,
Debian 12+, Fedora 36+, Linux Mint 21+, openSUSE Leap 15.6+ and their relatives), on X11 and Wayland.

```bash
chmod +x Compago-Creator-x86_64.AppImage
./Compago-Creator-x86_64.AppImage
```

Or right-click the file → *Properties* → *Allow executing as program*, then double-click it.
Updates work like on Windows (*Settings → About Compago → Check for updates*): Compago replaces the
AppImage file in place, so keep it in a folder you can write to (for example `~/Applications`).
On Windows-only features: the Wi-Fi name is not shown on Linux, and programs without a Linux
version (Premiere Pro, CapCut, Office …) are simply not offered.

### Option 2: From source (only for developers)
Requirements: Windows 10/11 or Linux, and Python 3.12.

```powershell
git clone https://github.com/kilian-lab/Compago-Creator.git Compago
cd Compago
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

On Linux: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python main.py`.

## Where your data lives

Everything you enter is stored locally in `%APPDATA%\Compago\compago.db` (SQLite), with
automatic backups in `%APPDATA%\Compago\backups\`. On Linux the folder is
`~/.local/share/Compago/`. API keys, OAuth tokens and the OBS password are encrypted with Windows
DPAPI for your user account; on Linux they go into the system keyring (GNOME Keyring or KWallet).
Without a keyring they are kept in a file only your user can read. Nothing is sent anywhere
unless you connect a service yourself. Compago ships **no** API keys or OAuth client
files. Every user brings their own.

Set the environment variable `COMPAGO_DB` to a file path to run Compago with a separate
database (useful for testing).

## Connecting services (all optional)

| Service | What you need |
|---|---|
| YouTube public numbers | A free YouTube Data API v3 key from the Google Cloud Console |
| YouTube-Studio (private analytics) | Your own Google OAuth client (type "Desktop app", JSON file) |
| AI assistant (cloud) | An Anthropic API key (console.anthropic.com, needs API credit) |
| AI assistant (local) | Ollama installed, e.g. `ollama pull llama3.1:8b` |
| OBS Studio | OBS 28+ with *Tools → WebSocket Server Settings* enabled (host, port, password) |
| Video editor | Nothing. Compago finds installed editors by itself (on Linux: DaVinci Resolve, Kdenlive, Shotcut, Lightworks, also as Flatpak), or pick any program |

## Development

Run all tests (about 10 minutes). A throwaway `APPDATA` keeps them away from your real data:

```powershell
$env:APPDATA = (New-Item -ItemType Directory -Force "$env:TEMP\compago-test").FullName; .venv\Scripts\python -m unittest discover -s tests
```

- `docs/ARCHITECTURE.md` explains how the app is built, `docs/CHANGELOG.md` lists every version.
- `tools/make_setup.py` builds the Setup (needs PyInstaller and Inno Setup 6);
  `tools/make_release.py` builds a source zip; `tools/make_appimage.py` builds the Linux AppImage.
- Linux: GitHub Actions (`.github/workflows/linux.yml`) runs all tests on Ubuntu for every push and,
  when a release is published, builds the AppImage and attaches it with `latest-linux.json`.
  Locally: `QT_QPA_PLATFORM=offscreen python -m pytest -q`.
- Layout: `compago/features/` (one package per page), `compago/storage/` (SQLite stores and
  migrations), `compago/integrations/` (YouTube, AI, OBS, editors, updater), `compago/ui/`
  (shell, theme, widgets), `compago/i18n/` (translations), `tests/` (unittest).

## Built with Claude

Compago Creator is built with **Claude** (Anthropic) as co-developer. Commits written together
carry the trailer `Co-Authored-By: Claude <noreply@anthropic.com>`.

## License

Copyright © 2026 Compago. All rights reserved, see [LICENSE](LICENSE).
Third-party components and their licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
