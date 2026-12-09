"""Project timeline and statistics without Qt."""

from datetime import date, datetime, timedelta

from .dates import today as _today
from .task_views import is_overdue


def _day(value):
    """Local date of an ISO date or (UTC) timestamp."""
    if not value:
        return None
    if len(value) == 10:
        return date.fromisoformat(value)
    stamp = datetime.fromisoformat(value)
    return (stamp.astimezone() if stamp.tzinfo else stamp).date()


def timeline(tasks, milestones=(), deadline=None, today=None):
    """Rows for the plan, plus first/last day.

    A task with a due date becomes a bar: from its start date to its due date. Without a start
    date it is a one-day bar – nothing is guessed. Tasks without any date are only counted.
    Returns {"rows": [{kind, id, title, start, end, done, late}], "first", "last", "undated"}.
    """
    now = date.fromisoformat(today) if today else date.fromisoformat(_today())
    rows, undated = [], 0
    for t in tasks:
        start, end = _day(t.get("start_date")), _day(t.get("due_date"))
        if not start and not end:
            undated += 1
            continue
        start, end = start or end, end or start
        if start > end:
            start = end
        rows.append({"kind": "task", "id": t["id"], "title": t["text"], "start": start, "end": end,
                     "done": t["done"], "late": is_overdue(t, now.isoformat())})
    for m in milestones:
        day = _day(m.get("due_date"))
        if day:
            rows.append({"kind": "milestone", "id": m["id"], "title": m["title"], "start": day, "end": day,
                         "done": m["done"], "late": not m["done"] and day < now})
        else:
            undated += 1
    if deadline:
        day = _day(deadline)
        rows.append({"kind": "deadline", "id": 0, "title": "Deadline", "start": day, "end": day,
                     "done": False, "late": day < now})
    rows.sort(key=lambda r: (r["start"], r["end"], r["title"].lower()))
    days = [r["start"] for r in rows] + [r["end"] for r in rows] + [now]
    return {"rows": rows, "first": min(days) - timedelta(days=2), "last": max(days) + timedelta(days=3),
            "today": now, "undated": undated}


def stats(tasks, milestones=(), today=None, weeks=8):
    """Counts and finished tasks per week (Monday dates, oldest first)."""
    now = date.fromisoformat(today) if today else date.fromisoformat(_today())
    monday = now - timedelta(days=now.weekday())
    per_week = {monday - timedelta(weeks=w): 0 for w in range(weeks - 1, -1, -1)}
    for t in tasks:
        day = _day(t.get("completed_at")) if t["done"] else None
        if day:
            week = day - timedelta(days=day.weekday())
            if week in per_week:
                per_week[week] += 1
    done = sum(t["done"] for t in tasks)
    return {"total": len(tasks), "done": done, "open": len(tasks) - done,
            "overdue": sum(is_overdue(t, now.isoformat()) for t in tasks),
            "percent": round(100 * done / len(tasks)) if tasks else None,
            "milestones": len(milestones), "milestones_done": sum(m["done"] for m in milestones),
            "per_week": [(k.isoformat(), v) for k, v in per_week.items()]}
