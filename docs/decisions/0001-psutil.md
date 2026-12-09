# Decision 0001 — Add `psutil` for the PC overview

_Date: 2026-11-28 · Status: accepted_

## What we needed

The dashboard's PC tiles show **real** CPU usage, RAM usage and free disk space,
updated every second.

## Why not only Python and Qt?

Python's standard library can tell you the disk size (`shutil.disk_usage`), but **not**
CPU usage or RAM usage on Windows. Getting those ourselves would mean calling Windows
system functions directly (`ctypes`, performance counters) — a lot of fragile,
Windows-only code that is easy to get wrong. Qt has nothing for this either.

## Why `psutil`

- It is the standard Python tool for exactly this job and is used by a huge number of
  projects, so it is well tested.
- It is small, has no further dependencies, and ships ready-made Windows builds
  (no compiler needed).
- It works the same on Windows, macOS and Linux, should Compago ever run elsewhere.
- `psutil.cpu_percent(interval=None)` does not pause the program; it compares with the
  previous call. So sampling once per second keeps the window smooth and Compago cheap.

The version is pinned in `requirements.txt` (`psutil==7.2.2`) so every install behaves
the same.

## What psutil does *not* do: GPU

psutil cannot read GPU usage. For NVIDIA cards, the driver includes a command-line tool,
**`nvidia-smi`**, which Compago runs every 2 seconds in the background (via Qt's
`QProcess`, no new dependency). If `nvidia-smi` is missing (e.g. AMD or Intel graphics),
the GPU tile honestly shows "Nicht verfügbar". Other vendors can be looked at later.
