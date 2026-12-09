"""Kanban board for tasks: Offen, In Arbeit, Erledigt. Drag a card into another column."""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QListWidget, QListWidgetItem,
                               QVBoxLayout, QWidget)

from ...core import dates, task_views
from ...ui.widgets.common import label
from compago.i18n import tr

MAX_CARDS = 200                       # per column; the header says how many there really are


class Column(QListWidget):
    dropped = Signal(int, str)        # task id, column key

    def __init__(self, key):
        super().__init__()
        self.key = key
        self.setObjectName("itemList")
        self.setWordWrap(True)
        self.setSpacing(2)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setContextMenuPolicy(Qt.CustomContextMenu)

    def dropEvent(self, event):
        source = event.source()
        if not isinstance(source, Column) or source.currentItem() is None:
            event.ignore()
            return
        task_id = source.currentItem().data(Qt.UserRole)
        # Copy, not Move: otherwise Qt would also remove rows itself. The refresh redraws all.
        event.setDropAction(Qt.CopyAction)
        event.accept()
        if source is not self and task_id is not None:
            QTimer.singleShot(0, lambda: self.dropped.emit(task_id, self.key))


class Board(QWidget):
    moved = Signal(int, str)
    edit_requested = Signal(int)
    menu_requested = Signal(int, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.columns, self.headers = {}, {}
        for key, text in task_views.COLUMNS:
            col = QVBoxLayout()
            self.headers[key] = label(text, "sectionLabel")
            col.addWidget(self.headers[key])
            column = Column(key)
            column.dropped.connect(self.moved)
            column.itemDoubleClicked.connect(lambda item: self.edit_requested.emit(item.data(Qt.UserRole)))
            column.customContextMenuRequested.connect(lambda pos, c=column: self._menu(c, pos))
            col.addWidget(column, 1)
            row.addLayout(col, 1)
            self.columns[key] = column

    def ids(self, key):
        c = self.columns[key]
        return [c.item(i).data(Qt.UserRole) for i in range(c.count())]

    def show_tasks(self, tasks):
        for key, text in task_views.COLUMNS:
            column = self.columns[key]
            column.clear()
            mine = [t for t in tasks if task_views.column(t) == key]
            hidden = tr(" · {n} gezeigt", n=MAX_CARDS) if len(mine) > MAX_CARDS else ""
            self.headers[key].setText(f"{text}  ·  {len(mine)}{hidden}")
            for t in mine[:MAX_CARDS]:
                item = QListWidgetItem(self._text(t))
                item.setData(Qt.UserRole, t["id"])
                item.setToolTip(tr("Ziehen: verschieben · Doppelklick: bearbeiten · Rechtsklick: mehr"))
                column.addItem(item)

    @staticmethod
    def _text(t):
        meta = []
        if t.get("parent_text"):
            meta.append("↳ " + t["parent_text"][:30])
        if t.get("waiting_for") and not t["done"]:
            meta.append(tr("wartet"))
        if t.get("due_date"):
            meta.append((tr("Überfällig ") if task_views.is_overdue(t) else tr("Fällig ")) + dates.short(t["due_date"]))
        if t.get("sub_total"):
            meta.append(f"{t['sub_done']}/{t['sub_total']}")
        if t.get("recurrence", "none") != "none":
            meta.append("↻")
        mark = task_views.priority_mark(t.get("priority"))
        head = f"{t['text']}  {mark}" if mark else t["text"]
        return head + ("\n" + " · ".join(meta) if meta else "")

    def _menu(self, column, pos):
        item = column.itemAt(pos)
        if item is not None:
            self.menu_requested.emit(item.data(Qt.UserRole), column.viewport().mapToGlobal(pos))
