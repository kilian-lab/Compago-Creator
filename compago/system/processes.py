"""Top processes by CPU, scanned every 2 s in a background thread.

The scan runs in a worker thread; the main thread picks the result up. On 64-bit Windows it
uses winprocs.py (one Windows call), because psutil's scan blocked the window even from the
thread. Elsewhere psutil is the fallback.
"""

from concurrent.futures import ThreadPoolExecutor

import psutil
from PySide6.QtCore import QObject, QTimer, Signal

from . import winprocs

GB = 1024 ** 3
IGNORED = {"System Idle Process", "Idle", ""}


def group_processes(rows, cpu_count, limit=4):
    """Group raw rows by name and return the top `limit` by CPU.

    rows: dicts with name, cpu (psutil per-process %, can exceed 100 on multi-core),
    rss (bytes). CPU is divided by cpu_count so it reads like Task Manager (0..100).
    """
    groups = {}
    for row in rows:
        if row["name"] in IGNORED:
            continue
        cpu, rss = groups.get(row["name"], (0.0, 0))
        groups[row["name"]] = (cpu + (row["cpu"] or 0.0) / max(cpu_count, 1), rss + (row["rss"] or 0))
    top = sorted(groups.items(), key=lambda kv: (-kv[1][0], -kv[1][1]))[:limit]
    return [{"name": name[:-4] if name.lower().endswith(".exe") else name,
             "cpu": cpu, "ram_gb": rss / GB} for name, (cpu, rss) in top]


def scan(limit=4):
    """One full scan. Also returns the set of running .exe paths (lower-case)."""
    if winprocs.AVAILABLE:
        try:
            rows = winprocs.read()
            return _result(rows, {r["exe"].lower() for r in rows if r["exe"]}, limit)
        except OSError:
            pass                                 # fall back to psutil
    rows, exes = [], set()
    for proc in psutil.process_iter(["name", "cpu_percent", "memory_info", "exe"]):
        info = proc.info
        if proc.pid == 0:
            continue
        if info.get("exe"):
            exes.add(info["exe"].lower())
        mem = info.get("memory_info")
        rows.append({"name": info.get("name") or "", "cpu": info.get("cpu_percent"),
                     "rss": mem.rss if mem else 0})
    return _result(rows, exes, limit)


def _result(rows, exes, limit):
    cpus = psutil.cpu_count() or 1
    return {"top": group_processes(rows, cpus, limit), "all": group_processes(rows, cpus, None),
            "running_exes": exes}


class ProcessMonitor(QObject):
    """Emits `updated({'top': [...], 'running_exes': {...}})` every 2 s while started."""

    updated = Signal(dict)

    def __init__(self, parent=None, interval_ms=2000):
        super().__init__(parent)
        self.latest = {"top": [], "running_exes": set()}
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-proc")
        self._future = None
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self._tick)
        # The worker thread never touches Qt: the main thread checks for the finished
        # result every 100 ms. (Signals emitted from a worker thread can crash if the
        # window is closed while a scan is still running.)
        self._poll = QTimer(self)
        self._poll.setInterval(100)
        self._poll.timeout.connect(self._collect)

    def start(self):
        if self._timer.isActive():
            return
        self._tick()
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def _tick(self):
        if self._future is None:                 # never two scans at once
            self._future = self._pool.submit(scan)
            self._poll.start()

    def _collect(self):
        if self._future is None or not self._future.done():
            return
        future, self._future = self._future, None
        self._poll.stop()
        if future.exception() is None:
            self.latest = future.result()
            self.updated.emit(self.latest)
