"""All processes with one single Windows call (ctypes, no extra library).

Why not psutil here: for protected processes psutil asks Windows for the WHOLE process list
again and again (~170 × 5 ms on a test PC) and keeps Python's lock meanwhile, so even a
background thread froze the window for up to 0.8 s every 2 s (measured with
tools/lag_report.py). One call returns everything, and ctypes releases the lock.
"""

import ctypes
import os
import struct
import sys
import threading
import time

AVAILABLE = os.name == "nt" and sys.maxsize > 2 ** 32      # the offsets below are for 64 bit
_SYSTEM_PROCESS_INFORMATION = 5
_STATUS_TOO_SMALL = 0xC0000004
_QUERY_LIMITED = 0x1000
_HEAD = struct.Struct("<I28xqqqH6xQ8xQ")                    # next, create, user, kernel, name length/buffer, pid
_WORKING_SET = struct.Struct("<Q")                          # at byte 144
_ENTRY_MIN = 152

_lock = threading.Lock()
_previous = {}                  # (pid, create time) -> CPU time (100 ns units)
_previous_at = None
_paths = {}                     # (pid, create time) -> exe path or ""
_buffer_size = 1 << 20

if AVAILABLE:
    _ntdll = ctypes.WinDLL("ntdll")
    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _query = _ntdll.NtQuerySystemInformation
    _query.argtypes = [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    _query.restype = ctypes.c_ulong
    _kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    _kernel.OpenProcess.restype = ctypes.c_void_p
    _kernel.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p,
                                                   ctypes.POINTER(ctypes.c_ulong)]


def _snapshot():
    """(buffer, its address) with Windows' process list."""
    global _buffer_size
    for _ in range(6):
        buffer = ctypes.create_string_buffer(_buffer_size)
        needed = ctypes.c_ulong(0)
        status = _query(_SYSTEM_PROCESS_INFORMATION, buffer, _buffer_size, ctypes.byref(needed))
        if status == 0:
            return buffer
        if status != _STATUS_TOO_SMALL:
            break
        _buffer_size = max(needed.value, _buffer_size) + (1 << 18)
    raise OSError("NtQuerySystemInformation failed")


def _exe_path(pid):
    handle = _kernel.OpenProcess(_QUERY_LIMITED, 0, pid)
    if not handle:
        return ""                                          # protected process: no path
    try:
        size = ctypes.c_ulong(1024)
        text = ctypes.create_unicode_buffer(size.value)
        return text.value if _kernel.QueryFullProcessImageNameW(handle, 0, text, ctypes.byref(size)) else ""
    finally:
        _kernel.CloseHandle(handle)


def read():
    """[{pid, name, cpu (% of one core since the last call), rss (bytes), exe}] – pid 0 left out.
    The first call reports 0 % CPU everywhere, because there is nothing to compare with yet."""
    global _previous, _previous_at, _paths
    with _lock:
        buffer = _snapshot()
        now = time.perf_counter()
        elapsed = (now - _previous_at) * 1e7 if _previous_at else None
        base, raw = ctypes.addressof(buffer), buffer.raw
        rows, times, paths, offset = [], {}, {}, 0
        while offset + _ENTRY_MIN <= len(raw):
            step, created, user, kernel, length, name_at, pid = _HEAD.unpack_from(raw, offset)
            if pid:
                key = (pid, created)
                used = user + kernel
                times[key] = used
                before = _previous.get(key)
                cpu = 100.0 * (used - before) / elapsed if elapsed and before is not None else 0.0
                start = name_at - base
                name = raw[start:start + length].decode("utf-16-le", "replace") if name_at else ""
                path = _paths.get(key)
                paths[key] = path = _exe_path(pid) if path is None else path
                rows.append({"pid": pid, "name": name, "cpu": max(cpu, 0.0), "exe": path,
                             "rss": _WORKING_SET.unpack_from(raw, offset + 144)[0]})
            if not step:
                break
            offset += step
        _previous, _previous_at, _paths = times, now, paths
        return rows
