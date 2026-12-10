"""Small secrets (YouTube app key, refresh tokens, Claude and OBS keys), kept safe per system.

- Windows: encrypted with DPAPI. Only the same Windows user on the same PC can decrypt them.
  The file lives next to the database (`secrets.bin`) and is not part of the database, so
  backups don't carry it.
- Linux and macOS (v0.65): the whole set is one entry in the system's key store – the Secret
  Service on Linux (GNOME Keyring, KWallet), the Keychain on macOS – through `keyring`.
  Only for the real database (db_path None); tests with their own database never touch it.
- Without a key store (a Linux without GNOME Keyring/KWallet, tests): `secrets.bin`, only
  base64-encoded but readable by this user alone (0600). `ENCRYPTED` / `encrypted()` say so.
"""

import base64
import ctypes
import json
import os
from ctypes import wintypes
from pathlib import Path

from ..storage.database import default_db_path

ENCRYPTED = os.name == "nt"
KEYRING_SERVICE = "Compago"
ENTROPY = b"Compago secrets v1"            # changing it makes every stored secret unreadable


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


def _store(db_path=None):
    """The system key store (keyring module) when it can be used for this database, else None."""
    if ENCRYPTED or db_path is not None or os.environ.get("COMPAGO_DB") or os.environ.get("COMPAGO_NO_KEYRING"):
        return None
    try:
        import keyring
        from keyring.backends import fail
        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring
    except Exception:                 # not installed, or no D-Bus / Secret Service
        return None


def _account(db_path=None):
    return str(path(db_path).parent)


def encrypted(db_path=None):
    """True when the secrets are really protected (DPAPI or a system key store)."""
    return ENCRYPTED or _store(db_path) is not None


def _load_file(p):
    if not p.exists():
        return {}
    try:
        return json.loads(unprotect(p.read_bytes()).decode("utf-8"))
    except (OSError, ValueError):
        return {}                    # another user, another PC, or a broken file: start empty


def load(db_path=None):
    p = path(db_path)
    store = _store(db_path)
    if store is not None:
        try:
            text = store.get_password(KEYRING_SERVICE, _account(db_path))
        except Exception:
            text = None
        if text is not None:
            try:
                return json.loads(text)
            except ValueError:
                return {}
        if p.exists():                # from before the key store was there: move it in
            values = _load_file(p)
            try:
                save(values, db_path)
                return values
            except Exception:
                return values
        return {}
    return _load_file(p)


def save(values, db_path=None):
    p = path(db_path)
    store = _store(db_path)
    if store is not None:
        try:
            store.set_password(KEYRING_SERVICE, _account(db_path), json.dumps(values))
            p.unlink(missing_ok=True)          # the plain file is not needed any more
            return
        except Exception:
            pass                               # key store locked or gone: fall back to the file
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_bytes(protect(json.dumps(values).encode("utf-8")))
    if not ENCRYPTED:
        os.chmod(tmp, 0o600)                   # readable by this user alone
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
