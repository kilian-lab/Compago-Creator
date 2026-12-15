"""Posts of the Content-Planer (Phase 55): one piece of content for one platform.

A post moves idea → script → production → editing → scheduled → published and can carry a date,
a time, the caption, hashtags, the link once it is online and a project. Nothing is sent to any
platform from here; Compago plans, the creator publishes.
"""

from contextlib import closing
from datetime import date, timedelta

from .database import connect, now
from .entities import update_row

STATUSES = ("idea", "script", "production", "editing", "scheduled", "published")
FORMATS = ("video", "short", "story", "post", "carousel", "live", "thread")
FIELDS = ("title", "platform", "format", "status", "publish_date", "publish_time", "caption", "hashtags",
          "link", "project_id", "archived", "views")      # views: v0.60, entered once the post is online


def _clean(fields):
    out = dict(fields)
    if "title" in out:
        out["title"] = " ".join(str(out["title"]).split())
        if not out["title"]:
            raise ValueError("A post needs a title")
    if "status" in out and out["status"] not in STATUSES:
        raise ValueError(f"Unknown status: {out['status']}")
    if "format" in out and out["format"] not in FORMATS:
        raise ValueError(f"Unknown format: {out['format']}")
    if out.get("publish_date"):
        date.fromisoformat(out["publish_date"])          # raises on a broken date
    if "hashtags" in out:
        out["hashtags"] = " ".join(clean_hashtags(out["hashtags"]))
    if "views" in out:
        out["views"] = None if out["views"] in (None, "") else int(out["views"])
        if out["views"] is not None and out["views"] < 0:
            raise ValueError("views must not be negative")
    return out


def clean_hashtags(text):
    """'#a, b  #c #a' -> ['#a', '#b', '#c'] (each once, in order)."""
    if isinstance(text, (list, tuple)):
        text = " ".join(text)
    seen, out = set(), []
    for word in str(text or "").replace(",", " ").split():
        tag = "#" + word.lstrip("#")
        if len(tag) > 1 and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out


def add_post(title, platform="youtube", format="video", status="idea", db_path=None, **fields):  # noqa: A002
    values = _clean({"title": title, "platform": platform, "format": format, "status": status, **fields})
    unknown = set(values) - set(FIELDS)
    if unknown:
        raise ValueError(f"Unknown field(s): {', '.join(sorted(unknown))}")
    stamp = now()
    names = list(values)
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(f"INSERT INTO posts ({', '.join(names)}, created_at, updated_at) "
                           f"VALUES ({', '.join('?' * len(names))}, ?, ?)", [values[n] for n in names] + [stamp, stamp])
        return cur.lastrowid


def get_post(post_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
    return dict(row) if row else None


def update_post(post_id, db_path=None, **fields):
    values = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        return update_row(conn, "posts", post_id, values, FIELDS, now())


def delete_post(post_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))


def list_posts(db_path=None, platform=None, archived=False):
    """Posts sorted by date (undated last), then by creation."""
    sql = "SELECT * FROM posts WHERE archived = ?"
    args = [1 if archived else 0]
    if platform:
        sql += " AND platform = ?"
        args.append(platform)
    sql += " ORDER BY publish_date IS NULL, publish_date, publish_time IS NULL, publish_time, id"
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(sql, args)]


def move(post_id, step, db_path=None):
    """One status forward (+1) or back (-1), stopping at both ends. Returns the new status."""
    post = get_post(post_id, db_path)
    if post is None:
        return None
    index = min(max(STATUSES.index(post["status"]) + step, 0), len(STATUSES) - 1)
    update_post(post_id, db_path, status=STATUSES[index])
    return STATUSES[index]


def by_status(posts):
    """{status: [posts]} for every status (empty lists included)."""
    out = {s: [] for s in STATUSES}
    for post in posts:
        out.get(post["status"], out["idea"]).append(post)
    return out


def upcoming(db_path=None, days=7, today=None):
    """Planned, not yet published posts from today on (and overdue ones), by date."""
    today = today or date.today()
    end = (today + timedelta(days=days)).isoformat()
    return [p for p in list_posts(db_path) if p["publish_date"] and p["status"] != "published"
            and p["publish_date"] <= end]


def week_stats(db_path=None, today=None):
    """Numbers for the dashboard: this week's published and planned posts, ideas waiting."""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    sunday = monday + timedelta(days=6)
    posts = list_posts(db_path)
    in_week = [p for p in posts if p["publish_date"] and monday.isoformat() <= p["publish_date"] <= sunday.isoformat()]
    return {"published": sum(p["status"] == "published" for p in in_week),
            "planned": sum(p["status"] != "published" for p in in_week),
            "ideas": sum(p["status"] == "idea" for p in posts),
            "overdue": sum(1 for p in posts if p["publish_date"] and p["publish_date"] < today.isoformat()
                           and p["status"] != "published")}


def week_track(db_path=None, today=None, platform=None):
    """v0.68 "Takt": this week's posts per day, Monday first – 7 lists of (status, title, time).
    status is "published" or "planned" (everything not yet out counts as planned)."""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    days = [[] for _ in range(7)]
    for post in list_posts(db_path, platform=platform):
        if not post["publish_date"]:
            continue
        index = (date.fromisoformat(post["publish_date"]) - monday).days
        if 0 <= index < 7:
            days[index].append(("published" if post["status"] == "published" else "planned",
                                post["title"], post["publish_time"]))
    for day in days:
        day.sort(key=lambda item: (item[2] or "99:99"))
    return days
