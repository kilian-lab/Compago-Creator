"""Task views (Heute, Überfällig, Erledigt …), search and sorting. Pure Python, no Qt.

Tasks are the dicts from storage.task_store.
"""

from .dates import today as _today
from compago.i18n import tr

VIEWS = [            # (key, label shown in the Aufgaben page)
    ("alle", tr("Alle")),
    ("heute", tr("Heute")),
    ("ueberfaellig", tr("Überfällig")),
    ("erledigt", tr("Erledigt")),
    ("prioritaet", tr("Nach Priorität")),
    ("projekt", tr("Pro Projekt")),
]
SORTS = [
    ("standard", tr("Offen zuerst")),
    ("faellig", tr("Fälligkeit")),
    ("prioritaet", tr("Priorität")),
    ("name", tr("Name")),
    ("neu", tr("Neueste")),
]


def is_overdue(task, today=None):
    return (not task["done"]) and bool(task.get("due_date")) and task["due_date"] < (today or _today())


def is_today(task, today=None):
    """Open and due today, or open and started today without a due date."""
    t = today or _today()
    if task["done"]:
        return False
    return task.get("due_date") == t or (not task.get("due_date") and task.get("start_date") == t)


def matches(task, query):
    q = (query or "").strip().lower()
    if not q:
        return True
    hay = " ".join([task.get("text", ""), task.get("description", "") or "",
                    task.get("project_name") or "", task.get("category") or ""]).lower()
    return all(word in hay for word in q.split())


def filter_tasks(tasks, view="alle", query="", project_id=None, today=None):
    t = today or _today()
    out = [task for task in tasks if matches(task, query)]
    if view == "heute":
        out = [x for x in out if is_today(x, t)]
    elif view == "ueberfaellig":
        out = [x for x in out if is_overdue(x, t)]
    elif view == "erledigt":
        out = [x for x in out if x["done"]]
    elif view == "prioritaet":
        out = [x for x in out if not x["done"] and x.get("priority", 0) > 0]
    elif view == "projekt":
        out = [x for x in out if x.get("project_id") == project_id] if project_id else \
              [x for x in out if x.get("project_id")]
    return out


def sort_tasks(tasks, key="standard"):
    far = "9999-12-31"
    if key == "faellig":
        return sorted(tasks, key=lambda x: (x["done"], x.get("due_date") or far, x["id"]))
    if key == "prioritaet":
        return sorted(tasks, key=lambda x: (x["done"], -x.get("priority", 0), x.get("due_date") or far, x["id"]))
    if key == "name":
        return sorted(tasks, key=lambda x: (x["done"], x["text"].lower()))
    if key == "neu":
        return sorted(tasks, key=lambda x: (x["done"], -x["id"]))
    return sorted(tasks, key=lambda x: (x["done"], x["id"]))


def nest(tasks):
    """Subtasks directly under their parent (when the parent is shown too). `indent` marks them."""
    ids = {x["id"] for x in tasks}
    children = {}
    for x in tasks:
        if x.get("parent_id") in ids:
            children.setdefault(x["parent_id"], []).append(x)
    out = []
    for x in tasks:
        if x.get("parent_id") in ids:
            continue
        out.append(x)
        out += [dict(c, indent=True) for c in children.get(x["id"], ())]
    return out


def column(task):
    """Board column: 'offen', 'arbeit' or 'erledigt'."""
    return tr("erledigt") if task["done"] else task.get("stage") or "offen"


COLUMNS = [("offen", tr("Offen")), ("arbeit", tr("In Arbeit")), ("erledigt", tr("Erledigt"))]


def default_sort(view):
    return {"prioritaet": "prioritaet", "ueberfaellig": "faellig", "heute": "prioritaet"}.get(view, "standard")


def priority_mark(priority):
    """'!!!' for high … '' for none (text, so colour is not the only signal)."""
    return "!" * int(priority or 0)
