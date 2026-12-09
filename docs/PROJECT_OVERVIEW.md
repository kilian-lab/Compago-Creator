# Project Overview

## Vision

Compago is a **desktop dashboard for content creators and their PC** (Python + PySide6).
It brings together what a creator needs every day: how the PC is doing, where each video
or post stands in the production pipeline, one-click workspaces that open the right apps
and folders, and — later — channel statistics. A neural-style graph connects projects,
apps, folders and platforms. AI is used only where it clearly helps (ideas, titles,
summaries); the app must be fully useful without it.

## Core areas

| Area | What it means | Status |
|---|---|---|
| **PC overview** | CPU, GPU, RAM, storage, running processes | Built: rings + top processes + GPU temperature (Home) |
| **Creator workflow** | Content pipeline *Idee → Skript → Aufnahme → Schnitt → Veröffentlicht*, tasks, upload schedule | Built: YouTube-Pipeline and Aufgaben features · Planned: upload schedule |
| **Quick start / workspaces** | One click opens a set of apps, folders and links (e.g. OBS, DaVinci Resolve, the project folder) | Built: workspaces + command bar (Home), Schnellstart feature |
| **Channel stats** | e.g. YouTube views and subscribers — needs an API connection | Planned (Phase 4) |
| **Neural graph** | Connects projects, apps, folders, videos, ideas and platforms | Planned (Phase 4) |
| **AI helpers** | Only where useful: ideas, titles, summaries — optional, off by default | Planned (Phase 5) |

## Current state

| Piece | Status |
|---|---|
| Design | Black/grey + one white accent. Home = Concept F "Workspaces"; everything else = features |
| Welcome + onboarding (name, what you do, what you want to achieve) | Exists (first start only) |
| Home: command bar (Ctrl+K), workspace cards, system rings, top processes, startup greeting | Exists |
| Features (rail icons): YouTube-Pipeline, Aufgaben, Schnellstart | Exist |
| Channel card on Home | Honest placeholder (no fake data) |
| Local storage (profile, workspaces, pipeline, tasks, launchers, settings) in SQLite | Exists |
| Automated tests (`unittest`) | 69 tests |
| Graph, channel stats, AI, upload schedule | Not built |

See [ROADMAP.md](ROADMAP.md) for the phases and [ARCHITECTURE.md](ARCHITECTURE.md) for the code layout.
