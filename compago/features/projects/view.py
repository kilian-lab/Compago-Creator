"""Projekte feature: an overview of project cards and one workspace page per project.

Overview  : chips Aktiv / Alle / Archiv, "+ Neues Projekt", a grid of glass cards with
            status, deadline and progress (counted from the project's tasks).
Workspace : name, status, deadline, description, progress, then the project's tasks
            (quick add), its files, linked items and recent activity. Chips switch to a board, the
            plan (bars, milestones, dependencies) and statistics.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QGridLayout, QHBoxLayout, QInputDialog,
                               QLineEdit, QMenu,
                               QMessageBox, QProgressBar, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from ...core import dates, project_plan
from ...core.task_views import nest
from ...storage import (activity_store, dependency_store, file_store, link_store, milestone_store,
                        project_store, task_store)
from ...storage.entities import LABEL, PROJECT
from ...ui import motion
from ...ui.glass import GlassFrame
from ...ui.widgets.common import (Card, ElidedLabel, FeaturePage, button, clear_list, label,
                                  scroll_list)
from ...ui.widgets.forms import DateField, FormDialog
from ...ui.widgets.linking import HistoryDialog
from ...ui.widgets.task_row import TaskRow
from ...ui.widgets.thumbs import load_pixmap
from ..tasks.board import Board
from ..tasks.dialog import TaskDialog
from .dialog import ProjectDialog
from .templates import TemplatesDialog
from .timeline import Timeline
from compago.i18n import tr

COLUMNS = 3
FILTERS = [("aktiv", tr("Aktiv")), ("alle", tr("Alle")), ("archiv", tr("Archiv"))]
ACTION_TEXT = {"created": tr("angelegt"), "updated": tr("geändert"), "done": tr("erledigt"),
               "reopened": tr("wieder geöffnet"), "deleted": tr("gelöscht"), "archived": tr("archiviert"),
               "restored": tr("wiederhergestellt"), "focus_started": tr("Fokus gestartet"),
               "milestone": tr("Meilenstein erreicht")}
TABS = [("overview", tr("Übersicht")), ("board", tr("Board")), ("plan", tr("Zeitplan")), ("stats", tr("Statistik"))]


def deadline_text(project):
    if not project.get("deadline"):
        return ""
    days = dates.days_until(project["deadline"])
    text = tr("Deadline ") + dates.short(project["deadline"])
    if days is not None and days < 0 and project["status"] != "fertig":
        text += tr(" · überschritten")
    return text


def meta_line(project):
    parts = [tr(project_store.STATUS_LABEL[project["status"]])]
    if project.get("category"):
        parts.append(project["category"])
    if project["priority"]:
        parts.append("!" * project["priority"])
    if project.get("deadline"):
        parts.append(deadline_text(project))
    if project["archived"]:
        parts.append(tr("archiviert"))
    return "  ·  ".join(parts)


def progress_text(project):
    total, done = project["task_total"], project["task_done"]
    if not total:
        return tr("Noch keine Aufgaben")
    return tr("{done} von {total} Aufgaben erledigt", done=done, total=total)


def project_title(project):
    return f"{project['icon']}  {project['name']}" if project.get("icon") else project["name"]


class MilestoneDialog(FormDialog):
    def __init__(self, title="", due=None, parent=None):
        super().__init__(tr("Meilenstein"), parent)
        self.title = self.add_row(tr("TITEL"), QLineEdit(title))
        self.due = self.add_row(tr("DATUM"), DateField(tr("Bis wann"), due))
        self.finish()


class ProjectCard(GlassFrame):
    open_requested = Signal(int)
    menu_requested = Signal(int, object)

    def __init__(self, project):
        super().__init__()                  # v0.66.0: the card radius (P5)
        self.setObjectName("projectCard")
        self.project = project
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(150)
        self.setMaximumHeight(180)
        self.set_hoverable()
        col = QVBoxLayout(self)
        col.setContentsMargins(20, 18, 20, 18)
        col.setSpacing(6)
        self.name = ElidedLabel(project_title(project), "wsName")
        if project.get("color") and QColor(project["color"]).isValid():
            stripe = QWidget()
            stripe.setFixedSize(44, 4)
            stripe.setStyleSheet(f"background: {QColor(project['color']).name()}; border-radius: 2px;")
            col.addWidget(stripe)
        col.addWidget(self.name)
        overdue = project.get("deadline") and (dates.days_until(project["deadline"]) or 0) < 0 \
            and project["status"] != "fertig"
        col.addWidget(label(meta_line(project), "rowWarn" if overdue else "rowMeta"))
        if project["description"]:
            col.addWidget(ElidedLabel(project["description"].splitlines()[0], "dim"))
        col.addStretch()
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(round(project["progress"] * 100))
        col.addWidget(bar)
        col.addWidget(label(progress_text(project), "dim"))
        self.setToolTip(tr("Klick: öffnen · Rechtsklick: bearbeiten, archivieren, löschen"))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.open_requested.emit(self.project["id"])

    def contextMenuEvent(self, event):
        self.menu_requested.emit(self.project["id"], event.globalPos())


class LinkList(QWidget):
    """Clickable rows (notes, linked items, activity); empty text when there is nothing."""
    clicked = Signal(str, int)

    def __init__(self, empty_text):
        super().__init__()
        self._empty = empty_text
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(4)

    def set_rows(self, rows):
        """rows: [(text, meta, item_type or None, item_id)]"""
        while self.layout_.count():
            w = self.layout_.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not rows:
            self.layout_.addWidget(label(self._empty, "dim", wrap=True))
        for text, meta, item_type, item_id in rows:
            b = button(f"{text}" + (f"   {meta}" if meta else ""), "linkRow")
            b.setToolTip(text)
            if item_type:
                b.clicked.connect(lambda checked=False, t=item_type, i=item_id: self.clicked.emit(t, i))
            else:
                b.setEnabled(False)
            self.layout_.addWidget(b)
        self.count = len(rows)


class ProjectWorkspace(QWidget):
    back_requested = Signal()
    open_requested = Signal(str, int)
    changed = Signal()

    def __init__(self, db_path=None):
        super().__init__()
        self._db = db_path
        self.project_id = None
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)

        top = QHBoxLayout()
        back = button(tr("← Alle Projekte"), "textButton")
        back.clicked.connect(self.back_requested.emit)
        top.addWidget(back)
        top.addStretch()
        self.edit_button = button(tr("Bearbeiten"), "ghostButton", opens_window=True)
        self.edit_button.clicked.connect(self.edit)
        self.archive_button = button(tr("Archivieren"), "ghostButton")
        self.archive_button.clicked.connect(self.toggle_archive)
        self.delete_button = button(tr("Löschen"), "ghostButton")
        self.delete_button.clicked.connect(self.ask_delete)
        self.history_button = button(tr("Verlauf"), "ghostButton", tr("Was an diesem Projekt geändert wurde"))
        self.history_button.clicked.connect(
            lambda: HistoryDialog(PROJECT, self.project_id, self._db, self).exec())
        for b in (self.edit_button, self.history_button, self.archive_button, self.delete_button):
            top.addWidget(b)
        col.addLayout(top)

        self.cover = label("")
        self.cover.setFixedHeight(120)
        self.cover.hide()
        col.addWidget(self.cover)
        self.name = label("", "bigName")
        self.meta = label("", "rowMeta")
        self.description = label("", "bodyText", wrap=True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setMaximumWidth(420)
        self.progress_label = label("", "dim")
        for w in (self.name, self.meta, self.description, self.progress, self.progress_label):
            col.addWidget(w)

        bar = QHBoxLayout()
        group = QButtonGroup(self)
        self.tab_buttons = {}
        for key, text in TABS:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(len(text) * 8 + 28)
            chip.clicked.connect(lambda checked=False, k=key: self.show_tab(k))
            group.addButton(chip)
            bar.addWidget(chip)
            self.tab_buttons[key] = chip
        self.tab_buttons["overview"].setChecked(True)
        bar.addStretch()
        self.search = QLineEdit()
        self.search.setObjectName("inlineEdit")
        self.search.setPlaceholderText(tr("In diesem Projekt suchen …"))
        self.search.setClearButtonEnabled(True)
        self.search.setFixedWidth(260)
        self.search.textChanged.connect(lambda _: self.refresh())
        bar.addWidget(self.search)
        col.addLayout(bar)
        self.tabs = QStackedWidget()
        col.addWidget(self.tabs, 1)

        overview = QWidget()
        grid = QHBoxLayout(overview)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(16)
        # tasks of this project
        self.tasks_card = Card(tr("Aufgaben"))
        new_task = button(tr("+ Mit Details"), "ghostButton", opens_window=True)
        new_task.clicked.connect(self.new_task)
        self.tasks_card.header.addWidget(new_task)
        self.task_input = QLineEdit()
        self.task_input.setObjectName("inlineEdit")
        self.task_input.setPlaceholderText(tr("Aufgabe für dieses Projekt … (Enter)"))
        self.task_input.returnPressed.connect(self._submit_task)
        self.tasks_card.body.addWidget(self.task_input)
        self.task_scroll, self.task_list = scroll_list()
        self.tasks_card.body.addWidget(self.task_scroll, 1)
        grid.addWidget(self.tasks_card, 3)

        side_host = QWidget()
        side = QVBoxLayout(side_host)
        side.setContentsMargins(0, 0, 0, 0)
        side.setSpacing(16)
        self.milestones_card = Card(tr("Meilensteine"))
        new_ms = button(tr("+ Meilenstein"), "ghostButton", opens_window=True)
        new_ms.clicked.connect(lambda: self.new_milestone())
        self.milestones_card.header.addWidget(new_ms)
        self.milestone_box = QVBoxLayout()
        self.milestone_box.setSpacing(4)
        self.milestones_card.body.addLayout(self.milestone_box)
        side.addWidget(self.milestones_card)
        self.milestone_checks = {}
        self.files_card = Card(tr("Dateien"))
        self.files = LinkList(tr("Keine Dateien. In „Dateien“ einer Datei dieses Projekt geben."))
        self.files.clicked.connect(self.open_requested.emit)
        self.files_card.body.addWidget(self.files)
        side.addWidget(self.files_card)
        self.links_card = Card(tr("Verknüpft"))
        related = button(tr("+ Projekt"), "ghostButton", tr("Ein verwandtes Projekt verknüpfen"))
        related.clicked.connect(lambda: self.relate())
        waits = button(tr("+ Wartet auf"), "ghostButton", tr("Dieses Projekt wartet auf ein anderes"))
        waits.clicked.connect(lambda: self.wait_for())
        self.links_card.header.addWidget(related)
        self.links_card.header.addWidget(waits)
        self.waits = label("", "rowWarn", wrap=True)
        self.links_card.body.addWidget(self.waits)
        self.links = LinkList(tr("Nichts verknüpft. In einer Notiz: „Mit Projekt verknüpfen“."))
        self.links.clicked.connect(self.open_requested.emit)
        self.links_card.body.addWidget(self.links)
        side.addWidget(self.links_card)
        self.activity_card = Card(tr("Aktivität"))
        self.activity = LinkList(tr("Noch keine Aktivität."))
        self.activity_card.body.addWidget(self.activity)
        side.addWidget(self.activity_card)
        side.addStretch()
        side_scroll = QScrollArea()
        side_scroll.setObjectName("plain")
        side_scroll.setWidgetResizable(True)
        side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side_scroll.setWidget(side_host)
        grid.addWidget(side_scroll, 2)
        self.tabs.addWidget(overview)

        self.board = Board()
        self.board.moved.connect(self._move)
        self.board.edit_requested.connect(self.edit_task)
        self.board.menu_requested.connect(lambda tid, pos: self.open_requested.emit("task", tid))
        self.tabs.addWidget(self.board)

        plan = QWidget()
        pcol = QVBoxLayout(plan)
        pcol.setContentsMargins(0, 0, 0, 0)
        self.plan_info = label("", "rowMeta")
        pcol.addWidget(self.plan_info)
        plan_scroll = QScrollArea()
        plan_scroll.setObjectName("plain")
        plan_scroll.setWidgetResizable(True)
        self.timeline = Timeline()
        self.timeline.open_task.connect(self.edit_task)
        plan_scroll.setWidget(self.timeline)
        pcol.addWidget(plan_scroll, 1)
        self.tabs.addWidget(plan)

        from ...ui.widgets.chart import Chart
        stats_card = Card(tr("Statistik"))
        self.stats_text = label("", "bodyText", wrap=True)
        stats_card.body.addWidget(self.stats_text)
        stats_card.body.addWidget(label(tr("Erledigte Aufgaben pro Woche (Montag)"), "muted"))
        self.chart = Chart()
        stats_card.body.addWidget(self.chart, 1)
        self.tabs.addWidget(stats_card)
        self.task_rows = {}

    # --- loading -------------------------------------------------------------------
    def show_tab(self, key):
        self.tab_buttons[key].setChecked(True)
        index = [k for k, _ in TABS].index(key)
        changed = index != self.tabs.currentIndex()
        self.tabs.setCurrentIndex(index)
        if changed:
            motion.reveal(self.tabs.currentWidget())
        self.search.setVisible(key == "overview")

    def load(self, project_id):
        if project_id != self.project_id:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.show_tab("overview")
        self.project_id = project_id
        self.refresh()

    def refresh(self):
        p = project_store.get_project(self.project_id, self._db) if self.project_id else None
        if p is None:
            self.back_requested.emit()
            return
        self.project = p
        self.name.setText(project_title(p))
        pix = load_pixmap(p["cover"], 1600, 500) if p.get("cover") else None
        self.cover.setVisible(pix is not None)
        if pix is not None:
            self.cover.setPixmap(pix.scaledToHeight(120, Qt.SmoothTransformation))
        self.meta.setText(meta_line(p))
        self.description.setText(p["description"] or tr("Keine Beschreibung."))
        self.progress.setValue(round(p["progress"] * 100))
        self.progress_label.setText(progress_text(p))
        self.archive_button.setText(tr("Wiederherstellen") if p["archived"] else tr("Archivieren"))

        clear_list(self.task_list)
        self.task_rows = {}
        tasks = task_store.list_tasks(self._db, project_id=p["id"])
        milestones = milestone_store.list_for(p["id"], self._db)
        self.board.show_tasks(tasks)
        plan = project_plan.timeline(tasks, milestones, p.get("deadline"))
        self.timeline.set_plan(plan, dependency_store.edges("task", self._db))
        self.plan_info.setText(tr("Balken: Aufgaben · Rauten: Meilensteine · gestrichelt: heute")
                               + (tr(" · {n} ohne Datum nicht gezeigt", n=plan["undated"]) if plan["undated"] else ""))
        s = project_plan.stats(tasks, milestones)
        self.stats_text.setText(tr("Noch keine Aufgaben.") if not s["total"] else
                                tr("{done} von {total} Aufgaben erledigt ({percent} %) · {open} offen · {overdue} überfällig · "
                                   "{milestones_done} von {milestones} Meilensteinen", **s))
        self.chart.set_data([s["per_week"]] if s["done"] else [], [tr("Erledigt")], "bar")
        self._fill_milestones(milestones)
        query = self.search.text().strip().lower()
        hit = lambda text: query in (text or "").lower()  # noqa: E731
        tasks = [t for t in tasks if hit(t["text"]) or hit(t["description"])]
        if not tasks and query:
            self.task_list.insertWidget(0, label(tr("Keine passende Aufgabe."), "dim"))
        elif not tasks:
            self.task_list.insertWidget(0, label(tr("Noch keine Aufgaben. Schreib oben eine hinein."), "dim"))
        for task in nest(tasks):
            row = TaskRow(task, show_project=False)
            row.toggled.connect(self._toggle)
            row.edit_requested.connect(self.edit_task)
            row.menu_requested.connect(lambda tid, pos: self.open_requested.emit("task", tid))
            self.task_list.insertWidget(self.task_list.count() - 1, row)
            self.task_rows[task["id"]] = row

        self.files.set_rows([(f["name"], f["category"], "file", f["id"])
                             for f in file_store.list_files(self._db, project_id=p["id"]) if hit(f["name"])])
        linked = link_store.connected(PROJECT, p["id"], self._db)
        self.links.set_rows([(l["title"], LABEL[l["type"]], l["type"], l["id"]) for l in linked if hit(l["title"])])
        waits = [w["title"] + (" ✓" if w["done"] else "")
                 for w in dependency_store.waits_for("project", p["id"], self._db)]
        self.waits.setText(tr("Wartet auf: ") + ", ".join(waits))
        self.waits.setVisible(bool(waits))
        events = activity_store.recent(8, PROJECT, p["id"], self._db)
        self.activity.set_rows([(tr(ACTION_TEXT.get(e["action"], e["action"])).capitalize(),
                                 e["at"][:10], None, 0) for e in events])

    # --- milestones, related projects -------------------------------------------------
    def _fill_milestones(self, milestones):
        while self.milestone_box.count():
            w = self.milestone_box.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.milestone_checks = {}
        if not milestones:
            self.milestone_box.addWidget(label(tr("Noch keine Meilensteine."), "dim"))
        for m in milestones:
            late = m["due_date"] and not m["done"] and (dates.days_until(m["due_date"]) or 0) < 0
            text = m["title"] + (f"   {dates.short(m['due_date'])}" if m["due_date"] else "")
            check = QCheckBox(text + (tr("  – überfällig") if late else ""))
            check.setChecked(m["done"])
            check.setToolTip(tr("Rechtsklick: bearbeiten oder löschen"))
            check.clicked.connect(lambda on, i=m["id"]: self.set_milestone(i, on))
            check.setContextMenuPolicy(Qt.CustomContextMenu)
            check.customContextMenuRequested.connect(
                lambda pos, w=check, ms=m: self._milestone_menu(ms, w.mapToGlobal(pos)))
            self.milestone_box.addWidget(check)
            self.milestone_checks[m["id"]] = check

    def new_milestone(self, title=None, due=None):
        if title is None:
            dialog = MilestoneDialog(parent=self)
            if not dialog.exec():
                return None
            title, due = dialog.title.text(), dialog.due.value()
        if not title.strip():
            return None
        new_id = milestone_store.add(self.project_id, title, self._db, due)
        self.refresh()
        return new_id

    def set_milestone(self, milestone_id, done):
        milestone_store.set_done(milestone_id, done, self._db)
        self.refresh()

    def _milestone_menu(self, m, pos):
        menu = QMenu(self)
        edit, delete = menu.addAction(tr("Bearbeiten …")), menu.addAction(tr("Löschen"))
        chosen = menu.exec(pos)
        if chosen is edit:
            dialog = MilestoneDialog(m["title"], m["due_date"], self)
            if dialog.exec():
                milestone_store.update(m["id"], self._db, dialog.title.text(), dialog.due.value())
                self.refresh()
        elif chosen is delete:
            if QMessageBox.question(self, tr("Löschen"), tr("Meilenstein „{name}“ löschen?", name=m["title"])) == QMessageBox.Yes:
                milestone_store.delete(m["id"], self._db)
                self.refresh()

    def _pick_project(self, title):
        others = [p for p in project_store.list_projects(self._db) if p["id"] != self.project_id]
        if not others:
            QMessageBox.information(self, title, tr("Es gibt kein anderes Projekt."))
            return None
        names = [f"{p['name']}  (#{p['id']})" for p in others]
        name, ok = QInputDialog.getItem(self, title, tr("Projekt:"), names, 0, False)
        return others[names.index(name)]["id"] if ok else None

    def relate(self, other=None):
        other = other or self._pick_project(tr("Verwandtes Projekt"))
        if other:
            link_store.add_link(PROJECT, self.project_id, PROJECT, other, db_path=self._db)
            self.refresh()

    def wait_for(self, other=None):
        other = other or self._pick_project(tr("Wartet auf"))
        if not other:
            return False
        try:
            if not dependency_store.add("project", self.project_id, other, self._db):
                dependency_store.remove("project", self.project_id, other, self._db)   # chosen again: off
        except ValueError as error:
            QMessageBox.information(self, tr("Wartet auf"), str(error))
            return False
        self.refresh()
        return True

    def _move(self, task_id, column):
        task_store.set_stage(task_id, column, self._db)
        self.refresh()
        self.changed.emit()

    # --- actions ---------------------------------------------------------------------
    def add_task(self, text):
        text = text.strip()
        if not text:
            return None
        task_id = task_store.add_task(text, self._db, project_id=self.project_id)
        self.refresh()
        self.changed.emit()
        return task_id

    def _submit_task(self):
        self.add_task(self.task_input.text())
        self.task_input.clear()

    def _toggle(self, task_id, done):
        task_store.set_done(task_id, done, self._db)
        self.refresh()
        self.changed.emit()

    def new_task(self):
        if TaskDialog(None, self._db, self, project_id=self.project_id).exec():
            self.refresh()
            self.changed.emit()

    def edit_task(self, task_id):
        if TaskDialog(task_id, self._db, self).exec():
            self.refresh()
            self.changed.emit()

    def edit(self):
        if ProjectDialog(self.project_id, self._db, self).exec():
            self.refresh()
            self.changed.emit()

    def toggle_archive(self):
        project_store.archive_project(self.project_id, not self.project["archived"], self._db)
        self.refresh()
        self.changed.emit()

    def ask_delete(self):
        answer = QMessageBox.question(
            self, tr("Projekt löschen"),
            tr("„{name}“ wirklich löschen?", name=self.project["name"]) + "\n\n"
            + tr("Aufgaben und Notizen bleiben erhalten und verlieren nur die Zuordnung. "
                 "Tipp: Archivieren lässt sich rückgängig machen."))
        if answer == QMessageBox.Yes:
            project_store.delete_project(self.project_id, self._db)
            self.project_id = None
            self.changed.emit()
            self.back_requested.emit()


class ProjectsView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("Projekte"), tr("Jedes Projekt mit seinen Aufgaben, Notizen und seinem "
                                     "Fortschritt. Klick auf eine Karte öffnet es."))
        self._db = db_path
        self.filter = "aktiv"
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)

        # overview page
        overview = QWidget()
        col = QVBoxLayout(overview)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)
        bar = QHBoxLayout()
        group = QButtonGroup(self)
        self.filter_buttons = {}
        for key, text in FILTERS:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(80)
            chip.clicked.connect(lambda checked=False, k=key: self.set_filter(k))
            group.addButton(chip)
            bar.addWidget(chip)
            self.filter_buttons[key] = chip
        self.filter_buttons["aktiv"].setChecked(True)
        bar.addStretch()
        self.templates_button = button(tr("Vorlagen …"), "ghostButton", tr("Fertige Projekte, Listen und Notizen anlegen"))
        self.templates_button.clicked.connect(self.open_templates)
        bar.addWidget(self.templates_button)
        self.new_button = button(tr("+ Neues Projekt"), "ghostButton", opens_window=True)
        self.new_button.clicked.connect(self.new_project)
        bar.addWidget(self.new_button)
        col.addLayout(bar)

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(16)
        self.grid.setAlignment(Qt.AlignTop)
        for c in range(COLUMNS):
            self.grid.setColumnStretch(c, 1)
        scroll = QScrollArea()
        scroll.setObjectName("plain")
        scroll.setWidgetResizable(True)
        holder = QWidget()
        hcol = QVBoxLayout(holder)
        hcol.setContentsMargins(0, 0, 0, 0)
        hcol.addWidget(self.grid_host)
        hcol.addStretch()
        scroll.setWidget(holder)
        col.addWidget(scroll, 1)
        self.stack.addWidget(overview)
        self.overview = overview

        self.workspace = ProjectWorkspace(db_path)
        self.workspace.back_requested.connect(self.show_overview)
        self.workspace.open_requested.connect(self.open_requested.emit)
        self.workspace.changed.connect(self._update_info)
        self.stack.addWidget(self.workspace)
        self.cards = {}
        self.refresh()

    # --- public ----------------------------------------------------------------------
    def set_filter(self, key):
        self.filter = key
        self.filter_buttons[key].setChecked(True)
        self.refresh()

    def refresh(self):
        if self.stack.currentWidget() is self.workspace and self.workspace.project_id:
            self.workspace.refresh()
        self._fill_grid()
        self._update_count()

    def open_item(self, project_id):
        self.workspace.load(project_id)
        if self.workspace.project_id:
            if self.stack.currentWidget() is not self.workspace:
                self.stack.setCurrentWidget(self.workspace)
                motion.reveal(self.workspace)

    def show_overview(self):
        self.stack.setCurrentWidget(self.overview)
        self._fill_grid()

    def new_project(self):
        dialog = ProjectDialog(None, self._db, self)
        if dialog.exec() and dialog.saved_id:
            self.refresh()
            self.open_item(dialog.saved_id)

    def open_templates(self):
        dialog = TemplatesDialog(self._db, self)
        if dialog.exec() and dialog.made:
            self.refresh()
            if dialog.made["projects"]:
                self.open_item(dialog.made["projects"][0])

    # --- internals ---------------------------------------------------------------------
    def _projects(self):
        archived = {"aktiv": False, "alle": None, "archiv": True}[self.filter]
        return project_store.list_projects(self._db, archived=archived)

    def _fill_grid(self):
        # v0.67.16: 150 cards cost 130–150 ms to build and lay out – after one ticked-off task the whole
        # grid was built again. Same projects in the same order on the same day: only the cards whose
        # project changed are replaced, in their cell.
        projects = self._projects()
        shown = getattr(self, "_shown", None)
        if (shown is not None and shown[0] == dates.today() and projects
                and [p["id"] for p in projects] == [p["id"] for p in shown[1]]):
            for n, (old_p, new_p) in enumerate(zip(shown[1], projects)):
                if old_p == new_p:
                    continue
                old = self.cards.pop(new_p["id"], None)
                if old is not None:
                    self.grid.removeWidget(old)
                    old.hide()
                    old.deleteLater()
                self._add_card(new_p, n)
            self._shown = (dates.today(), projects)
            return
        self._shown = (dates.today(), projects) if projects else None
        while self.grid.count():
            old = self.grid.takeAt(0).widget()
            old.hide()                      # v0.67.11: until it is deleted it would still be painted
            old.deleteLater()
        self.cards = {}
        if not projects:
            text = {"archiv": tr("Keine archivierten Projekte.")}.get(
                self.filter, tr("Noch keine Projekte. Leg mit „+ Neues Projekt“ das erste an."))
            self.grid.addWidget(label(text, "dim"), 0, 0, 1, COLUMNS)
        for n, p in enumerate(projects):
            self._add_card(p, n)

    def _add_card(self, p, n):
        card = ProjectCard(p)
        card.open_requested.connect(self.open_item)
        card.menu_requested.connect(self._open_menu)
        self.grid.addWidget(card, n // COLUMNS, n % COLUMNS)
        self.cards[p["id"]] = card

    def _update_count(self):
        n = len(project_store.list_projects(self._db))
        self.info_label.setText(tr("1 aktives Projekt") if n == 1 else tr("{n} aktive Projekte", n=n))

    def _update_info(self):
        """A project changed in the workspace: the count, and the cards if they are on screen."""
        self._update_count()
        if self.stack.currentWidget() is self.overview:
            self._fill_grid()

    def _open_menu(self, project_id, global_pos):
        p = project_store.get_project(project_id, self._db)
        if p is None:
            return
        menu = QMenu(self)
        open_ = menu.addAction(tr("Öffnen"))
        edit = menu.addAction(tr("Bearbeiten …"))
        archive = menu.addAction(tr("Wiederherstellen") if p["archived"] else tr("Archivieren"))
        menu.addSeparator()
        delete = menu.addAction(tr("Löschen …"))
        chosen = menu.exec(global_pos)
        if chosen is open_:
            self.open_item(project_id)
        elif chosen is edit:
            if ProjectDialog(project_id, self._db, self).exec():
                self.refresh()
        elif chosen is archive:
            project_store.archive_project(project_id, not p["archived"], self._db)
            self.refresh()
        elif chosen is delete:
            self.workspace.load(project_id)
            self.workspace.ask_delete()
            self.show_overview()
            self.refresh()
