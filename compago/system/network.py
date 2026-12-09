"""Network status: Wi-Fi (via `netsh wlan show interfaces`), cable (LAN) fallback, live speed.

Pure functions first (parsing, choosing, formatting – easy to test), then the small
NetworkMonitor that runs them. Nothing here contacts the internet.

Wi-Fi: Windows prints the status in the system language. Both German and English
labels are understood, e.g. "Status : Verbunden" / "State : connected".
"""

import os
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

import psutil
from PySide6.QtCore import QObject, QTimer, Signal

# Adapters that are not a real network cable (virtual switches, VPN taps, loopback …)
VIRTUAL_HINTS = ("loopback", "vethernet", "virtualbox", "vmware", "hyper-v", "wsl",
                 "bluetooth", "tap-", "tun", "npcap", "zerotier", "tailscale", "wintun", "vpn")
WIFI_HINTS = ("wi-fi", "wlan", "wifi", "wireless", "drahtlos")
UNAVAILABLE_HINTS = ("wlansvc", "keine drahtlose schnittstelle", "no wireless interface",
                     "is not running", "wird nicht ausgeführt")


# --- Wi-Fi parsing -------------------------------------------------------------------
def decode_output(raw):
    """netsh may answer in UTF-8 or in the old console code page (cp850)."""
    for codec in ("utf-8", "cp850"):
        try:
            return raw.decode(codec)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def _number(value):
    match = re.search(r"\d+(?:[.,]\d+)?", value or "")
    return float(match.group().replace(",", ".")) if match else None


