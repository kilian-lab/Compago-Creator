"""Dialogs every module shares: pick an item to link, see an item's links, see its history."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem)

from ...storage import (activity_store, content_store, event_store, file_store, link_store, project_store,
                        task_store)
from ...storage.entities import LABEL
from .common import button, label
from .forms import FormDialog
from compago.i18n import tr

ACTION = {"created": tr("angelegt"), "updated": tr("geändert"), "done": tr("erledigt"), "reopened": tr("wieder geöffnet"),
          "deleted": tr("gelöscht"), "archived": tr("archiviert"), "restored": tr("wiederhergestellt"),
          "focus_started": tr("Fokus gestartet"), "milestone": tr("Meilenstein erreicht"), "achieved": tr("erreicht")}
MAX_SHOWN = 300


def _named(rows, key):
    return [(r[key], r["id"]) for r in rows]


SOURCES = {        # type: db_path -> [(title, id)]
    "task": lambda db: _named(task_store.list_tasks(db), "text"),
    "project": lambda db: _named(project_store.list_projects(db), "name"),
    "idea": lambda db: _named(content_store.list_ideas(db), "title"),
    "event": lambda db: _named(event_store.list_events(db), "title"),
    "file": lambda db: _named(file_store.list_files(db, limit=100000), "name"),
}


class LinkPicker(FormDialog):
    """Choose one item of any module. `chosen()` is (type, id) or None."""

    def __init__(self, db_path=None, parent=None, types=tuple(SOURCES), exclude=None, title=tr("Verknüpfen")):
        super().__init__(title, parent, width=440)
        self._db, self._exclude = db_path, exclude
        self.kind = QComboBox()
        for t in types:
            self.kind.addItem(LABEL[t], t)
        self.kind.currentIndexChanged.connect(lambda _: self._load())
        self.add_row(tr("WAS"), self.kind)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Suchen …"))
        self.search.textChanged.connect(lambda _: self._fill())
        self.add_row("", self.search)
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.setMinimumHeight(260)
        self.list.itemDoubleClicked.connect(lambda _: self.accept())
        self.add_row("", self.list)
        self.file_button = button(tr("Datei vom PC wählen …"), "ghostButton")
        self.file_button.clicked.connect(lambda: self.pick_file())
        self.add_row("", self.file_button)
        self.finish(tr("Verknüpfen"))
        self._load()

    def _load(self):
        self.file_button.setVisible(self.kind.currentData() == "file")
        self._items = SOURCES[self.kind.currentData()](self._db)
        self._fill()

    def _fill(self):
        words = self.search.text().lower().split()
        self.list.clear()
        for title, item_id in self._items:
            if (self.kind.currentData(), item_id) == self._exclude or not all(w in title.lower() for w in words):
                continue
            item = QListWidgetItem(title)
            item.setData(Qt.UserRole, item_id)
            self.list.addItem(item)
            if self.list.count() >= MAX_SHOWN:
                break
        if self.list.count():
            self.list.setCurrentRow(0)

    def pick_file(self, path=None):
        path = path or QFileDialog.getOpenFileName(self, tr("Datei anhängen"))[0]
        if path and Path(path).is_file():
            file_id = file_store.add_file(path, self._db)
            self._load()
            for row in range(self.list.count()):
                if self.list.item(row).data(Qt.UserRole) == file_id:
                    self.list.setCurrentRow(row)

    def chosen(self):
        item = self.list.currentItem()
        return (self.kind.currentData(), item.data(Qt.UserRole)) if item else None

    def accept(self):
        if self.chosen():
            super().accept()


class LinksDialog(FormDialog):
    """Everything an item is linked with; add and remove links, double-click opens."""
    open_requested = Signal(str, int)

    def __init__(self, item_type, item_id, db_path=None, parent=None):
        super().__init__(tr("Verknüpfungen"), parent, width=460)
        self._db, self.me = db_path, (item_type, item_id)
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.setMinimumHeight(220)
        self.list.itemDoubleClicked.connect(self._open)
        self.add_row("", self.list)
        line = QHBoxLayout()
        add = button(tr("+ Verknüpfen"), "ghostButton", opens_window=True)
        add.clicked.connect(lambda: self.add())
        attach = button(tr("Datei anhängen …"), "ghostButton")
        attach.clicked.connect(lambda: self.add(types=("file",)))
        remove = button(tr("Lösen"), "ghostButton", tr("Nur die Verknüpfung, nicht das Element"))
        remove.clicked.connect(self.remove)
        for b in (add, attach, remove):
            line.addWidget(b)
        line.addStretch()
        self.layout_.addLayout(line)
        self.refresh()

    def refresh(self):
        self.list.clear()
        self.entries = link_store.connected(*self.me, self._db)
        for e in self.entries:
            written = tr("  ·  im Text verlinkt") if e["kind"] == "wikilink" else ""
            self.list.addItem(f"{LABEL[e['type']]}: {e['title']}{written}")
        if not self.entries:
            self.list.addItem(tr("Noch nichts verknüpft."))
            self.list.item(0).setFlags(Qt.NoItemFlags)

    def add(self, target=None, types=tuple(SOURCES)):
        if target is None:
            picker = LinkPicker(self._db, self, types, self.me)
            if not picker.exec():
                return
            target = picker.chosen()
        link_store.add_link(*self.me, *target, db_path=self._db)
        self.refresh()

    def remove(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.entries):
            e = self.entries[row]
            if e["kind"] == "manual":              # links written in a note's text live in the text
                link_store.remove_link(*self.me, e["type"], e["id"], db_path=self._db)
                link_store.remove_link(e["type"], e["id"], *self.me, db_path=self._db)
                self.refresh()

    def _open(self, item):
        row = self.list.row(item)
        if 0 <= row < len(self.entries):
            self.open_requested.emit(self.entries[row]["type"], self.entries[row]["id"])
            self.accept()


class HistoryDialog(FormDialog):
    """What happened to one item (activity log)."""

    def __init__(self, item_type, item_id, db_path=None, parent=None):
        super().__init__(tr("Verlauf"), parent, width=460)
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.setMinimumHeight(260)
        self.list.setWordWrap(True)
        self.add_row("", self.list)
        rows = activity_store.recent(200, item_type, item_id, db_path)
        for a in rows:
            detail = f"\n{a['detail']}" if a["detail"] else ""
            self.list.addItem(f"{activity_store.local_time(a['at'])}   {ACTION.get(a['action'], a['action'])}{detail}")
        if not rows:
            self.add_row("", label(tr("Noch kein Eintrag."), "dim"))


def open_links(parent, item_type, item_id, db_path, open_signal=None):
    """Show LinksDialog; `open_signal` is the page's open_requested."""
    dialog = LinksDialog(item_type, item_id, db_path, parent)
    if open_signal is not None:
        dialog.open_requested.connect(open_signal.emit)
    dialog.exec()
