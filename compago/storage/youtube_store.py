"""YouTube numbers as last fetched (tables yt_*, migration 17). Read by the pages offline.

Nothing here is invented: every number comes from Google's answer, with the time of the sync.
A missing value stays None and is shown as "–".
"""

from contextlib import closing
from datetime import date, timedelta

from .database import connect, now

CHANNEL_FIELDS = ("title", "description", "custom_url", "country", "avatar_url", "avatar_path", "subscribers",
                  "views", "videos", "hidden_subscribers", "uploads_playlist", "published_at")
VIDEO_FIELDS = ("title", "description", "published_at", "duration_s", "privacy", "upload_status", "publish_at",
                "views", "likes", "comments", "thumb_url", "thumb_path")
DAY_FIELDS = ("views", "minutes", "avg_duration_s", "subs_gained", "subs_lost", "likes", "comments", "shares")


def save_channel(channel_id, data, db_path=None):
    values = {k: data.get(k) for k in CHANNEL_FIELDS}
    with closing(connect(db_path)) as conn, conn:
        conn.execute(f"INSERT INTO yt_channels (id, {', '.join(CHANNEL_FIELDS)}, synced_at) "
                     f"VALUES (?, {', '.join('?' * len(CHANNEL_FIELDS))}, ?) "
                     f"ON CONFLICT(id) DO UPDATE SET {', '.join(f'{k} = excluded.{k}' for k in CHANNEL_FIELDS)}, "
                     "synced_at = excluded.synced_at", [channel_id, *values.values(), now()])


def channels(db_path=None):
    with closing(connect(db_path)) as conn:
        return [dict(r, hidden_subscribers=bool(r["hidden_subscribers"]))
                for r in conn.execute("SELECT * FROM yt_channels ORDER BY title COLLATE NOCASE")]


def channel(channel_id, db_path=None):
    return next((c for c in channels(db_path) if c["id"] == channel_id), None)


def save_videos(channel_id, videos, db_path=None):
    """Store the channel's videos; ones no longer on the channel are removed (keeping nothing stale)."""
    with closing(connect(db_path)) as conn, conn:
        keep = []
        for v in videos:
            keep.append(v["id"])
            values = [v.get(k) for k in VIDEO_FIELDS]
            conn.execute(f"INSERT INTO yt_videos (id, channel_id, {', '.join(VIDEO_FIELDS)}) "
                         f"VALUES (?, ?, {', '.join('?' * len(VIDEO_FIELDS))}) ON CONFLICT(id) DO UPDATE SET "
                         + ", ".join(f"{k} = excluded.{k}" for k in VIDEO_FIELDS if k != "thumb_path")
                         + ", thumb_path = COALESCE(excluded.thumb_path, yt_videos.thumb_path)",
                         [v["id"], channel_id, *values])
        conn.execute(f"DELETE FROM yt_videos WHERE channel_id = ? AND id NOT IN ({', '.join('?' * len(keep)) or 'NULL'})",
                     [channel_id, *keep])


def videos(channel_id, db_path=None, query=None, category=None):
    sql, args = "SELECT * FROM yt_videos WHERE channel_id = ?", [channel_id]
    if query:
        sql += " AND (title LIKE ? OR description LIKE ?)"
        args += [f"%{query}%"] * 2
    if category:
        sql += " AND category = ?"
        args.append(category)
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY published_at DESC", args)]


def video(video_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM yt_videos WHERE id = ?", (video_id,)).fetchone()
    return dict(row) if row else None


def set_video(video_id, db_path=None, category=None, project_id=-1):
    """The user's own fields: a category and a project (-1 = leave unchanged)."""
    with closing(connect(db_path)) as conn, conn:
        if category is not None:
            conn.execute("UPDATE yt_videos SET category = ? WHERE id = ?", (category.strip(), video_id))
        if project_id != -1:
            conn.execute("UPDATE yt_videos SET project_id = ? WHERE id = ?", (project_id, video_id))


def categories(channel_id, db_path=None):
    with closing(connect(db_path)) as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT category FROM yt_videos WHERE channel_id = ? "
                                           "AND category != '' ORDER BY category", (channel_id,))]


def save_days(channel_id, rows, db_path=None, video_id=""):
    """rows: [{'day': 'YYYY-MM-DD', views, minutes, …}] (video_id '' = the whole channel)."""
    with closing(connect(db_path)) as conn, conn:
        for r in rows:
            conn.execute(f"INSERT INTO yt_days (channel_id, video_id, day, {', '.join(DAY_FIELDS)}) "
                         f"VALUES (?, ?, ?, {', '.join('?' * len(DAY_FIELDS))}) "
                         f"ON CONFLICT(channel_id, video_id, day) DO UPDATE SET "
                         + ", ".join(f"{k} = excluded.{k}" for k in DAY_FIELDS),
                         [channel_id, video_id, r["day"], *(r.get(k) for k in DAY_FIELDS)])


