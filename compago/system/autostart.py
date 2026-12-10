"""Start Compago with the computer (Einstellungen → Allgemein, Phase 38).

Windows: one value under HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run – the
normal place for per-user autostart (also listed in Task Manager → Autostart).
Linux (v0.65): a `compago.desktop` file in ~/.config/autostart – the freedesktop standard that
GNOME, KDE, Xfce and Cinnamon read.
No admin rights; turning it off removes the value/file again. Only the user's switch calls
`set_enabled`.
"""

import os
import shlex
import sys
from pathlib import Path

WINDOWS_LABEL = sys.platform == "win32"     # "Mit Windows starten" vs. "Beim Anmelden starten"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Compago"


def command():
    """The start command, quoted: pythonw + main.py from source, Compago.exe when installed."""
    from .app_path import start_command
    return " ".join(f'"{part}"' for part in start_command())


def supported():
    return sys.platform == "win32" or sys.platform.startswith("linux")


def desktop_file():
    """~/.config/autostart/compago.desktop (or below $XDG_CONFIG_HOME)."""
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "autostart" / "compago.desktop"


def desktop_entry():
    from .. import APP_NAME
    from .app_path import start_command
    return ("[Desktop Entry]\nType=Application\n"
            f"Name={APP_NAME}\n"
            f"Exec={shlex.join(start_command())}\n"
            "Icon=compago\nTerminal=false\nX-GNOME-Autostart-enabled=true\n")


def _winreg():
    import winreg
    return winreg


def is_enabled(key=RUN_KEY):
    if not supported():
        return False
    if sys.platform != "win32":
        return desktop_file().is_file()
    reg = _winreg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key) as k:
            reg.QueryValueEx(k, NAME)
            return True
    except OSError:
        return False


def set_enabled(on, key=RUN_KEY):
    """Returns the new state (False where autostart is not supported)."""
    if not supported():
        return False
    if sys.platform != "win32":
        path = desktop_file()
        if on:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(desktop_entry(), encoding="utf-8")
        else:
            path.unlink(missing_ok=True)
        return is_enabled(key)
    reg = _winreg()
    with reg.CreateKey(reg.HKEY_CURRENT_USER, key) as k:
        if on:
            reg.SetValueEx(k, NAME, 0, reg.REG_SZ, command())
        else:
            try:
                reg.DeleteValue(k, NAME)
            except OSError:
                pass
    return is_enabled(key)
