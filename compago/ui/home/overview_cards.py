"""Home cards for the workspace data: Heute (tasks), Projekte, Notizen.

Each row is clickable and opens the item in its feature. The "+" in each header
creates a new task / project / note right from Home.
"""

from PySide6.QtCore import QEvent, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QPushButton, QSizePolicy, QVBoxLayout

from ...core import calendar as cal
from ...core import dates, task_views
from ...storage import event_store, project_store, task_store
from .. import theme
from ..widgets.common import Card, button, label
from compago.i18n import tr

MAX_ROWS = 5


class RowButton(QPushButton):
    """A clickable row that never widens its card: the title gets "…", the meta stays whole."""

    def __init__(self, text, meta):
        super().__init__()
        self.full, self.meta = text, f"   ·   {meta}" if meta else ""
        self.setObjectName("linkRow")
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.setToolTip(text)
        self._show(text + self.meta)

    def _show(self, text):
        self.setText(text.replace("&", "&&"))       # "Q&A" stays "Q&A", not a keyboard shortcut

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def showEvent(self, event):
        super().showEvent(event)
        self._fit()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):   # e.g. another text size
            self._fit()

    def _fit(self):
        metrics = self.fontMetrics()
        room = self.width() - 28 - metrics.horizontalAdvance(self.meta)
        self._show(metrics.elidedText(self.full, Qt.ElideRight, max(room, 40)) + self.meta)


class ListCard(Card):
    open_requested = Signal(str, int)
    create_requested = Signal(str)          # "task", "project" or "note"

    max_rows = MAX_ROWS
    timeline = False        # v0.65.1: rows in time order hang on a line with a dot each (like a tracking view)

    def __init__(self, title, create_kind=None, create_tip=""):
        super().__init__(title)
        self.title_label.setObjectName("sectionLabel")
        self.count_label = label("", "dim")
        self.header.addWidget(self.count_label)
        if create_kind:
            add = button("+", "iconButton", create_tip)
            add.setFixedSize(24, 24)
            add.clicked.connect(lambda: self.create_requested.emit(create_kind))
            self.header.addWidget(add)
        self.rows = []
        self._row_box = QVBoxLayout()
        self._row_box.setSpacing(2)
        if self.timeline:
            self._row_box.setContentsMargins(18, 0, 0, 0)
        self.body.addLayout(self._row_box)
        self.body.addStretch()

    def paintEvent(self, event):
        super().paintEvent(event)
        buttons = [w for w in (self._row_box.itemAt(i).widget() for i in range(self._row_box.count()))
                   if isinstance(w, RowButton)]
        if not self.timeline or not buttons:
            return
        color = QColor(getattr(self, "wash", None) or theme.ACCENT_HEX)
        x = self._row_box.geometry().left() + 8     # inside the 18 px left margin of the rows
        ys = [b.geometry().center().y() for b in buttons]
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        line = theme.ink(40)
        if len(ys) > 1:
            p.setPen(QPen(line, 1.5))
            p.drawLine(QPointF(x, ys[0]), QPointF(x, ys[-1]))
        p.setPen(Qt.NoPen)
        for i, (y, b) in enumerate(zip(ys, buttons)):
            # v0.68 "Ruhe": a dot only says something – the next one in the accent, an overdue one in
            # the warning colour, all later ones a quiet grey (before, every dot was orange)
            dot = QColor(theme.WARN_HEX) if b.property("warn") else QColor(color) if i == 0 else theme.ink(90)
            p.setBrush(dot)
            p.drawEllipse(QPointF(x, y), 4.5 if i == 0 else 3.5, 4.5 if i == 0 else 3.5)
        p.end()

    def open_row(self, item_type, item_id):
        self.open_requested.emit(item_type, item_id)

    def set_rows(self, rows, empty_text):
        """rows: [(text, meta, item_type or None (not clickable), item_id, warn)]"""
        while self._row_box.count():
            w = self._row_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        self.rows = rows
        if not rows:
            self._row_box.addWidget(label(empty_text, "dim", wrap=True))
        for text, meta, item_type, item_id, warn in rows[:self.max_rows]:
            b = RowButton(text, meta)
            if warn:
                b.setProperty("warn", True)
            if item_type:
                b.clicked.connect(lambda checked=False, t=item_type, i=item_id: self.open_row(t, i))
            else:
                b.setEnabled(False)
            self._row_box.addWidget(b)
        if len(rows) > self.max_rows:
            self._row_box.addWidget(label(tr("+ {n} weitere", n=len(rows) - self.max_rows), "dim"))


class TodayCard(ListCard):
    def __init__(self):
        super().__init__(tr("Heute"), "task", tr("Neue Aufgabe für heute"))

    def load(self, db_path=None):
        tasks = task_store.list_tasks(db_path)
        overdue = [t for t in tasks if task_views.is_overdue(t)]
        today = [t for t in tasks if task_views.is_today(t)]
        rows = [(t["text"], tr("überfällig ") + dates.short(t["due_date"]), "task", t["id"], True)
                for t in task_views.sort_tasks(overdue, "faellig")]
        rows += [(t["text"], task_views.priority_mark(t["priority"]) or (t["project_name"] or ""),
                  "task", t["id"], False) for t in task_views.sort_tasks(today, "prioritaet")]
        day = dates.today()
        events = cal.entries(day, day, event_store.list_events(db_path, day, day)).get(
            cal.d(day), [])
        rows = [(e["title"], e["time"] or tr("ganztägig"), "event", e["id"], False) for e in events] + rows
        self.count_label.setText(tr("{n} heute", n=len(today))
                                 + (tr(" · {n} überfällig", n=len(overdue)) if overdue else "")
                                 + (tr(" · {n} Termine", n=len(events)) if events else ""))
        self.set_rows(rows, tr("Für heute steht nichts an. Mit + eine Aufgabe anlegen."))


class ProjectsCard(ListCard):
    def __init__(self):
        super().__init__(tr("Projekte"), "project", tr("Neues Projekt"))

    def load(self, db_path=None):
        projects = [p for p in project_store.list_projects(db_path) if p["status"] != "fertig"]
        rows = []
        for p in projects:
            meta = f"{round(p['progress'] * 100)} %" if p["task_total"] else ""
            days = dates.days_until(p["deadline"]) if p["deadline"] else None
            if p["deadline"]:
                meta = (meta + "  ·  " if meta else "") + tr("bis ") + dates.short(p["deadline"])
            rows.append((p["name"], meta, "project", p["id"], days is not None and days < 0))
        self.count_label.setText(tr("{n} aktiv", n=len(projects)) if projects else "")
        self.set_rows(rows, tr("Noch keine Projekte. Mit + das erste anlegen."))



