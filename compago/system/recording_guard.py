"""Aufnahme-Wächter (Phase 49): watch the PC while a recording program runs.

Developer, 05.12.2026: "Aufnahme-Wächter … baue das ein" – warn when too little space is free
for the recording or the graphics card gets too hot.

OBS does not tell other programs whether it is recording without an extra connection
(obs-websocket with a password). So the guard counts a recording program that is *open* as
"recording": that is when space and heat matter. The recording folder is read from OBS' own
settings (read only, nothing is changed); without OBS it falls back to the Videos folder.

Each warning comes once per recording session (dedupe key with the program's start time), plus
a second, sharper one when space is really low.
"""

import configparser
import shutil
from datetime import datetime
from pathlib import Path

import psutil
from PySide6.QtCore import QObject, QTimer, Signal

from . import desktop
from .gpu import GpuMonitor
from compago.i18n import tr

CHECK_MS = 15_000
RECORDERS = {"obs64.exe": "OBS", "obs32.exe": "OBS", "obs.exe": "OBS",
             "streamlabs obs.exe": "Streamlabs", "streamlabs desktop.exe": "Streamlabs",
             "xsplit.core.exe": "XSplit", "bandicam.exe": "Bandicam", "bdcam.exe": "Bandicam",
             # v0.65 Linux and macOS: OBS' process is just "obs"; Streamlabs Desktop exists for macOS
             "obs": "OBS", "streamlabs desktop": "Streamlabs"}
FREE_CHOICES = (10, 20, 50, 100)            # GB
HEAT_CHOICES = (75, 80, 85, 90)             # °C


def find_recorder(rows=None):
    """(program name, start datetime) of a running recording program, or None.

    rows: (exe name, start timestamp) pairs for tests; default: the running processes.
    """
    if rows is None:
        rows = []
        for proc in psutil.process_iter(["name", "create_time"]):
            info = proc.info
            if info.get("name"):
                rows.append((info["name"], info.get("create_time") or 0))
    found = [(RECORDERS[name.lower()], stamp) for name, stamp in rows if name and name.lower() in RECORDERS]
    if not found:
        return None
    name, stamp = min(found, key=lambda f: f[1])
    return name, datetime.fromtimestamp(stamp)


def _read_ini(path):
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    parser.optionxform = str
    try:
        parser.read_string(Path(path).read_text(encoding="utf-8-sig", errors="replace"))
    except (OSError, configparser.Error):
        return None
    return parser


def obs_record_folder(appdata=None):
    """OBS' recording folder from its own settings (read only), or None."""
    root = (Path(appdata) if appdata else desktop.config_dir()) / "obs-studio"   # ~/.config/obs-studio on Linux
    glob = _read_ini(root / "global.ini")
    if glob is None:
        return None
    profile = glob.get("Basic", "ProfileDir", fallback=None) or glob.get("Basic", "Profile", fallback=None)
    if not profile:
        return None
    basic = _read_ini(root / "basic" / "profiles" / profile / "basic.ini")
    if basic is None:
        return None
    advanced = basic.get("Output", "Mode", fallback="Simple").lower() == "advanced"
    folder = (basic.get("AdvOut", "RecFilePath", fallback=None) if advanced
              else basic.get("SimpleOutput", "FilePath", fallback=None))
    return folder or None


def record_folder():
    """Where recordings land: OBS' folder, else the Videos folder, else the home folder."""
    folder = obs_record_folder()
    if folder and Path(folder).exists():
        return folder
    for videos in (Path.home() / "Videos", Path.home() / "Movies"):          # macOS: Movies
        if videos.exists():
            return str(videos)
    return str(Path.home())


def free_gb(folder):
    try:
        return shutil.disk_usage(folder).free / 1e9
    except OSError:
        return None


def duration_text(seconds):
    minutes = int(max(seconds, 0) // 60)
    return f"{minutes // 60}:{minutes % 60:02d} h"


def warnings(session, free, temp, min_free_gb, max_temp_c):
    """Notification candidates for this check (pure). session: recorder start as text."""
    out = []
    if free is not None and free < min_free_gb:
        sharp = free < min_free_gb / 2
        out.append({"category": "aufnahme", "item_type": None, "item_id": None,
                    "key": f"aufnahme:disk{2 if sharp else 1}:{session}",
                    "title": tr("Kaum noch Platz für die Aufnahme") if sharp else tr("Wenig Platz für die Aufnahme"),
                    "body": tr("Nur noch {gb} GB frei im Aufnahme-Ordner. Platz schaffen oder die Aufnahme bald beenden.",
                               gb=f"{free:.0f}")})
    if temp is not None and temp >= max_temp_c:
        out.append({"category": "aufnahme", "item_type": None, "item_id": None,
                    "key": f"aufnahme:heat:{session}",
                    "title": tr("Grafikkarte wird heiß"),
                    "body": tr("Die GPU hat {temp} °C. Lüftung prüfen oder Aufnahme-Einstellungen senken.",
                               temp=f"{temp:.0f}")})
    return out


class RecordingGuard(QObject):
    """Checks every 15 s. `status(text)` for the overlay ('' = nothing recording),
    `alert(list of candidates)` for the notifier."""
    status = Signal(str)
    alert = Signal(list)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = dict(settings)
        self.session = None                         # (name, started) while a recorder runs
        self.folder = None
        self.gpu = GpuMonitor(self, interval_ms=5000)
        self.gpu.updated.connect(self._gpu_updated)
        self._temp = None
        self.timer = QTimer(self)
        self.timer.setInterval(CHECK_MS)
        self.timer.timeout.connect(self.check)
        self._first = QTimer(self)                  # first look shortly after start (own timer:
        self._first.setSingleShot(True)             # dies with the guard, never fires late)
        self._first.setInterval(2000)
        self._first.timeout.connect(self.check)

    def start(self):
        self.timer.start()
        self._first.start()

    def stop(self):
        self.timer.stop()
        self._first.stop()
        self.gpu.stop()
        self.session = None
        self.status.emit("")

    def _gpu_updated(self, stats):
        self._temp = stats.get("temp_c") if stats else None

    def check(self, now=None, recorder=None, free=None, temp=None):
        """One look. The keyword values replace the real ones in tests."""
        now = now or datetime.now()
        found = recorder if recorder is not None else find_recorder()
        if not found:
            if self.session:
                self.gpu.stop()
            self.session = None
            self.status.emit("")
            return []
        if self.session != found:                   # a (new) recording program started
            self.session = found
            self.folder = record_folder()
            self.gpu.start()
        name, started = found
        free = free if free is not None else free_gb(self.folder)
        temp = temp if temp is not None else self._temp
        parts = [tr("● {name} läuft seit {time}", name=name, time=duration_text((now - started).total_seconds()))]
        if free is not None:
            parts.append(tr("{gb} GB frei", gb=f"{free:.0f}"))
        self.status.emit("  ·  ".join(parts))
        found_warnings = warnings(started.isoformat(timespec="seconds"), free, temp,
                                  self.settings.get("guard_free_gb", 20), self.settings.get("guard_gpu_c", 85))
        if found_warnings:
            self.alert.emit(found_warnings)
        return found_warnings
