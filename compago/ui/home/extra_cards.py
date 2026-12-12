"""More Home widgets: calendar, deadlines, lists, activity, goals … All show real data only."""

from datetime import date, datetime, timedelta, timezone

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QMessageBox

from ...core import dates, launch
from ...core import calendar as cal
from ...core.task_views import is_overdue, is_today
from ...storage import (activity_store, content_store, event_store, file_store, focus_store, launcher_store,
                        milestone_store, project_store, task_store)
from ...storage.entities import LABEL
from ..widgets.common import Card, button, label
from .overview_cards import ListCard
from compago.i18n import tr

DEADLINE_DAYS = 14
ACTION = {"created": tr("angelegt"), "updated": tr("geändert"), "done": tr("erledigt"), "reopened": tr("wieder geöffnet"),
          "deleted": tr("gelöscht"), "archived": tr("archiviert"), "restored": tr("wiederhergestellt"),
          "focus_started": tr("Fokus gestartet"), "milestone": tr("Meilenstein erreicht")}
RUN = {"ok": tr("✓ erfolgreich"), "failed": tr("✕ fehlgeschlagen"), "skipped": tr("– übersprungen"),
       "waiting": tr("wartet"), "running": tr("läuft"), "cancelled": tr("abgebrochen")}


class _Linked(ListCard):
    """A list widget whose → opens its feature."""
    feature_requested = Signal(str)
    TITLE, FEATURE, EMPTY = "", "", ""

    def __init__(self):
        super().__init__(self.TITLE)
        go = button("→", "iconButton", tr("Öffnen"))
        go.setFixedSize(24, 24)
        go.clicked.connect(lambda: self.feature_requested.emit(self.FEATURE))
        self.header.addWidget(go)

    def load(self, db_path=None):
        rows, count = self.collect(db_path)
        self.count_label.setText(count)
        self.set_rows(rows, self.EMPTY)


class CalendarCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Kalender"), "calendar", tr("Keine Termine in den nächsten 7 Tagen.")
    timeline = True

    def collect(self, db):
        start, end = date.today(), date.today() + timedelta(days=6)
        days = cal.entries(start, end, event_store.list_events(db, start.isoformat(), end.isoformat()))
        rows = [(e["title"], dates.short(day.isoformat()) + (f" {e['time']}" if e["time"] else ""),
                 "event", e["id"], False) for day in sorted(days) for e in days[day]]
        return rows, f"{len(rows)}" if rows else ""


class DeadlinesCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Fristen"), "calendar", tr("In den nächsten 14 Tagen ist nichts fällig.")
    timeline = True

    def collect(self, db):
        today, end = dates.today(), (date.today() + timedelta(days=DEADLINE_DAYS)).isoformat()
        found = [(t["due_date"], t["text"], "task", t["id"]) for t in task_store.list_tasks(db)
                 if t["due_date"] and not t["done"]]
        for p in project_store.list_projects(db):
            if p["deadline"] and p["status"] != "fertig":
                found.append((p["deadline"], tr("Projekt: {name}", name=p["name"]), "project", p["id"]))
        found += [(m["due_date"], f"◆ {m['title']}", "project", m["project_id"])
                  for m in milestone_store.open_dated(db)]
        found = sorted(f for f in found if f[0] <= end)
        late = sum(f[0] < today for f in found)
        return ([(text, dates.short(day), kind, i, day < today) for day, text, kind, i in found],
                f"{len(found)}" + (tr(" · {n} überfällig", n=late) if late else "") if found else "")


class RecentProjectsCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Zuletzt bearbeitet"), "projects", tr("Noch an keinem Projekt gearbeitet.")

    def collect(self, db):
        rows, seen = [], set()
        for a in activity_store.recent(200, "project", db_path=db):
            if a["item_id"] in seen:
                continue
            seen.add(a["item_id"])
            p = project_store.get_project(a["item_id"], db)
            if p and not p["archived"]:
                rows.append((p["name"], dates.short(_local(a["at"])), "project", p["id"], False))
        return rows, ""




class ActivityCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Aktivität"), "history", tr("Noch nichts passiert.")

    def collect(self, db):
        from ...features import ITEM_FEATURE
        rows = []
        for a in activity_store.recent(30, db_path=db):
            kind = a["item_type"] if a["item_type"] in ITEM_FEATURE and a["action"] != "deleted" else None
            text = f"{LABEL.get(a['item_type'], a['item_type'])}: {a['title']}"
            rows.append((text, ACTION.get(a["action"], a["action"]), kind, a["item_id"] or 0, False))
        return rows, ""




class FilesCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Mediathek"), "files", tr("Noch nichts gesammelt.")

    def collect(self, db):
        files = sorted(file_store.list_files(db), key=lambda f: f["last_opened"] or f["added_at"], reverse=True)
        return [(f["name"], f["category"], "file", f["id"], False) for f in files[:12]], ""




class IdeasCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Ideen"), "ideas", tr("Noch keine Idee.")

    def collect(self, db):
        ideas = content_store.list_ideas(db)
        return [(i["title"], i["category"], "idea", i["id"], False) for i in ideas], f"{len(ideas)}" if ideas else ""


class LinksCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Schnellstart"), "quickstart", tr("Noch keine Programme. Mit → anlegen.")

    def collect(self, db):
        self._paths = {x["id"]: x["path"] for x in launcher_store.list_launchers(db)}
        return [(x["name"], "", "launcher", x["id"], False) for x in launcher_store.list_launchers(db)], ""

    def open_row(self, kind, item_id):
        error = launch.launch_item("app", self._paths[item_id])
        if error:
            QMessageBox.warning(self, tr("Konnte nicht öffnen"), error)




class FocusCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Fokus"), "focus", tr("Heute noch keine Fokuszeit. Mit → starten.")

    def collect(self, db):
        midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        minutes, sessions = 0.0, 0
        for s in focus_store.sessions(db, since=midnight.isoformat(timespec="seconds")):
            start = datetime.fromisoformat(s["started_at"])
            end = datetime.fromisoformat(s["ended_at"]) if s["ended_at"] else datetime.now(timezone.utc)
            minutes += max(0.0, (end - start).total_seconds() / 60)
            sessions += 1
        rows = [(tr("{n} Minuten heute", n=round(minutes)), f"{sessions}×", None, 0, False)] if sessions else []
        if focus_store.active(db):
            rows.insert(0, (tr("Session läuft gerade"), "", None, 0, False))
        return rows, ""


class ActivityGraphCard(Card):
    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Aktivität (14 Tage)"))
        from ..widgets.chart import Chart
        self.chart = Chart()
        self.chart.setMinimumHeight(140)
        self.body.addWidget(self.chart, 1)

    def load(self, db_path=None):
        first = date.today() - timedelta(days=13)
        days = {(first + timedelta(days=i)).isoformat(): 0 for i in range(14)}
        for at in activity_store.since(first, db_path):
            key = _local(at)
            if key in days:
                days[key] += 1
        self.series = list(days.items())
        self.chart.set_data([self.series] if any(days.values()) else [], [tr("Einträge")], "bar")


class TextCard(Card):
    def __init__(self):
        super().__init__(tr("Text"))
        self.text = label("", "bodyText", wrap=True)
        self.body.addWidget(self.text)
        self.body.addStretch()
        self.config = {}

    def load(self, db_path=None):
        self.text.setText(self.config.get("text") or tr("Noch leer. „Anpassen“, dann auf … klicken."))


def _local(stamp):
    """Local date of a stored UTC timestamp."""
    return datetime.fromisoformat(stamp).astimezone().date().isoformat()


TYPES = {"calendar": CalendarCard, "deadlines": DeadlinesCard, "recent_projects": RecentProjectsCard,
         "activity": ActivityCard, "activity_graph": ActivityGraphCard,
         "focus": FocusCard, "files": FilesCard, "links": LinksCard, "ideas": IdeasCard, "text": TextCard}