def days(channel_id, start, end, db_path=None, video_id=""):
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM yt_days WHERE channel_id = ? AND video_id = ? AND day BETWEEN ? AND ? ORDER BY day",
            (channel_id, video_id, str(start), str(end)))]


def save_ranking(channel_id, start, end, rows, db_path=None):
    """Per-video analytics for a period (top and lowest videos, comparisons)."""
    with closing(connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM yt_ranking WHERE channel_id = ? AND start = ? AND end = ?", (channel_id, start, end))
        conn.executemany("INSERT INTO yt_ranking (channel_id, start, end, video_id, views, minutes, avg_duration_s, "
                         "likes, comments, shares) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         [(channel_id, start, end, r["video_id"], r.get("views"), r.get("minutes"),
                           r.get("avg_duration_s"), r.get("likes"), r.get("comments"), r.get("shares")) for r in rows])


def ranking(channel_id, start, end, db_path=None):
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT r.*, v.title, v.published_at FROM yt_ranking r LEFT JOIN yt_videos v ON v.id = r.video_id "
            "WHERE r.channel_id = ? AND r.start = ? AND r.end = ? ORDER BY r.views DESC", (channel_id, start, end))]


def save_retention(video_id, points, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM yt_retention WHERE video_id = ?", (video_id,))
        conn.executemany("INSERT INTO yt_retention (video_id, position, ratio) VALUES (?, ?, ?)",
                         [(video_id, p, r) for p, r in points])


def retention(video_id, db_path=None):
    with closing(connect(db_path)) as conn:
        return [(r[0], r[1]) for r in conn.execute(
            "SELECT position, ratio FROM yt_retention WHERE video_id = ? ORDER BY position", (video_id,))]


def forget_channel(channel_id, db_path=None):
    """Everything about this channel goes (when it is disconnected)."""
    with closing(connect(db_path)) as conn, conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM yt_videos WHERE channel_id = ?", (channel_id,))]
        conn.executemany("DELETE FROM yt_retention WHERE video_id = ?", [(i,) for i in ids])
        for table in ("yt_videos", "yt_days", "yt_ranking"):
            conn.execute(f"DELETE FROM {table} WHERE channel_id = ?", (channel_id,))
        conn.execute("DELETE FROM yt_channels WHERE id = ?", (channel_id,))


# --- figures for the pages ---------------------------------------------------------------
def totals(rows):
    """Sums over day rows; averages weighted by views. None where no day had a value."""
    def total(key):
        values = [r[key] for r in rows if r[key] is not None]
        return sum(values) if values else None
    out = {k: total(k) for k in DAY_FIELDS if k != "avg_duration_s"}
    weighted = [(r["avg_duration_s"], r["views"] or 0) for r in rows if r["avg_duration_s"] is not None]
    views = sum(w for _, w in weighted)
    out["avg_duration_s"] = sum(a * w for a, w in weighted) / views if views else None
    out["net_subs"] = None if out["subs_gained"] is None else out["subs_gained"] - (out["subs_lost"] or 0)
    interactions = [out[k] for k in ("likes", "comments", "shares") if out[k] is not None]
    out["engagement"] = (sum(interactions) / out["views"] * 100) if interactions and out["views"] else None
    return out


def period(days_back, today=None):
    end = today or date.today() - timedelta(days=1)          # Google reports up to yesterday
    return end - timedelta(days=days_back - 1), end


def previous(start, end):
    length = (end - start).days + 1
    return start - timedelta(days=length), start - timedelta(days=1)


def uploads_per_week(video_rows, weeks=26, today=None):
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    out = {(monday - timedelta(weeks=w)).isoformat(): 0 for w in range(weeks - 1, -1, -1)}
    for v in video_rows:
        if v["published_at"]:
            day = date.fromisoformat(v["published_at"][:10])
            key = (day - timedelta(days=day.weekday())).isoformat()
            if key in out:
                out[key] += 1
    return list(out.items())


# --- public uploads (v0.60, best time to post) --------------------------------------------
PUBLIC_FIELDS = ("title", "published_at", "views", "likes", "comments")


def save_public_videos(channel_id, videos, db_path=None):
    """The channel's latest uploads as read with the public API key. Older rows of the channel stay
    (only the latest 50 come back each time, and older videos still teach the best time)."""
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        for v in videos:
            conn.execute(f"INSERT INTO public_videos (id, channel_id, {', '.join(PUBLIC_FIELDS)}, synced_at) "
                         f"VALUES (?, ?, {', '.join('?' * len(PUBLIC_FIELDS))}, ?) ON CONFLICT(id) DO UPDATE SET "
                         + ", ".join(f"{k} = excluded.{k}" for k in PUBLIC_FIELDS) + ", synced_at = excluded.synced_at",
                         [v["id"], channel_id, *(v.get(k) for k in PUBLIC_FIELDS), stamp])


def public_videos(db_path=None, channel_id=None):
    sql, args = "SELECT * FROM public_videos", []
    if channel_id:
        sql, args = sql + " WHERE channel_id = ?", [channel_id]
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY published_at", args)]
