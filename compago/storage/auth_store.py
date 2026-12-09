"""App password (lock screen).

Only a salted hash is stored (settings key "app_password"), never the password
itself. scrypt is used when the Python build has it, PBKDF2-SHA256 otherwise.
Stdlib only – no new dependency.
"""

import hashlib
import hmac
import math
import os
import secrets
import time

from . import settings_store
from compago.i18n import tr

KEY = "app_password"
MIN_LENGTH = 4
_SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1}
_PBKDF2_ROUNDS = 200_000


def _derive(password, salt, algo):
    data = password.encode("utf-8")
    if algo == "scrypt":
        return hashlib.scrypt(data, salt=salt, dklen=32, maxmem=64 * 1024 * 1024, **_SCRYPT)
    return hashlib.pbkdf2_hmac("sha256", data, salt, _PBKDF2_ROUNDS, dklen=32)


def _default_algo():
    return "scrypt" if hasattr(hashlib, "scrypt") else "pbkdf2"


def set_password(password, db_path=None):
    if not isinstance(password, str) or len(password) < MIN_LENGTH:
        raise ValueError(tr("Das Passwort braucht mindestens {n} Zeichen.", n=MIN_LENGTH))
    algo = _default_algo()
    salt = os.urandom(16)
    digest = _derive(password, salt, algo)
    settings_store.set(KEY, {"algo": algo, "salt": salt.hex(), "hash": digest.hex()}, db_path)


def _record(db_path=None):
    value = settings_store.get(KEY, None, db_path)
    if isinstance(value, dict) and value.get("hash") and value.get("salt"):
        return value
    return None


def has_password(db_path=None):
    return _record(db_path) is not None


def check_password(password, db_path=None):
    """True when `password` matches; also True when no password is set."""
    record = _record(db_path)
    if record is None:
        return True
    if not isinstance(password, str):
        return False
    try:
        salt = bytes.fromhex(record["salt"])
        expected = bytes.fromhex(record["hash"])
        digest = _derive(password, salt, record.get("algo", "scrypt"))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest, expected)


def clear_password(db_path=None):
    """Remove the password, its recovery key and the failed-attempt counter."""
    settings_store.set(KEY, None, db_path)
    clear_recovery_key(db_path)
    reset_failures(db_path)


# ---------------------------------------------------------------- recovery key
RECOVERY_KEY = "app_password_recovery"
_RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I – easy to copy by hand


def _normalise_key(key):
    return "".join(ch for ch in str(key or "").upper() if ch.isalnum())


def create_recovery_key(db_path=None):
    """A new one-time key (shown to the user once); only its hash is stored."""
    raw = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(20))
    algo = _default_algo()
    salt = os.urandom(16)
    settings_store.set(RECOVERY_KEY, {"algo": algo, "salt": salt.hex(),
                                      "hash": _derive(raw, salt, algo).hex()}, db_path)
    return "-".join(raw[i:i + 5] for i in range(0, 20, 5))


def has_recovery_key(db_path=None):
    value = settings_store.get(RECOVERY_KEY, None, db_path)
    return isinstance(value, dict) and bool(value.get("hash"))


def clear_recovery_key(db_path=None):
    settings_store.set(RECOVERY_KEY, None, db_path)


def use_recovery_key(key, db_path=None):
    """Correct key: the password and the key are removed (one-time) -> True."""
    value = settings_store.get(RECOVERY_KEY, None, db_path)
    if not (isinstance(value, dict) and value.get("hash")):
        return False
    try:
        digest = _derive(_normalise_key(key), bytes.fromhex(value["salt"]), value.get("algo", "scrypt"))
    except (ValueError, TypeError):
        return False
    if not hmac.compare_digest(digest, bytes.fromhex(value["hash"])):
        return False
    clear_password(db_path)
    return True


# ------------------------------------------------------------- failed attempts
FAILS_KEY = "app_password_fails"
FREE_ATTEMPTS = 3
BASE_WAIT_S = 30
MAX_WAIT_S = 15 * 60


def _fails(db_path=None):
    value = settings_store.get(FAILS_KEY, None, db_path)
    if isinstance(value, dict):
        return int(value.get("count", 0)), float(value.get("until", 0))
    return 0, 0.0


def wait_seconds(now=None, db_path=None):
    """Seconds until the next attempt is allowed (0 = now)."""
    now = time.time() if now is None else now
    return max(0, math.ceil(_fails(db_path)[1] - now))


def register_failure(now=None, db_path=None):
    """Count a wrong password. From the 3rd one on, the wait doubles: 30 s, 60 s, … 15 min.
    Stored in the database, so restarting the app does not reset it. Returns the wait."""
    now = time.time() if now is None else now
    count = _fails(db_path)[0] + 1
    wait = 0
    if count >= FREE_ATTEMPTS:
        wait = min(MAX_WAIT_S, BASE_WAIT_S * 2 ** (count - FREE_ATTEMPTS))
    settings_store.set(FAILS_KEY, {"count": count, "until": now + wait}, db_path)
    return wait


def reset_failures(db_path=None):
    settings_store.set(FAILS_KEY, None, db_path)


def failure_count(db_path=None):
    return _fails(db_path)[0]
