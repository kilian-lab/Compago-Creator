"""How Compago is started again (restart, Windows autostart) – from source or installed.

Phase 51: the Setup installs a packed Compago.exe (PyInstaller) without Python. There
`sys.frozen` is set and the exe itself is the program; from source it is pythonw + main.py.
"""

import sys
from pathlib import Path


def frozen():
    return bool(getattr(sys, "frozen", False))


def start_command():
    """[program, arguments …] that starts Compago like a double click."""
    if frozen():
        return [sys.executable]
    exe = Path(sys.executable)
    windowless = exe.with_name("pythonw.exe")
    if windowless.exists():
        exe = windowless
    return [str(exe), str(Path(__file__).resolve().parents[2] / "main.py")]


def start_folder():
    return str(Path(start_command()[-1]).parent)
