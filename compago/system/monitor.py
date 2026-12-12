"""CPU, RAM and disk usage via psutil, sampled once per second.

`read_stats()` is a plain function (easy to test); `SystemMonitor` calls it on a
QTimer and keeps the last 60 samples for the sparklines.
"""

import os
from collections import deque

import psutil
from PySide6.QtCore import QObject, QTimer, Signal

HISTORY = 60          # samples kept per value (= 60 s)
GB = 1024 ** 3


def system_drive():
    """The system drive: normally 'C:\\' on Windows, the root '/' on Linux and macOS."""
    if os.name != "nt":
        return "/"
    return os.environ.get("SystemDrive", "C:") + "\\"


def read_stats():
    """One snapshot. All percentages are 0..100, sizes in GB."""
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(system_drive())
    return {
        # interval=None: compares with the previous call instead of sleeping,
        # so this never blocks the window.
        "cpu": psutil.cpu_percent(interval=None),
        "ram_used_gb": mem.used / GB,
        "ram_total_gb": mem.total / GB,
        "ram_percent": mem.percent,
        "disk_free_gb": disk.free / GB,
        "disk_total_gb": disk.total / GB,
        "disk_percent": disk.percent,
    }


class SystemMonitor(QObject):
    """Emits `updated(stats)` every second while started."""

    updated = Signal(dict)

    def __init__(self, parent=None, interval_ms=1000):
        super().__init__(parent)
        self.history = {key: deque(maxlen=HISTORY) for key in ("cpu", "ram", "disk")}
        self.latest = None
        psutil.cpu_percent(interval=None)   # first call only sets the starting point
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self.sample)

    def start(self):
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def sample(self):
        stats = read_stats()
        self.history["cpu"].append(stats["cpu"])
        self.history["ram"].append(stats["ram_percent"])
        self.history["disk"].append(stats["disk_percent"])
        self.latest = stats
        self.updated.emit(stats)
