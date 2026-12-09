"""Numbers per platform and day for Analytics (Phase 55) and the creator's profiles.

The creator writes the numbers in (followers, views, likes, comments) whenever they look them up,
or a connected integration fills them in. One row per platform and day: entering the same day
again replaces it. Nothing is guessed: a missing number stays None.
"""

from contextlib import closing
from datetime import date, timedelta

from .database import connect, now

VALUES = ("followers", "views", "likes", "comments")


def record(platform, day=None, note="", db_path=None, **values):
    day = (day or date.today()).isoformat() if not isinstance(day, str) else day
    date.fromisoformat(day)
    unknown = set(values) - set(VALUES)
    if unknown:
        raise ValueError(f"Unknown value(s): {', '.join(sorted(unknown))}")
    clean = {k: (None if values.get(k) in (None, "") else int(values[k])) for k in VALUES}
    if any(v is not None and v < 0 for v in clean.values()):
        raise ValueError("Numbers cannot be negative")
    with closing(connect(db_path)) as conn, conn:
        conn.execute("INSERT INTO platform_stats (platform, day, followers, views, likes, comments, note) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(platform, day) DO UPDATE SET "
                     "followers = excluded.followers, views = excluded.views, likes = excluded.likes, "
                     "comments = excluded.comments, note = excluded.note",
                     (platform, day, *clean.values(), note))


def history(platform, db_path=None, days=None, today=None):
    """Rows of one platform, oldest first (optionally only the last `days` days)."""
    sql, args = "SELECT * FROM platform_stats WHERE platform = ?", [platform]
    if days:
        start = ((today or date.today()) - timedelta(days=days)).isoformat()
        sql += " AND day >= ?"
        args.append(start)
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY day", args)]


def delete(platform, day, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM platform_stats WHERE platform = ? AND day = ?", (platform, day))


def platforms_with_numbers(db_path=None):
    with closing(connect(db_path)) as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT platform FROM platform_stats ORDER BY platform")]


def summary(platform, db_path=None, days=30, today=None):
    """Latest value and the change over `days` for each number: {name: (latest, change or None)}."""
    rows = history(platform, db_path)
    out = {}
    start = ((today or date.today()) - timedelta(days=days)).isoformat()
    for name in VALUES:
        known = [(r["day"], r[name]) for r in rows if r[name] is not None]
        if not known:
            out[name] = (None, None)
            continue
        latest = known[-1][1]
        before = [v for d, v in known if d <= start]
        if len(known) < 2:                        # one measurement: nothing to compare
            out[name] = (latest, None)
            continue
        base = before[-1] if before else known[0][1]
        out[name] = (latest, None if base is None else latest - base)
    return out


# --- profiles (Integrationen) ---------------------------------------------------------
def save_profile(platform, handle="", goal=None, db_path=None):
    handle = (handle or "").strip()
    goal = int(goal) if goal not in (None, "", 0) else None
    with closing(connect(db_path)) as conn, conn:
        if not handle and goal is None:
            conn.execute("DELETE FROM social_profiles WHERE platform = ?", (platform,))
            return
        conn.execute("INSERT INTO social_profiles (platform, handle, goal, updated_at) VALUES (?, ?, ?, ?) "
                     "ON CONFLICT(platform) DO UPDATE SET handle = excluded.handle, goal = excluded.goal, "
                     "updated_at = excluded.updated_at", (platform, handle, goal, now()))


def profiles(db_path=None):
    """{platform: {"handle", "goal", "updated_at"}}"""
    with closing(connect(db_path)) as conn:
        return {r["platform"]: dict(r) for r in conn.execute("SELECT * FROM social_profiles")}
