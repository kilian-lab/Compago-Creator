"""Extra PC readings for the System Monitor page (all real, psutil + the standard library).

Nothing here is guessed: if Windows doesn't tell us a value, the function returns None
and the page shows "–".
"""

import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timedelta

import psutil
from compago.i18n import tr
from compago import APP_NAME

GB = 1024 ** 3


def _cpu_model_unix():
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                 text=True, timeout=3).stdout.strip()
            return out or None
        with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.lower().startswith(("model name", "hardware")):
                    return line.split(":", 1)[1].strip() or None
    except (OSError, subprocess.SubprocessError):
        return None
    return None


def cpu_model():
    """'AMD Ryzen 7 5800X 8-Core Processor' from the Windows registry (Linux: /proc/cpuinfo,
    macOS: sysctl); platform fallback."""
    if not sys.platform.startswith("win"):
        return _cpu_model_unix() or platform.processor() or None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    except (ImportError, OSError):
        return platform.processor() or None


def cpu_info():
    freq = None
    try:
        f = psutil.cpu_freq()
        if f:
            freq = {"current_mhz": f.current or None, "max_mhz": f.max or None}
    except (OSError, NotImplementedError):
        pass
    return {"model": cpu_model(), "cores": psutil.cpu_count(logical=False),
            "threads": psutil.cpu_count(logical=True), "freq": freq}


def per_core():
    """Utilisation per logical core since the previous call (first call: zeros)."""
    return psutil.cpu_percent(interval=None, percpu=True)


def memory():
    m = psutil.virtual_memory()
    return {"total_gb": m.total / GB, "used_gb": m.used / GB, "available_gb": m.available / GB,
            "percent": m.percent}


def partitions():
    """Every ready drive: mount, file system, total/used/free GB, percent."""
    out = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or not part.fstype:
            continue
        try:
            u = psutil.disk_usage(part.mountpoint)
        except OSError:                       # e.g. an empty card reader
            continue
        out.append({"mount": part.mountpoint, "fs": part.fstype, "total_gb": u.total / GB,
                    "used_gb": u.used / GB, "free_gb": u.free / GB, "percent": u.percent})
    return out


class DiskRate:
    """Read/write speed: compares disk counters with the previous call."""

    def __init__(self):
        self._last = None

    def sample(self, now=None):
        now = now if now is not None else time.monotonic()
        try:
            c = psutil.disk_io_counters()
        except (OSError, RuntimeError):
            c = None
        if c is None:
            return None
        result = None
        if self._last:
            t0, r0, w0, busy0 = self._last
            dt = max(now - t0, 1e-6)
            result = {"read_bps": (c.read_bytes - r0) / dt, "write_bps": (c.write_bytes - w0) / dt}
        self._last = (now, c.read_bytes, c.write_bytes, getattr(c, "busy_time", 0))
        return result


def uptime(now=None):
    boot = datetime.fromtimestamp(psutil.boot_time())
    return (now or datetime.now()) - boot


def format_uptime(delta):
    total = int(delta.total_seconds())
    days, rest = divmod(total, 86400)
    hours, rest = divmod(rest, 3600)
    minutes = rest // 60
    return (tr("{n} T.", n=days) + " " if days else "") + tr("{h} Std. {m} Min.", h=hours, m=minutes)


def system_info():
    return {"os": f"{platform.system()} {platform.release()} ({platform.version()})",
            "computer": platform.node(), "python": platform.python_version(),
            "boot": datetime.fromtimestamp(psutil.boot_time())}


def format_bytes_rate(bps):
    if bps is None:
        return "–"
    for unit, size in (("GB/s", 1e9), ("MB/s", 1e6), ("KB/s", 1e3)):
        if bps >= size:
            return f"{bps / size:.1f} {unit}".replace(".", ",")
    return f"{bps:.0f} B/s"


def report(stats=None, gpu=None, processes=(), now=None):
    """A plain-text resource report (for 'Bericht exportieren')."""
    now = now or datetime.now()
    cpu = cpu_info()
    mem = memory()
    lines = [f"{APP_NAME} – Systembericht ({now:%d.%m.%Y %H:%M})", "",
             f"System: {system_info()['os']}",
             f"Laufzeit: {format_uptime(uptime(now))}",
             f"CPU: {cpu['model'] or '–'} ({cpu['cores']} Kerne / {cpu['threads']} Threads)"]
    if stats:
        lines.append(f"CPU-Auslastung: {stats['cpu']:.0f} %")
    lines.append(f"RAM: {mem['used_gb']:.1f} von {mem['total_gb']:.1f} GB ({mem['percent']:.0f} %)")
    if gpu:
        lines.append(f"GPU: {gpu['name']} – {gpu['util']:.0f} %, VRAM {gpu['mem_used_gb']:.1f}/"
                     f"{gpu['mem_total_gb']:.1f} GB" + (f", {gpu['temp_c']:.0f} °C" if gpu.get("temp_c") is not None else ""))
    else:
        lines.append("GPU: nicht verfügbar (kein nvidia-smi)")
    lines += ["", "Laufwerke:"]
    for p in partitions():
        lines.append(f"  {p['mount']} {p['fs']}: {p['free_gb']:.0f} GB frei von {p['total_gb']:.0f} GB")
    if processes:
        lines += ["", "Top-Prozesse (CPU %, RAM GB):"]
        for p in list(processes)[:15]:
            lines.append(f"  {p['name']}: {p['cpu']:.1f} %, {p['ram_gb']:.2f} GB")
    return "\n".join(lines) + "\n"


def startfile_safe(path):
    from .desktop import open_path
    open_path(path)     # opens the report the user just saved
