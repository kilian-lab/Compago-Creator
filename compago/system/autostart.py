"""Start Compago with Windows (Einstellungen → Allgemein, Phase 38).

One value under HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run – the
normal place for per-user autostart (also listed in Task Manager → Autostart). No admin
rights; turning it off removes the value again. Only the user's switch calls `set_enabled`.
"""

import sys

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
NAME = "Compago"


def command():
    """The start command, quoted: pythonw + main.py from source, Compago.exe when installed."""
    from .app_path import start_command
    return " ".join(f'"{part}"' for part in start_command())


def supported():
    return sys.platform == "win32"


def _winreg():
    import winreg
    return winreg


def is_enabled(key=RUN_KEY):
    if not supported():
        return False
    reg = _winreg()
    try:
        with reg.OpenKey(reg.HKEY_CURRENT_USER, key) as k:
            reg.QueryValueEx(k, NAME)
            return True
    except OSError:
        return False


def set_enabled(on, key=RUN_KEY):
    """Returns the new state (False when not on Windows)."""
    if not supported():
        return False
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
