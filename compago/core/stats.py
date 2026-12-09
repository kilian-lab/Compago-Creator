"""Your balance ("Deine Bilanz", Einstellungen): how much you have done, from the database.

Pure counting, no UI. Time is the UNION of time entries and focus sessions per day: a
workspace that tracks time and runs a focus session at the same time (Phase 34) must not
count twice. Days and weeks are local (Monday first).
"""

from contextlib import closing
from datetime import datetime, time as dtime, timedelta

from ..storage.database import connect

DAYS = 30                                   # the chart: the last 30 days


def _local(stamp):
    """Stored UTC ISO text → local naive datetime."""
    return datetime.fromisoformat(stamp).astimezone().replace(tzinfo=None)


def _intervals(conn, now):
    rows = conn.execute("SELECT started_at, ended_at, project_id FROM time_entries "
                        "UNION ALL SELECT started_at, ended_at, project_id FROM focus_sessions").fetchall()
    out = []
    for start, end, project in rows:
        a = _local(start)
        b = _local(end) if end else now
        if b > a:
            out.append((a, b, project))
    return out


def _split_by_day(a, b):
    """(day, seconds) pieces of the interval a..b."""
    while a < b:
        midnight = datetime.combine(a.date() + timedelta(days=1), dtime())
        end = min(b, midnight)
        yield a.date(), (end - a).total_seconds()
        a = end


def seconds_per_day(intervals):
    """{day: seconds} with overlapping intervals counted once."""
    merged = []
    for a, b, _ in sorted(intervals, key=lambda i: i[0]):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    days = {}
    for a, b in merged:
        for day, sec in _split_by_day(a, b):
            days[day] = days.get(day, 0) + sec
    return days


def streak(active_days, today):
    """Days in a row with something done, ending today – or yesterday (today may still come)."""
    day = today if today in active_days else today - timedelta(days=1)
    count = 0
    while day in active_days:
        count += 1
        day -= timedelta(days=1)
    return count


def longest_streak(active_days):
    best = run = 0
    previous = None
    for day in sorted(active_days):
        run = run + 1 if previous is not None and day - previous == timedelta(days=1) else 1
        best = max(best, run)
        previous = day
    return best


def summary(db_path=None, now=None):
    now = now or datetime.now()
    today = now.date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    with closing(connect(db_path)) as conn:
        intervals = _intervals(conn, now)
        done = [_local(r[0]).date() for r in conn.execute(
            "SELECT completed_at FROM tasks WHERE completed_at IS NOT NULL")]
        activity = {_local(r[0]).date() for r in conn.execute("SELECT at FROM activity")}
        count = lambda sql: conn.execute(sql).fetchone()[0]          # noqa: E731
        counts = {
            "notes": count("SELECT COUNT(*) FROM notes"),
            "projects": count("SELECT COUNT(*) FROM projects"),
            "projects_done": count("SELECT COUNT(*) FROM projects WHERE status = 'fertig'"),
            "tasks_open": count("SELECT COUNT(*) FROM tasks WHERE done = 0"),
            "focus_sessions": count("SELECT COUNT(*) FROM focus_sessions WHERE ended_at IS NOT NULL"),
        }
        names = {r[0]: r[1] for r in conn.execute("SELECT id, name FROM projects")}
        since = conn.execute("SELECT created_at FROM profile WHERE id = 1").fetchone()
    from ..storage import content_store
    counts["ideas"] = len(content_store.list_ideas(db_path))
    per_day = seconds_per_day(intervals)

    def total(start=None):
        return sum(s for d, s in per_day.items() if start is None or d >= start)

    # time per project (overlaps inside one project counted once, the 30 days of the chart)
    by_project = {}
    for project in {p for _, _, p in intervals if p is not None}:
        days = seconds_per_day([i for i in intervals if i[2] == project and i[1].date() >= today - timedelta(days=DAYS - 1)])
        by_project[names.get(project, "–")] = sum(days.values())
    top = sorted(((n, s) for n, s in by_project.items() if s >= 60), key=lambda x: -x[1])[:5]

    active = {d for d, s in per_day.items() if s >= 60} | set(done) | activity
    chart = [(today - timedelta(days=DAYS - 1 - i), per_day.get(today - timedelta(days=DAYS - 1 - i), 0))
             for i in range(DAYS)]
    return {
        "today": total(today), "week": total(week_start), "month": total(month_start), "all": total(),
        "chart": chart,
        "tasks_done": len(done), "tasks_done_week": sum(1 for d in done if d >= week_start),
        **counts,
        "streak": streak(active, today), "longest_streak": longest_streak(active),
        "active_days": len(active),
        "top_projects": top,
        "since": _local(since[0]).date() if since and since[0] else None,
    }


def hours_text(seconds):
    """'3 h 20 min', '45 min', '0 min'."""
    minutes = int(seconds // 60)
    h, m = divmod(minutes, 60)
    return f"{h} h {m} min" if h else f"{m} min"


