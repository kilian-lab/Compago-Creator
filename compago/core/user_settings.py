"""The general settings of the Einstellungen page (Phase 38), stored as one settings entry.

    start_page        the page shown after start ("home" or a feature id)
    greeting          greeting + quote on the lock screen (Phase 44; before: a card on Home)
    close_to_tray     closing the window keeps Compago running in the notification area
    auto_lock_min     lock after this many minutes without input (0 = never; needs a password)
    quiet_on, quiet_from, quiet_to   no pop-ups in this time (the notifications are still kept)
    avatar_color      colour of the name icon in the rail ("" = theme accent)
    overlay           Desktop-Overlay: to-do list + PC values on top of other apps (Phase 48)
    guard, guard_free_gb, guard_gpu_c   Aufnahme-Wächter and its limits (Phase 49)

Unknown or broken values fall back to the defaults, so an old or hand-edited database never
breaks the app.
"""

from datetime import time as dtime

from ..storage import settings_store

KEY = "user_settings"
DEFAULTS = {"start_page": "home", "greeting": True, "close_to_tray": False, "auto_lock_min": 0,
            "quiet_on": False, "quiet_from": "22:00", "quiet_to": "07:00", "avatar_color": "",
            "overlay": False, "guard": True, "guard_free_gb": 20, "guard_gpu_c": 85}
GUARD_FREE_CHOICES = (10, 20, 50, 100)      # GB (same as system/recording_guard.py)
GUARD_HEAT_CHOICES = (75, 80, 85, 90)       # °C
AUTO_LOCK_CHOICES = (0, 5, 10, 15, 30, 60)
AVATAR_COLORS = ("", "#D5E3BE", "#8FD3F0", "#A8E6C1", "#F2C48D", "#F0A8C0", "#B8C4FF", "#FFD36E")


def _clock(text, fallback):
    try:
        h, m = (int(x) for x in str(text).split(":"))
        return f"{dtime(h, m):%H:%M}"
    except (ValueError, TypeError):
        return fallback


def clean(raw):
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULTS)
    if isinstance(raw.get("start_page"), str) and raw["start_page"]:
        out["start_page"] = raw["start_page"]
    for key in ("greeting", "close_to_tray", "quiet_on", "overlay", "guard"):
        if isinstance(raw.get(key), bool):
            out[key] = raw[key]
    if raw.get("auto_lock_min") in AUTO_LOCK_CHOICES:
        out["auto_lock_min"] = raw["auto_lock_min"]
    for key in ("quiet_from", "quiet_to"):
        out[key] = _clock(raw.get(key), DEFAULTS[key])
    if raw.get("guard_free_gb") in GUARD_FREE_CHOICES:
        out["guard_free_gb"] = raw["guard_free_gb"]
    if raw.get("guard_gpu_c") in GUARD_HEAT_CHOICES:
        out["guard_gpu_c"] = raw["guard_gpu_c"]
    if raw.get("avatar_color") in AVATAR_COLORS:
        out["avatar_color"] = raw["avatar_color"]
    return out


def load(db_path=None):
    return clean(settings_store.get(KEY, {}, db_path))


def save(key, value, db_path=None):
    if key not in DEFAULTS:
        raise ValueError(f"Unknown setting: {key}")
    current = load(db_path)
    current[key] = value
    current = clean(current)
    settings_store.set(KEY, current, db_path)
    return current


def is_quiet(settings, now):
    """True inside the quiet hours (they may run over midnight, e.g. 22:00–07:00)."""
    if not settings["quiet_on"]:
        return False
    start, end = settings["quiet_from"], settings["quiet_to"]
    t = f"{now:%H:%M}"
    if start == end:
        return False
    return start <= t < end if start < end else (t >= start or t < end)
