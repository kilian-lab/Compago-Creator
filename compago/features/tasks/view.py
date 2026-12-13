"""Aufgaben feature (list or Kanban board): quick add with Enter, tick to finish, views, search, sort, edit dialog.

Views: Alle, Heute, Überfällig, Erledigt, Nach Priorität, Pro Projekt (core/task_views.py).
Double-click a task to edit it. Right-click it for Bearbeiten, Duplizieren, Projekt
öffnen and Löschen.
"""

from PySide6.QtWidgets import (QButtonGroup, QComboBox, QHBoxLayout, QInputDialog, QLineEdit, QMenu,
                               QMessageBox, QScrollArea)

from ...core import task_views
from ...core.dates import today
from ...storage import dependency_store, task_store
from ...ui.widgets.common import Card, FeaturePage, button, clear_list, label, scroll_list
from ...ui.widgets.forms import project_combo
from ...ui.widgets.task_row import TaskRow
from ...core import project_plan
from ...storage.entities import TASK
from ...ui import motion
from ...ui.widgets.linking import HistoryDialog, open_links
from ..projects.timeline import Timeline
from .board import Board
from .dialog import TaskDialog
from compago.i18n import tr

MIN_WIDTH, MAX_WIDTH = 360, 860          # 360: still fits a window snapped to a third
PLAN_ROWS = 200     # rows in the timeline
PAGE = 50           # rows built at once (a row costs ~1 ms); "Weitere anzeigen" adds more
EMPTY = {
    "alle": tr("Keine Aufgaben. Schreib oben eine hinein."),
    "heute": tr("Für heute steht nichts an."),
    "ueberfaellig": tr("Nichts überfällig."),
    "erledigt": tr("Noch nichts erledigt."),
    "prioritaet": tr("Keine offenen Aufgaben mit Priorität."),
    "projekt": tr("Keine Aufgaben in diesem Projekt."),
}


