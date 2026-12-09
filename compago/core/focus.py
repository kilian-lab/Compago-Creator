"""Focus Mode rules without Qt: timer text, statistics, the "what belongs to this project" view."""

from datetime import date, datetime, timedelta, timezone
from compago.i18n import tr

PRESETS = [(25, tr("25 Min.")), (50, tr("50 Min.")), (90, tr("90 Min.")), (None, tr("Ohne Timer"))]


def clock(seconds):
    """3725 -> '1:02:05', 754 -> '12:34'."""
    seconds = max(int(seconds), 0)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def duration(seconds):
    """Human total: '0 Min.', '45 Min.', '2 Std. 5 Min.'."""
    minutes = int(seconds) // 60
    h, m = divmod(minutes, 60)
    return tr("{h} Std. {m} Min.", h=h, m=m) if h else tr("{m} Min.", m=m)


def timer_state(session, now=None):
    """(text, finished) for a running session: countdown if planned, else elapsed time."""
    now = now or datetime.now(timezone.utc)
    elapsed = (now - datetime.fromisoformat(session["started_at"])).total_seconds()
    planned = session.get("planned_minutes")
    if planned:
        left = planned * 60 - elapsed
        return clock(left), left <= 0
    return clock(elapsed), False


def local_day(iso_text):
    return datetime.fromisoformat(iso_text).astimezone().date()


def stats(sessions, today=None):
    """Totals in seconds: today, this week (Mon–Sun), per project this week, per day (7 days)."""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    out = {"today": 0, "week": 0, "projects": {}, "days": {today - timedelta(days=i): 0 for i in range(7)}}
    for s in sessions:
        day = local_day(s["started_at"])
        if day == today:
            out["today"] += s["seconds"]
        if monday <= day <= today:
            out["week"] += s["seconds"]
            name = s.get("project_name") or tr("Ohne Projekt")
            out["projects"][name] = out["projects"].get(name, 0) + s["seconds"]
        if day in out["days"]:
            out["days"][day] += s["seconds"]
    return out
