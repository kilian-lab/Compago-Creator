"""Small secrets (YouTube app key, refresh tokens), encrypted with Windows DPAPI.

Only the same Windows user on the same PC can decrypt them. The file lives next to the
database (`secrets.bin`) and is not part of the database, so backups don't carry it.
Elsewhere than Windows (tests on other systems) the data is only base64-encoded and this
module says so through `ENCRYPTED`.
"""

import base64
import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path

from ..storage.database import default_db_path

ENCRYPTED = os.name == "nt"
ENTROPY = b"NodusOS secrets v1"            # old name on purpose (Phase 52): changing it locks old secrets


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data):
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), buffer


def _crypt(data, protect):
    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    source, _keep1 = _blob(data)               # the buffers must live until the call is done
    entropy, _keep2 = _blob(ENTROPY)
    out = _Blob()
    if protect:
        ok = crypt32.CryptProtectData(ctypes.byref(source), "Compago", ctypes.byref(entropy), None, None, 0x1,
                                      ctypes.byref(out))
    else:
        ok = crypt32.CryptUnprotectData(ctypes.byref(source), None, ctypes.byref(entropy), None, None, 0x1,
                                        ctypes.byref(out))
    if not ok:
        raise OSError("Windows konnte die Daten nicht ver- oder entschlüsseln")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def protect(data):
    return _crypt(data, True) if ENCRYPTED else base64.b64encode(data)


def unprotect(data):
    return _crypt(data, False) if ENCRYPTED else base64.b64decode(data)


def path(db_path=None):
    return Path(default_db_path() if db_path is None else db_path).parent / "secrets.bin"


def load(db_path=None):
    p = path(db_path)
    if not p.exists():
        return {}
    try:
        return json.loads(unprotect(p.read_bytes()).decode("utf-8"))
    except (OSError, ValueError):
        return {}                    # another user, another PC, or a broken file: start empty


def save(values, db_path=None):
    p = path(db_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(protect(json.dumps(values).encode("utf-8")))
    os.replace(tmp, p)


def get(key, default=None, db_path=None):
    return load(db_path).get(key, default)


def put(key, value, db_path=None):
    values = load(db_path)
    if value is None:
        values.pop(key, None)
    else:
        values[key] = value
    save(values, db_path)
