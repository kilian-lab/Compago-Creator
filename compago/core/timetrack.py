"""Time reports without Qt: week ranges, totals per project and per day, CSV."""

import csv
import io
from datetime import date, datetime, time, timedelta

from .dates import WEEKDAYS_SHORT
from .focus import duration
from compago.i18n import tr

DAYS = WEEKDAYS_SHORT


def week_of(day):
    """(monday 00:00, next monday 00:00) as local datetimes."""
    monday = day - timedelta(days=day.weekday())
    start = datetime.combine(monday, time())
    return start, start + timedelta(days=7)


def local_day(iso_text):
    return datetime.fromisoformat(iso_text).astimezone().date()


def report(entries, monday):
    """Totals for one week: {"total", "projects": [(name, seconds)], "days": [(label, seconds)]}."""
    per_project, per_day = {}, {monday + timedelta(days=i): 0 for i in range(7)}
    total = 0
    for e in entries:
        day = local_day(e["started_at"])
        if day not in per_day:
            continue
        per_day[day] += e["seconds"]
        name = e.get("project_name") or tr("Ohne Projekt")
        per_project[name] = per_project.get(name, 0) + e["seconds"]
        total += e["seconds"]
    return {"total": total,
            "projects": sorted(per_project.items(), key=lambda kv: -kv[1]),
            "days": [(f"{DAYS[d.weekday()]} {d:%d.%m.}", s) for d, s in per_day.items()]}


def hours(seconds):
    return round(seconds / 3600, 2)


def to_csv(entries):
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\n")
    w.writerow([tr("Datum"), tr("Start"), tr("Ende"), tr("Dauer (h)"), tr("Projekt"), tr("Aufgabe"), tr("Quelle"), tr("Notiz")])
    for e in sorted(entries, key=lambda e: e["started_at"]):
        start = datetime.fromisoformat(e["started_at"]).astimezone()
        end = datetime.fromisoformat(e["ended_at"]).astimezone() if e.get("ended_at") else None
        w.writerow([f"{start:%d.%m.%Y}", f"{start:%H:%M}", f"{end:%H:%M}" if end else tr("läuft"),
                    str(hours(e["seconds"])).replace(".", ","), e.get("project_name") or "",
                    e.get("task_text") or "", {"focus": tr("Fokus"), "manual": tr("Manuell")}.get(e.get("source"), tr("Timer")),
                    e.get("note") or ""])
    return out.getvalue()


def summary_line(rep):
    top = rep["projects"][0][0] if rep["projects"] else "–"
    return tr("Diese Woche {time} · meiste Zeit: {name}", time=duration(rep["total"]), name=top)


def parse_duration(text):
    """'1:30' / '90' (minutes) / '1,5h' -> seconds; raises ValueError."""
    t = (text or "").strip().lower().replace(" ", "")
    if not t:
        raise ValueError(tr("Bitte eine Dauer eingeben"))
    if ":" in t:
        h, m = t.split(":", 1)
        return int(h) * 3600 + int(m) * 60
    if t.endswith("h"):
        return int(float(t[:-1].replace(",", ".")) * 3600)
    return int(float(t.replace(",", ".")) * 60)


def today():
    return date.today()
