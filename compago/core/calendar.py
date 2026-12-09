"""Calendar rules without Qt: repeating events, month grids, the entries of a day.

A day's entries come from three places, so deadlines appear without being copied:
- events (with optional repetition)
- tasks with a due date (open ones; done ones only if asked for)
- projects with a deadline
"""

import calendar as _cal
from datetime import date, timedelta
from compago.i18n import tr

REPEATS = [("none", tr("Nie")), ("daily", tr("Täglich")), ("weekly", tr("Wöchentlich")),
           ("monthly", tr("Monatlich")), ("yearly", tr("Jährlich"))]
MONTHS = [tr("Januar"), tr("Februar"), tr("März"), tr("April"), tr("Mai"), tr("Juni"), tr("Juli"), tr("August"),
          tr("September"), tr("Oktober"), tr("November"), tr("Dezember")]
WEEKDAYS = [tr("Montag"), tr("Dienstag"), tr("Mittwoch"), tr("Donnerstag"), tr("Freitag"), tr("Samstag"), tr("Sonntag")]


def d(value):
    return value if isinstance(value, date) else date.fromisoformat(value)


def add_months(day, months):
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return date(year, month, min(day.day, _cal.monthrange(year, month)[1]))


def occurrences(event, start, end):
    """Dates (in [start, end]) on which the event happens."""
    start, end = d(start), d(end)
    first = d(event["start_date"])
    repeat = event.get("recurrence") or "none"
    until = d(event["recur_until"]) if event.get("recur_until") else end
    last = min(end, until)
    if repeat == "none":
        return [first] if start <= first <= end else []
    out = []
    if repeat == "daily":
        current = max(first, start)
        while current <= last:
            out.append(current)
            current += timedelta(days=1)
        return out
    if repeat == "weekly":
        current = first
        if first < start:
            current = first + timedelta(days=-(-(start - first).days // 7) * 7)
        while current <= last:
            out.append(current)
            current += timedelta(days=7)
        return out
    step = 12 if repeat == "yearly" else 1      # monthly/yearly; 31st -> last day of month
    n = 0
    current = first
    while current <= last:
        if current >= start:
            out.append(current)
        n += step
        current = add_months(first, n)
    return out


def entries(start, end, events=(), tasks=(), projects=(), include_done=False):
    """{date: [entry, …]} for every day in [start, end] that has something.

    entry = {"kind": "event"/"task"/"project", "id", "title", "time", "end_time", "done"}
    Sorted: all-day/deadlines first, then by time.
    """
    start, end = d(start), d(end)
    out = {}

    def put(day, entry):
        out.setdefault(day, []).append(entry)

    for e in events:
        for day in occurrences(e, start, end):
            put(day, {"kind": "event", "id": e["id"], "title": e["title"], "time": e.get("start_time"),
                      "end_time": e.get("end_time"), "done": False, "project_id": e.get("project_id")})
    for t in tasks:
        if t.get("due_date") and (include_done or not t["done"]):
            day = d(t["due_date"])
            if start <= day <= end:
                put(day, {"kind": "task", "id": t["id"], "title": t["text"], "time": None,
                          "end_time": None, "done": t["done"], "project_id": t.get("project_id")})
    for p in projects:
        if p.get("deadline") and not p.get("archived"):
            day = d(p["deadline"])
            if start <= day <= end:
                put(day, {"kind": "project", "id": p["id"], "title": p["name"], "time": None,
                          "end_time": None, "done": p["status"] == "fertig", "project_id": p["id"]})
    order = {"project": 0, "task": 1, "event": 2}
    for day in out:
        out[day].sort(key=lambda x: (x["time"] is not None, x["time"] or "", order[x["kind"]], x["title"].lower()))
    return out


def month_grid(year, month):
    """6 weeks × 7 days (Monday first) covering the month, as dates."""
    first = date(year, month, 1)
    start = first - timedelta(days=first.weekday())
    return [[start + timedelta(days=w * 7 + i) for i in range(7)] for w in range(6)]


def week_days(day):
    day = d(day)
    monday = day - timedelta(days=day.weekday())
    return [monday + timedelta(days=i) for i in range(7)]


def title_for(view, day):
    day = d(day)
    if view == "month":
        return tr("{month} {year}", month=MONTHS[day.month - 1], year=day.year)
    if view == "week":
        days = week_days(day)
        return tr("KW {week}", week=day.isocalendar()[1]) + f" · {days[0]:%d.%m.} – {days[-1]:%d.%m.%Y}"
    return tr("{weekday}, {day}. {month} {year}", weekday=WEEKDAYS[day.weekday()], day=day.day,
              month=MONTHS[day.month - 1], year=day.year)


def shift(view, day, step):
    """Previous/next period for the ◀ ▶ buttons."""
    day = d(day)
    if view == "month":
        return add_months(day.replace(day=1), step)
    return day + timedelta(days=step * (7 if view == "week" else 1))


def label(entry):
    """'09:30 Dreh', 'Aufgabe: Skript', 'Deadline: Solar'."""
    if entry["kind"] == "task":
        return f"☐ {entry['title']}" if not entry["done"] else f"☑ {entry['title']}"
    if entry["kind"] == "project":
        return "◆ " + tr("Deadline: {name}", name=entry["title"])
    return f"{entry['time']} {entry['title']}" if entry["time"] else entry["title"]
