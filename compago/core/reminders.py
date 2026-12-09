"""What should be announced right now? Pure Python, no Qt, no database.

`due(now, events, tasks, projects, free_gb)` returns notification candidates. Each has a
`key`; the store ignores keys it has seen, so calling this every minute is safe.

- Appointment reminders: at start − reminder_minutes (all-day appointments: 08:00).
  They are only announced up to 12 hours late, so old ones don't flood in after a break.
- Tasks: once per day for "fällig heute" and for "überfällig".
- Projects: once when the deadline is 3 days away or less (and again when overdue).
- System: low free disk space, once per day.
"""

from datetime import date, datetime, time, timedelta

from . import calendar as cal
from compago.i18n import tr

LATE_LIMIT = timedelta(hours=12)
ALL_DAY_AT = time(8, 0)
PROJECT_WARN_DAYS = 3
SUMMARY_FROM = 4                    # 4+ due/overdue tasks become ONE notification each
LOW_DISK_GB = 10
HIGH_PERCENT = 95                   # RAM now, CPU for CPU_MINUTES checks in a row
CPU_MINUTES = 5


def _when(text):
    h, m = text.split(":")
    return time(int(h), int(m))


def due(now, events=(), tasks=(), projects=(), free_gb=None, contacts=(), ram=None, cpu_minutes=0):
    out = []
    today = now.date()
    for e in events:
        if e.get("reminder_minutes") is None:
            continue
        for day in cal.occurrences(e, today - timedelta(days=1), today + timedelta(days=1)):
            start = datetime.combine(day, _when(e["start_time"]) if e.get("start_time") else ALL_DAY_AT)
            fire = start - timedelta(minutes=e["reminder_minutes"]) if e.get("start_time") else start
            if fire <= now <= fire + LATE_LIMIT:
                when = tr("um {time}", time=e["start_time"]) if e.get("start_time") else tr("ganztägig")
                if day != today:
                    when = f"{cal.WEEKDAYS[day.weekday()]} {when}"
                out.append({"key": f"event:{e['id']}:{day.isoformat()}", "category": "erinnerung",
                            "title": e["title"], "body": tr("Termin {when}", when=when),
                            "item_type": "event", "item_id": e["id"]})
    due_today, late = [], []
    for t in tasks:
        if t.get("remind_at") and not t.get("done"):
            fire = datetime.fromisoformat(t["remind_at"])
            if fire <= now <= fire + LATE_LIMIT:
                out.append({"key": f"task-remind:{t['id']}:{t['remind_at']}", "category": "erinnerung",
                            "title": t["text"], "body": tr("Erinnerung an die Aufgabe"),
                            "item_type": "task", "item_id": t["id"]})
        if t.get("done") or not t.get("due_date"):
            continue
        due_day = date.fromisoformat(t["due_date"])
        if due_day == today:
            due_today.append(t)
        elif due_day < today:
            late.append((due_day, t))
    if len(due_today) >= SUMMARY_FROM:
        out.append({"key": f"task-today-all:{today}", "category": "aufgabe",
                    "title": tr("{n} Aufgaben heute fällig", n=len(due_today)),
                    "body": ", ".join(t["text"] for t in due_today[:3]) + " …", "item_type": None, "item_id": None})
    else:
        for t in due_today:
            out.append({"key": f"task-today:{t['id']}:{today}", "category": "aufgabe",
                        "title": t["text"], "body": tr("Heute fällig"), "item_type": "task", "item_id": t["id"]})
    if len(late) >= SUMMARY_FROM:
        out.append({"key": f"task-late-all:{today}", "category": "aufgabe",
                    "title": tr("{n} Aufgaben überfällig", n=len(late)),
                    "body": ", ".join(t["text"] for _, t in sorted(late, key=lambda x: x[0])[:3]) + " …",
                    "item_type": None, "item_id": None})
    else:
        for due_day, t in late:
            out.append({"key": f"task-late:{t['id']}:{today}", "category": "aufgabe",
                        "title": t["text"], "body": tr("Überfällig seit {date}", date=f"{due_day:%d.%m.}"),
                        "item_type": "task", "item_id": t["id"]})
    for p in projects:
        if not p.get("deadline") or p.get("archived") or p.get("status") == "fertig":
            continue
        days = (date.fromisoformat(p["deadline"]) - today).days
        if 0 <= days <= PROJECT_WARN_DAYS:
            text = (tr("Deadline heute") if days == 0 else tr("Deadline in 1 Tag") if days == 1
                    else tr("Deadline in {n} Tagen", n=days))
            out.append({"key": f"project-soon:{p['id']}:{p['deadline']}", "category": "projekt",
                        "title": p["name"], "body": text, "item_type": "project", "item_id": p["id"]})
        elif days < 0:
            out.append({"key": f"project-late:{p['id']}:{p['deadline']}", "category": "projekt",
                        "title": p["name"], "body": tr("Deadline überschritten"),
                        "item_type": "project", "item_id": p["id"]})
    for c in contacts:
        if c.get("next_follow_up") and c["next_follow_up"] <= today.isoformat():
            out.append({"key": f"contact:{c['id']}:{c['next_follow_up']}", "category": "erinnerung",
                        "title": tr("Nachfassen: {name}", name=c["name"]), "body": c.get("company") or tr("Kontakt melden"),
                        "item_type": "contact", "item_id": c["id"]})
    if free_gb is not None and free_gb < LOW_DISK_GB:
        out.append({"key": f"disk:{today}", "category": "system", "title": tr("Wenig Speicherplatz"),
                    "body": tr("Nur noch {n} GB frei auf dem Systemlaufwerk", n=f"{free_gb:.0f}"),
                    "item_type": None, "item_id": None})
    if ram is not None and ram >= HIGH_PERCENT:
        out.append({"key": f"ram:{today}", "category": "system", "title": tr("Arbeitsspeicher fast voll"),
                    "body": tr("{n} % belegt. Unter „System“ siehst du, welche Programme viel brauchen.", n=f"{ram:.0f}"),
                    "item_type": None, "item_id": None})
    if cpu_minutes >= CPU_MINUTES:
        out.append({"key": f"cpu:{today}", "category": "system", "title": tr("Prozessor stark ausgelastet"),
                    "body": tr("Seit {n} Minuten über {limit} %.", n=cpu_minutes, limit=HIGH_PERCENT), "item_type": None, "item_id": None})
    return out
