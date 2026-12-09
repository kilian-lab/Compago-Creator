"""One task as a glass row: checkbox, text, and a meta line (priority, due date, project).

Used by the Aufgaben page and the project workspace, so tasks look the same everywhere.
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QVBoxLayout

from ...core import dates
from ...core.calendar import REPEATS
from ...core.task_views import is_overdue, priority_mark
from .common import ElidedLabel, label
from compago.i18n import tr


class TaskRow(QFrame):
    toggled = Signal(int, bool)           # task id, done
    edit_requested = Signal(int)
    menu_requested = Signal(int, object)  # task id, global position

    def __init__(self, task, show_project=True, parent=None):
        super().__init__(parent)
        self.setObjectName("itemRow")
        self.task = task
        row = QHBoxLayout(self)
        row.setContentsMargins(44 if task.get("indent") else 12, 8, 12, 8)
        row.setSpacing(10)

        self.checkbox = QCheckBox()
        self.checkbox.setChecked(task["done"])
        self.checkbox.setCursor(Qt.PointingHandCursor)
        self.checkbox.setToolTip(tr("Erledigt") if not task["done"] else tr("Wieder öffnen"))
        # `clicked` only fires for user clicks, not for setChecked above
        self.checkbox.clicked.connect(lambda checked: self.toggled.emit(task["id"], checked))
        row.addWidget(self.checkbox, alignment=Qt.AlignTop)

        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = ElidedLabel(task["text"], "rowTitle")
        self.title.setProperty("done", task["done"])
        font = self.title.font()
        font.setStrikeOut(task["done"])
        self.title.setFont(font)
        text.addWidget(self.title)

        meta = []
        if task.get("due_date"):
            meta.append((tr("Fällig ") + dates.short(task["due_date"]),
                         "rowWarn" if is_overdue(task) else "rowMeta"))
        if task.get("category"):
            meta.append((task["category"], "rowMeta"))
        if task.get("remind_at") and not task["done"]:
            when = f"{task['remind_at'][8:10]}.{task['remind_at'][5:7]}. {task['remind_at'][11:]}"
            meta.append((tr("Erinnerung {when}", when=when), "rowMeta"))
        if task.get("parent_text") and not task.get("indent"):
            meta.append((f"↳ {task['parent_text'][:40]}", "rowMeta"))
        if task.get("sub_total"):
            meta.append((tr("{done}/{total} Teilaufgaben", done=task["sub_done"], total=task["sub_total"]), "rowMeta"))
        if task.get("waiting_for") and not task["done"]:
            meta.append((tr("Wartet auf: ") + task["waiting_for"][:50], "rowWarn"))
        if task.get("recurrence", "none") != "none":
            meta.append(("↻ " + dict(REPEATS)[task["recurrence"]], "rowMeta"))
        if show_project and task.get("project_name"):
            meta.append((task["project_name"], "rowMeta"))
        if task.get("description"):
            meta.append((tr("Notiz"), "rowMeta"))
        if meta:
            line = QHBoxLayout()
            line.setSpacing(12)
            for t, name in meta:
                line.addWidget(label(t, name))
            line.addStretch()
            text.addLayout(line)
        row.addLayout(text, 1)

        mark = priority_mark(task.get("priority"))
        if mark and not task["done"]:
            prio = label(mark, "priority")
            prio.setToolTip(tr("Priorität {n} von 3", n=task["priority"]))
            row.addWidget(prio, alignment=Qt.AlignTop)

        self.setToolTip(tr("Doppelklick: bearbeiten · Rechtsklick: mehr"))
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(
            lambda pos: self.menu_requested.emit(task["id"], self.mapToGlobal(pos)))

    def mouseDoubleClickEvent(self, event):
        self.edit_requested.emit(self.task["id"])