def _blocks(text):
    """Split the output into one dict per interface ({lower-case label: value})."""
    blocks, current = [], {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, _, value = line.partition(":")
        key, value = key.strip().lower(), value.strip()
        if not key:
            continue
        if key == "name" and current:            # "Name : WLAN" starts the next interface
            blocks.append(current)
            current = {}
        current.setdefault(key, value)
    if current:
        blocks.append(current)
    return blocks


def _get(block, *needles):
    """Value of the first label that contains one of the needles."""
    for key, value in block.items():
        if any(n in key for n in needles):
            return value
    return None


def parse_wlan(text):
    """Parse `netsh wlan show interfaces`.

    Returns {"state": "connected" | "disconnected" | "unavailable" | "unknown",
             "ssid", "signal" (0..100), "rx_mbps", "tx_mbps", "radio"}.
    """
    result = {"state": "unknown", "ssid": None, "signal": None,
              "rx_mbps": None, "tx_mbps": None, "radio": None}
    lowered = (text or "").lower()
    if any(h in lowered for h in UNAVAILABLE_HINTS):
        result["state"] = "unavailable"          # no Wi-Fi service / adapter
        return result

    blocks = [b for b in _blocks(text or "") if "status" in b or "state" in b]
    if not blocks:
        return result
    def is_connected(b):
        state = (b.get("status") or b.get("state") or "").lower()
        return state.startswith(("verbunden", "connected"))
    block = next((b for b in blocks if is_connected(b)), blocks[0])
    if not is_connected(block):
        result["state"] = "disconnected"
        return result

    result["state"] = "connected"
    result["ssid"] = block.get("ssid")           # exact label – never "bssid" / "ap bssid"
    signal = _number(block.get("signal"))
    result["signal"] = int(signal) if signal is not None else None
    result["rx_mbps"] = _number(_get(block, "empfangsrate", "receive rate"))
    result["tx_mbps"] = _number(_get(block, "übertragungsrate", "bertragungsrate", "transmit rate"))
    result["radio"] = _get(block, "funktyp", "radio type")
    return result


# --- cable fallback ------------------------------------------------------------------
def pick_ethernet(if_stats):
    """Name and speed (Mbit/s) of an active real cable adapter, or None.

    `if_stats` looks like psutil.net_if_stats(): {name: obj with .isup and .speed}.
    """
    for name, stats in if_stats.items():
        lower = name.lower()
        if any(h in lower for h in VIRTUAL_HINTS) or any(h in lower for h in WIFI_HINTS):
            continue
        if stats.isup and stats.speed and stats.speed > 0:
            return name, stats.speed
    return None


def combine(wifi, ethernet):
    """One status for the UI: Wi-Fi if connected, else cable, else offline."""
    if wifi and wifi["state"] == "connected":
        return {"kind": "wifi", "label": "WLAN verbunden", "name": wifi["ssid"] or "WLAN",
                "signal": wifi["signal"], "link_mbps": wifi["rx_mbps"]}
    if ethernet:
        return {"kind": "lan", "label": "LAN verbunden", "name": "LAN",
                "signal": None, "link_mbps": ethernet[1]}
    return {"kind": "offline", "label": "Offline", "name": "Offline",
            "signal": None, "link_mbps": None}


# --- throughput ------------------------------------------------------------------------
def throughput(prev, now):
    """Bytes per second down/up between two (bytes_recv, bytes_sent, seconds) samples."""
    if not prev or not now:
        return 0.0, 0.0
    dt = now[2] - prev[2]
    if dt <= 0:
        return 0.0, 0.0
    down = max(now[0] - prev[0], 0) / dt          # counters can reset (e.g. adapter restart)
    up = max(now[1] - prev[1], 0) / dt
    return down, up


def format_rate(bytes_per_s):
    """0 -> '0 KB/s', 972800 -> '950 KB/s', 13002342 -> '12,4 MB/s' (German comma)."""
    kb = (bytes_per_s or 0) / 1024
    if kb < 1000:
        return f"{kb:.0f} KB/s"
    return f"{kb / 1024:.1f} MB/s".replace(".", ",")


def format_link(mbps):
    """Link speed: 866.7 -> '866,7 Mbit/s', 1000 -> '1 Gbit/s'."""
    if not mbps:
        return ""
    if mbps >= 1000:
        return f"{mbps / 1000:g} Gbit/s".replace(".", ",")
    return f"{mbps:g} Mbit/s".replace(".", ",")


# --- running it ------------------------------------------------------------------------
def read_wlan():
    """Run netsh (no console window) and parse it. Runs in the worker thread."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True,
                              timeout=5, creationflags=flags)
    except (OSError, subprocess.TimeoutExpired):
        return parse_wlan("")
    return parse_wlan(decode_output(done.stdout + done.stderr))


class NetworkMonitor(QObject):
    """Emits `updated(status)` every second while started.

    status = combine(...) plus "down"/"up" in bytes per second.
    Speed is read every second (cheap). netsh runs in a worker thread every 5 s,
    or only every 30 s when this PC has no Wi-Fi at all (no need to keep asking).
    """

    updated = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.latest = None
        self._wifi = None
        self._prev = None
        self._next_wifi_check = 0.0
        self._future = None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-net")
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

    def start(self):
        if not self._timer.isActive():
            self._prev = None
            self._tick()
            self._timer.start()

    def stop(self):
        self._timer.stop()

    def _tick(self):
        now = time.monotonic()
        # Pick up a finished Wi-Fi reading here, on the main thread. The worker thread
        # never touches Qt (signals from worker threads can crash on window close).
        if self._future is not None and self._future.done():
            future, self._future = self._future, None
            if future.exception() is None:
                self._store_wifi(future.result())
        if now >= self._next_wifi_check and self._future is None and os.name == "nt":
            self._future = self._pool.submit(read_wlan)
            self._next_wifi_check = now + 5
        counters = psutil.net_io_counters()
        sample = (counters.bytes_recv, counters.bytes_sent, now)
        down, up = throughput(self._prev, sample)
        self._prev = sample
        status = combine(self._wifi, pick_ethernet(psutil.net_if_stats()))
        status.update(down=down, up=up)
        self.latest = status
        self.updated.emit(status)

    def _store_wifi(self, wifi):
        self._wifi = wifi
        if wifi["state"] == "unavailable":           # no Wi-Fi on this PC: ask rarely
            self._next_wifi_check = time.monotonic() + 30
