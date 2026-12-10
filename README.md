# Compago Creator

![Compago Creator – the software that grows with you](docs/social-preview.png)

*The app grows with you*

**Compago Creator** is a Windows desktop app for content creators: plan your posts, keep
ideas and projects in one place, follow your channel numbers, write titles and
descriptions with optional AI help, and control OBS and your video editor – offline
first, with your data on your own PC.

> Status: **v0.64.3 Beta** (Windows 10/11). The app is available in German, English,
> Spanish, French, Italian, Portuguese and Turkish.

![Home – the studio dashboard](docs/screenshots/home.png)

## Features

Compago is organised in three pillars: **Create**, **Manage** and **Grow**.

### Create
- **Ideas** – collect video and post ideas with categories and priority, turn them into posts.
- **Content Planner** – every post from idea → script → production → editing → scheduled →
  published, as a board and a calendar, per platform (YouTube, TikTok, Instagram, X,
  Threads, LinkedIn, Facebook, Twitch, Pinterest) and format (video, short, story, post,
  carousel, live, thread). Suggests the **best time to post** from your own upload history.
- **Media Library** – browse your footage, thumbnails and project files; tag them and link
  them to projects. Compago never deletes your files.
- **Tools** – helpers for titles, descriptions (with chapters), hashtags and captions.
  Optional **AI assistant**: either the Anthropic API with your own key, or a fully local
  model via [Ollama](https://ollama.com) (no account, nothing leaves your PC).
- **AI chat** – ask about your week or your numbers and let the assistant add appointments,
  tasks, posts, ideas and notes for you. It reads all of Compago, but never deletes or changes
  existing entries; everything it adds is listed under its answer.

### Manage
- **Projects** with milestones, board and plan view; **Tasks** with subtasks, repeats and
  Kanban; a **Calendar** for posts, tasks and deadlines; a **Focus** timer.
- **OBS Studio** – start, stop and pause recording or streaming and switch scenes from the
  Home card (obs-websocket v5, built into OBS 28+).
- **Video editors** – Compago finds installed editors (DaVinci Resolve, Premiere Pro,
  CapCut, Filmora, VEGAS, Shotcut, Kdenlive, HitFilm, Lightworks) or any `.exe` you pick,
  and opens your latest recording there.

### Grow
- **Analytics** – followers, views, likes and comments per platform with growth charts,
  goals and history. Enter numbers by hand or fetch them.
- **YouTube** – public channel numbers with a free YouTube Data API key, or the full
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
Download `Compago-Creator-Setup-v<version>-beta.exe` from the
[Releases](https://github.com/kilian-lab/Compago-Creator/releases) page and run it. No Python needed.
The Setup is not code-signed yet, so Windows SmartScreen may warn you: click
*More info → Run anyway*.

### Option 2: From source
Requirements: Windows 10/11 and Python 3.12.

```powershell
git clone https://github.com/kilian-lab/Compago-Creator.git Compago
cd Compago
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

## Where your data lives

Everything you enter is stored locally in `%APPDATA%\Compago\compago.db` (SQLite), with
automatic backups in `%APPDATA%\Compago\backups\`. API keys, OAuth tokens and the OBS
password are encrypted with Windows DPAPI for your user account. Nothing is sent anywhere
unless you connect a service yourself. Compago ships **no** API keys or OAuth client
files – every user brings their own.

Set the environment variable `COMPAGO_DB` to a file path to run Compago with a separate
database (useful for testing).

## Connecting services (all optional)

| Service | What you need |
|---|---|
| YouTube public numbers | A free YouTube Data API v3 key from the Google Cloud Console |
| YouTube-Studio (private analytics) | Your own Google OAuth client (type "Desktop app", JSON file) |
| AI assistant – cloud | An Anthropic API key (console.anthropic.com, needs API credit) |
| AI assistant – local | Ollama installed, e.g. `ollama pull llama3.1:8b` |
| OBS Studio | OBS 28+ with *Tools → WebSocket Server Settings* enabled (host, port, password) |
| Video editor | Nothing – installed editors are found automatically, or pick any `.exe` |

## Development

Run all tests (about 10 minutes). A throwaway `APPDATA` keeps them away from your real data:

```powershell
$env:APPDATA = (New-Item -ItemType Directory -Force "$env:TEMP\compago-test").FullName; .venv\Scripts\python -m unittest discover -s tests
```

- `docs/ARCHITECTURE.md` explains how the app is built, `docs/CHANGELOG.md` lists every version.
- `tools/make_setup.py` builds the Setup (needs PyInstaller and Inno Setup 6);
  `tools/make_release.py` builds a source zip.
- Layout: `compago/features/` (one package per page), `compago/storage/` (SQLite stores and
  migrations), `compago/integrations/` (YouTube, AI, OBS, editors, updater), `compago/ui/`
  (shell, theme, widgets), `compago/i18n/` (translations), `tests/` (unittest).

## Built with Claude

Compago Creator is built with **Claude** (Anthropic) as co-developer. Commits written together
carry the trailer `Co-Authored-By: Claude <noreply@anthropic.com>`.

## License

Copyright © 2026 Compago. All rights reserved – see [LICENSE](LICENSE).
Third-party components and their licenses: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
