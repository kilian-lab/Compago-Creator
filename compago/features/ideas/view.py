"""Ideen feature: general ideas and video ideas in one place.

Ideas live in the pipeline's table (content_items): a video idea is also the first column of
the YouTube-Pipeline, a general idea only shows here. Each has a category, priority, text and
tags, can be linked to anything, and can become a project or a task.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPlainTextEdit)

from ...core.task_views import priority_mark
from ...storage import content_store as store
from ...storage import link_store, tag_store
from ...storage.entities import IDEA
from ...ui.widgets.common import Card, FeaturePage, button, label
from ...ui.widgets.forms import FormDialog, priority_combo
from ...ui.widgets.linking import open_links
from compago.i18n import tr

STATES = [("offen", tr("Offen")), ("archiv", tr("Umgesetzt / Archiv"))]
SORTS = [("neu", tr("Neueste")), ("prioritaet", tr("Priorität")), ("name", tr("Name"))]


class IdeaDialog(FormDialog):
    def __init__(self, idea_id=None, db_path=None, parent=None):
        super().__init__(tr("Idee bearbeiten") if idea_id else tr("Neue Idee"), parent)
        self._db, self._id = db_path, idea_id
        i = store.get_item(idea_id, db_path) if idea_id else {
            "title": "", "description": "", "category": "", "priority": 0, "kind": "allgemein"}
        self.title = self.add_row(tr("IDEE"), QLineEdit(i["title"]))
        self.text = QPlainTextEdit(i["description"])
        self.text.setFixedHeight(110)
        self.add_row(tr("BESCHREIBUNG"), self.text)
        self.category = self.add_row(tr("KATEGORIE"), QLineEdit(i["category"]))
        self.priority = self.add_row(tr("PRIORITÄT"), priority_combo(i["priority"]))
        self.kind = QComboBox()
        self.kind.addItem(tr("Allgemein"), "allgemein")
        self.kind.addItem(tr("Video (auch in der YouTube-Pipeline)"), "video")
        self.kind.setCurrentIndex(self.kind.findData(i["kind"]))
        self.add_row(tr("ART"), self.kind)
        tags = ", ".join(tag_store.tags_for(IDEA, idea_id, db_path)) if idea_id else ""
        self.tags = self.add_row(tr("TAGS (mit Komma getrennt)"), QLineEdit(tags))
        self.finish()
        self.saved_id = None

    def save(self):
        if not self.title.text().strip():
            return None
        data = {"title": self.title.text(), "description": self.text.toPlainText().strip(),
                "category": self.category.text(), "priority": self.priority.currentData(),
                "kind": self.kind.currentData()}
        if self._id:
            store.update_item(self._id, self._db, **data)
            self.saved_id = self._id
        else:
            self.saved_id = store.add_idea(self._db, **data)
        tag_store.set_tags(IDEA, self.saved_id, self.tags.text(), self._db)
        return self.saved_id

    def accept(self):
        if self.save() is None:
            QMessageBox.warning(self, tr("Idee"), tr("Bitte einen Titel eingeben."))
            return
        super().accept()


class IdeasView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("Ideen"), tr("Alles, was dir einfällt. Aus einer Idee wird mit einem Rechtsklick eine "
                                  "Aufgabe oder ein Projekt."))
        self._db = db_path
        card = Card(tr("Ideen"))
        card.setMaximumWidth(900)
        new = button(tr("+ Mit Details"), "ghostButton", opens_window=True)
        new.clicked.connect(lambda: self.edit(None))
        card.header.addWidget(new)
        self.input = QLineEdit()
        self.input.setObjectName("inlineEdit")
        self.input.setPlaceholderText(tr("Neue Idee … (Enter)"))
        self.input.returnPressed.connect(self._submit)
        card.body.addWidget(self.input)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("inlineEdit")
        self.search.setPlaceholderText(tr("Suchen …"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self._fill())
        tools.addWidget(self.search, 1)
        self.category = QComboBox()
        self.category.currentIndexChanged.connect(lambda _: self._fill())
        self.sort = QComboBox()
        self.state = QComboBox()
        for box, rows in ((self.sort, SORTS), (self.state, STATES)):
            for key, text in rows:
                box.addItem(text, key)
            box.currentIndexChanged.connect(lambda _: self._fill())
        for box in (self.category, self.sort, self.state):
            tools.addWidget(box)
        card.body.addLayout(tools)
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.setWordWrap(True)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._open_menu)
        self.list.itemDoubleClicked.connect(lambda item: self.edit(item.data(Qt.UserRole)))
        card.body.addWidget(self.list, 1)
        from ...ui import symbols
        symbols.empty_state(self.list, "lightbulb", tr("Noch keine Ideen"),
                            tr("Schreib oben einfach los – Enter speichert die Idee"))
        self.empty = label("", "dim")
        card.body.addWidget(self.empty)
        row = QHBoxLayout()
        row.addWidget(card, 3)
        row.addStretch(1)
        self.body.addLayout(row, 1)
        self.refresh()

    # --- actions
    def add(self, title):
        if not title.strip():
            return None
        new_id = store.add_idea(self._db, title=title)
        self.refresh()
        return new_id

    def _submit(self):
        self.add(self.input.text())
        self.input.clear()

    def edit(self, idea_id=None):
        if IdeaDialog(idea_id, self._db, self).exec():
            self.refresh()

    def convert(self, idea_id, kind, show=True):
        """'task' or 'project'; the idea stays, archived and linked to what it became."""
        new_id = store.convert_idea(idea_id, kind, self._db)
        self.refresh()
        if show and new_id:
            self.open_requested.emit(kind, new_id)
        return new_id

    def set_archived(self, idea_id, archived):
        store.update_item(idea_id, self._db, archived=archived)
        self.refresh()

    def delete(self, idea_id):
        store.delete_item(idea_id, self._db)
        self.refresh()

    # --- view
    def refresh(self):
        current = self.category.currentData()
        self.category.blockSignals(True)
        self.category.clear()
        self.category.addItem(tr("Alle Kategorien"), None)
        for c in store.idea_categories(self._db):
            self.category.addItem(c, c)
        self.category.setCurrentIndex(max(0, self.category.findData(current)))
        self.category.blockSignals(False)
        self._fill()

    def ids(self):
        return [self.list.item(i).data(Qt.UserRole) for i in range(self.list.count())]

    def _fill(self):
        ideas = store.list_ideas(self._db, archived=self.state.currentData() == "archiv")
        words = self.search.text().lower().split()
        tags = tag_store.tags_by_item(IDEA, self._db)
        category, sort = self.category.currentData(), self.sort.currentData()
        shown = []
        for i in ideas:
            hay = " ".join([i["title"], i["description"], i["category"], *tags.get(i["id"], ())]).lower()
            if (category is None or i["category"] == category) and all(w in hay for w in words):
                shown.append(i)
        if sort == "prioritaet":
            shown.sort(key=lambda i: (-i["priority"], -i["id"]))
        elif sort == "name":
            shown.sort(key=lambda i: i["title"].lower())
        self.list.clear()
        for i in shown:
            meta = [m for m in (tr("Video · ") + i["stage"] if i["kind"] == "video" else "", i["category"],
                                " ".join("#" + t for t in tags.get(i["id"], ()))) if m]
            linked = [x["title"] for x in link_store.connected(IDEA, i["id"], self._db)]
            if linked:
                meta.append("↔ " + ", ".join(linked)[:80])
            mark = priority_mark(i["priority"])
            item = QListWidgetItem(i["title"] + (f"   {mark}" if mark else "")
                                   + ("\n" + "  ·  ".join(meta) if meta else ""))
            item.setData(Qt.UserRole, i["id"])
            item.setToolTip(i["description"] or tr("Doppelklick: bearbeiten · Rechtsklick: mehr"))
            self.list.addItem(item)
        self.info_label.setText(tr("1 Idee") if len(ideas) == 1 else tr("{n} Ideen", n=len(ideas)))
        self.empty.setText("" if shown else tr("Hier ist noch keine Idee."))
        self.empty.setVisible(False)                 # v0.65.3: the empty state in the list says it

    def open_item(self, idea_id):
        i = store.get_item(idea_id, self._db)
        if i is None:
            return
        self.search.clear()
        self.category.setCurrentIndex(0)
        self.state.setCurrentIndex(self.state.findData("archiv" if i["archived"] else "offen"))
        if idea_id in self.ids():
            self.list.setCurrentRow(self.ids().index(idea_id))

    def _open_menu(self, pos):
        item = self.list.itemAt(pos)
        if item is None:
            return
        idea_id = item.data(Qt.UserRole)
        idea = store.get_item(idea_id, self._db)
        menu = QMenu(self)
        edit = menu.addAction(tr("Bearbeiten …"))
        task, project = menu.addAction(tr("In Aufgabe umwandeln")), menu.addAction(tr("In Projekt umwandeln"))
        links = menu.addAction(tr("Verknüpfungen …"))
        archive = menu.addAction(tr("Wieder öffnen") if idea["archived"] else tr("Archivieren"))
        menu.addSeparator()
        delete = menu.addAction(tr("Löschen …"))
        chosen = menu.exec(self.list.viewport().mapToGlobal(pos))
        if chosen is edit:
            self.edit(idea_id)
        elif chosen is task:
            self.convert(idea_id, "task")
        elif chosen is project:
            self.convert(idea_id, "project")
        elif chosen is links:
            open_links(self, IDEA, idea_id, self._db, self.open_requested)
            self.refresh()
        elif chosen is archive:
            self.set_archived(idea_id, not idea["archived"])
        elif chosen is delete:
            if QMessageBox.question(self, tr("Löschen"), tr("„{name}“ wirklich löschen?", name=idea["title"])) == QMessageBox.Yes:
                self.delete(idea_id)
