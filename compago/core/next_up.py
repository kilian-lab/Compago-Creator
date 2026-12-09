"""The data behind the Phase 34 Home widgets, without Qt.

- next_task      "Jetzt dran": the one task to do next
- week_summary   "Wochenbilanz": time per project this week, focus time, finished tasks
- continue_items "Weitermachen": what you worked on last, each item once
- ago            "vor 5 min", "gestern 14:10" …
"""

from datetime import datetime, timedelta, timezone
from compago.i18n import tr

FAR = "9999-12-31"


def next_task(tasks, today, skipped=()):
    """Overdue first (oldest first), then due/started today, then what is "in Arbeit",
    then high priority, then anything with a due date, then the rest. Higher priority and
    the earlier date win inside a group. Done, archived, waiting and skipped tasks never."""
    def group(t):
        due = t.get("due_date") or ""
        if due and due < today:
            return 0
        if due == today or (not due and t.get("start_date") == today):
            return 1
        if t.get("stage") == "arbeit":
            return 2
        if (t.get("priority") or 0) >= 2:
            return 3
        return 4 if due else 5

    candidates = [t for t in tasks if not t["done"] and not t.get("archived") and not t.get("waiting_for")
                  and t["id"] not in skipped]
    if not candidates:
        return None
    return min(candidates, key=lambda t: (group(t), -(t.get("priority") or 0),
                                          t.get("due_date") or FAR, t["id"]))


def week_start(now=None):
    """Monday 00:00 of this week (local time)."""
    now = now or datetime.now()
    monday = now - timedelta(days=now.weekday())
    return monday.replace(hour=0, minute=0, second=0, microsecond=0)


def week_summary(entries, tasks, since):
    """entries: time_store.entries(since=…) (focus included). Returns
    {"projects": [(name, seconds)] biggest first, "total", "focus", "done"}."""
    per, total, focus = {}, 0, 0
    for e in entries:
        name = e.get("project_name") or "Ohne Projekt"
        per[name] = per.get(name, 0) + e["seconds"]
        total += e["seconds"]
        if e.get("focus"):
            focus += e["seconds"]
    since_utc = since.astimezone(timezone.utc).isoformat(timespec="seconds")
    done = sum(1 for t in tasks if t["done"] and (t.get("completed_at") or "") >= since_utc)
    return {"projects": sorted(per.items(), key=lambda kv: -kv[1]), "total": total, "focus": focus,
            "done": done}


def continue_items(activity, kinds, limit=8):
    """[(item_type, item_id, title, at)] newest first, each item once; deleted ones drop out."""
    out, seen = [], set()
    for a in activity:
        key = (a["item_type"], a["item_id"])
        if key in seen or not a["item_id"]:
            continue
        seen.add(key)
        if a["action"] == "deleted" or a["item_type"] not in kinds:
            continue
        out.append((a["item_type"], a["item_id"], a["title"], a["at"]))
        if len(out) >= limit:
            break
    return out


def ago(stamp, now=None):
    """German "how long ago" for a stored UTC timestamp."""
    then = datetime.fromisoformat(stamp).astimezone()
    now = (now or datetime.now(timezone.utc)).astimezone()
    minutes = int((now - then).total_seconds() // 60)
    if minutes < 1:
        return tr("gerade eben")
    if minutes < 60:
        return tr("vor {n} min", n=minutes)
    if then.date() == now.date():
        return tr("heute {time}", time=f"{then:%H:%M}")
    if then.date() == (now - timedelta(days=1)).date():
        return tr("gestern {time}", time=f"{then:%H:%M}")
    return f"{then:%d.%m.}"
