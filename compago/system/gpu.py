"""GPU usage via NVIDIA's `nvidia-smi` tool, if it is installed.

psutil cannot read GPU usage. NVIDIA drivers ship `nvidia-smi`, a small
command-line tool that prints it. We run it every 2 s with QProcess, which works
in the background, so the window never waits for it.
Without nvidia-smi (e.g. AMD/Intel graphics) `available` is False and the
dashboard says so honestly.
"""

import shutil
from collections import deque

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

HISTORY = 60
QUERY = ["--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu,name,"
         "clocks.current.graphics,power.draw",
         "--format=csv,noheader,nounits"]


def find_nvidia_smi():
    return shutil.which("nvidia-smi")


def parse_nvidia_smi(output):
    """'11, 1234, 8192, 54, NVIDIA GeForce RTX 3060 Ti' -> dict, or None if unreadable.

    Newer output ends with clock (MHz) and power (W). Only the first GPU is used. Temperature may be '[N/A]' on some cards -> None.
    """
    line = output.strip().splitlines()[0] if output.strip() else ""
    parts = [p.strip() for p in line.split(",")]
    if len(parts) < 5:
        return None
    try:
        stats = {
            "util": float(parts[0]),
            "mem_used_gb": float(parts[1]) / 1024,     # nvidia-smi reports MiB
            "mem_total_gb": float(parts[2]) / 1024,
            "name": ", ".join(parts[4:-2] if len(parts) >= 7 else parts[4:]),
        }
    except ValueError:
        return None
    try:
        stats["temp_c"] = float(parts[3])
    except ValueError:
        stats["temp_c"] = None
    for key, text in (("clock_mhz", parts[-2]), ("power_w", parts[-1])):
        try:
            stats[key] = float(text) if len(parts) >= 7 else None
        except ValueError:                       # "[N/A]" on some cards
            stats[key] = None
    return stats


class GpuMonitor(QObject):
    """Emits `updated(stats_or_None)` every 2 s while started."""

    updated = Signal(object)

    def __init__(self, parent=None, interval_ms=2000):
        super().__init__(parent)
        self._exe = find_nvidia_smi()
        self.history = deque(maxlen=HISTORY)
        self.latest = None
        self._process = QProcess(self)
        self._process.finished.connect(self._read_result)
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self._ask)

    @property
    def available(self):
        return self._exe is not None

    def start(self):
        if self.available:
            self._ask()
            self._timer.start()

    def stop(self):
        self._timer.stop()
        if self._process.state() != QProcess.NotRunning:
            self._process.kill()
            self._process.waitForFinished(500)

    def _ask(self):
        if self._process.state() == QProcess.NotRunning:   # never run two at once
            self._process.start(self._exe, QUERY)

    def _read_result(self):
        output = bytes(self._process.readAllStandardOutput()).decode("utf-8", "replace")
        stats = parse_nvidia_smi(output)
        if stats:
            self.history.append(stats["util"])
        self.latest = stats
        self.updated.emit(stats)