class TasksCard(Card):
    def __init__(self, db_path=None, page=None):
        super().__init__(tr("Aufgaben"))
        self._db_path = db_path
        self._page = page
        self.view = "alle"
        self.highlight_id = None
        self.limit = PAGE
        self.open_label = label("", "dim")
        self.header.addWidget(self.open_label)

        # --- views as chips
        chips = QHBoxLayout()
        chips.setSpacing(6)
        self.view_buttons = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        for key, text in task_views.VIEWS:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(len(text) * 8 + 24)
            chip.clicked.connect(lambda checked=False, k=key: self.set_view(k))
            group.addButton(chip)
            chips.addWidget(chip)
            self.view_buttons[key] = chip
        chips.addStretch()
        self.board_button = button(tr("Board"), "chip", tr("Als Kanban-Board zeigen (Karten ziehen)"))
        self.board_button.setCheckable(True)
        self.board_button.setMinimumWidth(72)
        self.board_button.toggled.connect(self._toggle_board)
        chips.addWidget(self.board_button)
        self.plan_button = button(tr("Zeitplan"), "chip", tr("Aufgaben mit Datum als Balken"))
        self.plan_button.setCheckable(True)
        self.plan_button.setMinimumWidth(84)
        self.plan_button.toggled.connect(self._toggle_plan)
        chips.addWidget(self.plan_button)
        self.view_buttons["alle"].setChecked(True)
        self.body.addLayout(chips)

        # --- search, project (only for "Pro Projekt"), sort
        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.search = QLineEdit()
        self.search.setObjectName("inlineEdit")
        self.search.setPlaceholderText(tr("Suchen …"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self._reset_limit())
        tools.addWidget(self.search, 1)
        self.project_filter = project_combo(db_path, empty_text=tr("Alle Projekte"))
        self.project_filter.currentIndexChanged.connect(lambda _: self.refresh())
        self.project_filter.hide()
        tools.addWidget(self.project_filter)
        self.sort = QComboBox()
        for key, text in task_views.SORTS:
            self.sort.addItem(text, key)
        self.sort.currentIndexChanged.connect(lambda _: self.refresh())
        tools.addWidget(self.sort)
        self.body.addLayout(tools)

        self.input = QLineEdit()
        self.input.setObjectName("inlineEdit")
        self.input.setPlaceholderText(tr("Neue Aufgabe … (Enter)"))
        self.input.returnPressed.connect(self._submit)
        self.body.addWidget(self.input)

        self.scroll, self.list_layout = scroll_list()
        self.body.addWidget(self.scroll, 1)
        self.board = Board()
        self.board.moved.connect(self.move_task)
        self.board.edit_requested.connect(self.edit)
        self.board.menu_requested.connect(self._open_menu)
        self.board.hide()
        self.body.addWidget(self.board, 1)
        self.timeline = Timeline()
        self.timeline.open_task.connect(self.edit)
        self.plan_scroll = QScrollArea()
        self.plan_scroll.setObjectName("plain")
        self.plan_scroll.setWidgetResizable(True)
        self.plan_scroll.setWidget(self.timeline)
        self.plan_scroll.hide()
        self.body.addWidget(self.plan_scroll, 1)
        self.checkboxes = {}        # task id -> QCheckBox (shown tasks)
        self.rows = {}              # task id -> TaskRow
        self.refresh()

    # --- public actions -------------------------------------------------------
    def add_task(self, text):
        text = text.strip()
        if not text:
            return None
        fields = {}
        if self.view == "projekt" and self.project_filter.currentData():
            fields["project_id"] = self.project_filter.currentData()
        if self.view == "heute":
            fields["due_date"] = today()          # otherwise it would vanish from "Heute"
        task_id = task_store.add_task(text, self._db_path, **fields)
        self.refresh()
        return task_id

    def set_done(self, task_id, done):
        task_store.set_done(task_id, done, self._db_path)
        self.refresh()

    def delete(self, task_id):
        task_store.delete_task(task_id, self._db_path)
        self.refresh()

    def duplicate(self, task_id):
        new_id = task_store.duplicate_task(task_id, self._db_path)
        self.refresh()
        return new_id

    def move_task(self, task_id, column):
        task_store.set_stage(task_id, column, self._db_path)
        self.refresh()

    def add_subtask(self, parent_id, text=None):
        if text is None:
            text, ok = QInputDialog.getText(self, tr("Teilaufgabe"), tr("Was gehört dazu?"))
            if not ok:
                return None
        if not text.strip():
            return None
        new_id = task_store.add_task(text, self._db_path, parent_id=parent_id)
        self.refresh()
        return new_id

    def add_dependency(self, task_id, depends_on=None):
        """`task_id` waits for another open task (asks which one)."""
        if depends_on is None:
            others = [t for t in task_store.list_tasks(self._db_path) if not t["done"] and t["id"] != task_id]
            if not others:
                QMessageBox.information(self, tr("Wartet auf"), tr("Es gibt keine andere offene Aufgabe."))
                return False
            names = [f"{t['text']}  (#{t['id']})" for t in others]
            name, ok = QInputDialog.getItem(self, tr("Wartet auf"), tr("Erst muss fertig sein:"), names, 0, False)
            if not ok:
                return False
            depends_on = others[names.index(name)]["id"]
        try:
            dependency_store.add("task", task_id, depends_on, self._db_path)
        except ValueError as error:
            QMessageBox.information(self, tr("Wartet auf"), str(error))
            return False
        self.refresh()
        return True

    def _toggle_board(self, on):
        if on:
            self.plan_button.setChecked(False)
        self._arrange()

    def _toggle_plan(self, on):
        if on:
            self.board_button.setChecked(False)
        self._arrange()

    def _arrange(self):
        board, plan = self.board_button.isChecked(), self.plan_button.isChecked()
        self.board.setVisible(board)
        self.plan_scroll.setVisible(plan)
        self.scroll.setVisible(not board and not plan)
        self.refresh()
        motion.reveal(self.board if board else self.plan_scroll if plan else self.scroll)

    def _reset_limit(self):
        self.limit = PAGE
        self.refresh()

    def show_more(self):
        self.limit += PAGE
        self.refresh()

    def set_view(self, key):
        self.view = key
        self.limit = PAGE
        self.view_buttons[key].setChecked(True)
        self.project_filter.setVisible(key == "projekt")
        index = self.sort.findData(task_views.default_sort(key))
        self.sort.blockSignals(True)
        self.sort.setCurrentIndex(max(index, 0))
        self.sort.blockSignals(False)
        self.refresh()

    def visible_ids(self):
        return list(self.rows)

    def edit(self, task_id=None):
        dialog = TaskDialog(task_id, self._db_path, self)
        if dialog.exec():
            self.refresh()

    def refresh(self):
        self._reload_projects()
        clear_list(self.list_layout)
        self.checkboxes, self.rows = {}, {}
        tasks = task_store.list_tasks(self._db_path)
        open_count = sum(not t["done"] for t in tasks)
        overdue = sum(task_views.is_overdue(t) for t in tasks)
        self.open_label.setText(tr("{n} offen", n=open_count) + (tr(" · {n} überfällig", n=overdue) if overdue else ""))
        shown = task_views.filter_tasks(tasks, self.view, self.search.text(),
                                        self.project_filter.currentData())
        shown = task_views.sort_tasks(shown, self.sort.currentData() or "standard")
        self.total_shown = len(shown)
        self.more_button = None
        if self.board_button.isChecked():
            self.board.show_tasks(shown)
            return
        if self.plan_button.isChecked():
            rows = [t for t in shown if t["due_date"] or t["start_date"]][:PLAN_ROWS]
            self.timeline.set_plan(project_plan.timeline(rows), dependency_store.edges(TASK, self._db_path))
            return
        shown = task_views.nest(shown)
        if not shown:
            text = tr("Nichts gefunden.") if self.search.text().strip() else EMPTY[self.view]
            self.list_layout.insertWidget(0, label(text, "dim"))
        if self.highlight_id is not None:              # a task opened from elsewhere must be visible
            index = next((i for i, t in enumerate(shown) if t["id"] == self.highlight_id), -1)
            self.limit = max(self.limit, index + 1)
        for task in shown[:self.limit]:
            row = TaskRow(task)
            row.toggled.connect(self.set_done)
            row.edit_requested.connect(self.edit)
            row.menu_requested.connect(self._open_menu)
            if task["id"] == self.highlight_id:
                row.setProperty("selected", True)
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
            self.checkboxes[task["id"]] = row.checkbox
            self.rows[task["id"]] = row
        rest = len(shown) - self.limit
        if rest > 0:
            self.more_button = button(tr("Weitere {n} anzeigen ({rest} noch nicht gezeigt)", n=min(rest, PAGE), rest=rest), "ghostButton")
            self.more_button.clicked.connect(self.show_more)
            self.list_layout.insertWidget(self.list_layout.count() - 1, self.more_button)

    def show_task(self, task_id):
        """Reset filters so the task is visible, and highlight it."""
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.highlight_id = task_id
        self.board_button.setChecked(False)
        self.plan_button.setChecked(False)
        self.set_view("alle")
        if task_id in self.rows:
            self.scroll.ensureWidgetVisible(self.rows[task_id])

    # --- internals -------------------------------------------------------------
    def _reload_projects(self):
        current = self.project_filter.currentData()
        fresh = project_combo(self._db_path, current, empty_text=tr("Alle Projekte"))
        self.project_filter.blockSignals(True)
        self.project_filter.clear()
        for i in range(fresh.count()):
            self.project_filter.addItem(fresh.itemText(i), fresh.itemData(i))
        self.project_filter.setCurrentIndex(max(0, self.project_filter.findData(current)))
        self.project_filter.blockSignals(False)
        fresh.deleteLater()

    def _submit(self):
        self.add_task(self.input.text())
        self.input.clear()

    def _open_menu(self, task_id, global_pos):
        task = task_store.get_task(task_id, self._db_path)
        if task is None:
            return
        menu = QMenu(self)
        edit = menu.addAction(tr("Bearbeiten …"))
        toggle = menu.addAction(tr("Wieder öffnen") if task["done"] else tr("Erledigt"))
        sub = menu.addAction(tr("Teilaufgabe hinzufügen …")) if not task["parent_id"] else None
        moves = {}
        for key, text in task_views.COLUMNS:               # works without dragging, too
            if key != task_views.column(task) and key != "erledigt":
                moves[key] = menu.addAction(tr("Nach „{name}“", name=tr(text)))
        links = menu.addAction(tr("Verknüpfungen und Dateien …"))
        history = menu.addAction(tr("Verlauf …"))
        waits = menu.addAction(tr("Wartet auf …"))
        free = {}
        for w in dependency_store.waits_for("task", task_id, self._db_path):
            free[w["id"]] = menu.addAction(tr("Nicht mehr warten auf „{name}“", name=w["title"][:40]))
        dup = menu.addAction(tr("Duplizieren"))
        project = menu.addAction(tr("Projekt öffnen: {name}", name=task["project_name"])) if task["project_id"] else None
        menu.addSeparator()
        delete = menu.addAction(tr("Löschen"))
        chosen = menu.exec(global_pos)
        if chosen is edit:
            self.edit(task_id)
        elif chosen is toggle:
            self.set_done(task_id, not task["done"])
        elif sub is not None and chosen is sub:
            self.add_subtask(task_id)
        elif any(chosen is action for action in moves.values()):
            self.move_task(task_id, next(k for k, action in moves.items() if action is chosen))
        elif chosen is links:
            open_links(self, TASK, task_id, self._db_path, self._page.open_requested if self._page else None)
        elif chosen is history:
            HistoryDialog(TASK, task_id, self._db_path, self).exec()
        elif chosen is waits:
            self.add_dependency(task_id)
        elif any(chosen is action for action in free.values()):
            dependency_store.remove("task", task_id, next(k for k, a in free.items() if a is chosen), self._db_path)
            self.refresh()
        elif chosen is dup:
            self.duplicate(task_id)
        elif project is not None and chosen is project and self._page is not None:
            self._page.open_requested.emit("project", task["project_id"])
        elif chosen is delete:
            answer = QMessageBox.question(self, tr("Löschen"), tr("„{name}“ wirklich löschen?", name=task["text"])
                                          + ("\n" + tr("{n} Teilaufgaben werden mitgelöscht.", n=task["sub_total"])
                                             if task["sub_total"] else ""))
            if answer == QMessageBox.Yes:
                self.delete(task_id)


class TasksView(FeaturePage):
    """The Aufgaben page: the tasks card, kept to a readable width."""

    def __init__(self, db_path=None):
        super().__init__(tr("Aufgaben"), tr("Enter zum Hinzufügen, Haken wenn erledigt, Doppelklick "
                                     "zum Bearbeiten (Priorität, Datum, Projekt)."))
        self.card = TasksCard(db_path, page=self)
        self.card.setMinimumWidth(MIN_WIDTH)
        self.card.setMaximumWidth(MAX_WIDTH)
        new = button(tr("+ Mit Details"), "ghostButton")
        new.clicked.connect(lambda: self.card.edit(None))
        self.card.header.addWidget(new)
        row = QHBoxLayout()                 # card on the left, empty space on the right
        row.addWidget(self.card, 3)
        row.addStretch(1)
        self.body.addLayout(row, 1)

    def refresh(self):
        self.card.refresh()          # the card's own header shows "n offen"

    def open_item(self, item_id):
        self.card.show_task(item_id)
