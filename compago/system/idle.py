"""Seconds since the last keyboard or mouse input anywhere on the PC (for the auto lock).

Windows: GetLastInputInfo – one cheap call, polled every few seconds by the main window.
An app-wide Qt event filter would run Python for every event (see ui/live.py), and would
miss that the user is busy in another program. Elsewhere: None (no auto lock).
"""

import sys


def seconds():
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

    info = LASTINPUTINFO()
    info.cbSize = ctypes.sizeof(info)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
        return None
    now = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
    return ((now - info.dwTime) & 0xFFFFFFFF) / 1000.0
