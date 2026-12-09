"""Dialog: apply, save, import and export workspace templates."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QInputDialog, QListWidget, QListWidgetItem, QMessageBox,
                               QTextBrowser)

from ...storage import project_store
from ...storage import template_store as store
from ...ui.widgets.common import button
from ...ui.widgets.forms import FormDialog
from compago.i18n import tr


def describe(t):
    lines = []
    for p in t["projects"]:
        lines.append(tr("Projekt: {name}", name=p["name"]))
        lines += [f"    – {x}" for x in p["tasks"]] + [f"    ◆ {x}" for x in p["milestones"]]
    lines += [tr("Liste: {name}", name=x["name"]) + (tr(" ({n} Einträge)", n=len(x["items"])) if x["items"] else "")
                  for x in t["lists"]]
    lines += [tr("Notiz: {title}", title=x["title"]) for x in t["notes"]]
    return "\n".join(lines) or tr("Diese Vorlage ist leer.")


class TemplatesDialog(FormDialog):
    def __init__(self, db_path=None, parent=None, project_id=None):
        super().__init__(tr("Vorlagen"), parent, width=720)
        self._db, self.project_id, self.made = db_path, project_id, None
        row = QHBoxLayout()
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.setFixedWidth(230)
        self.list.currentItemChanged.connect(lambda *_: self._show())
        self.view = QTextBrowser()
        self.view.setObjectName("notePreview")
        self.view.setMinimumHeight(340)
        row.addWidget(self.list)
        row.addWidget(self.view, 1)
        self.layout_.addLayout(row)
        tools = QHBoxLayout()
        self.buttons_ = {}
        for key, text, slot in (("apply", tr("Anlegen"), self.apply), ("save", tr("Projekt als Vorlage …"), self.save_project),
                                ("import", tr("Importieren …"), self.import_file), ("export", tr("Exportieren …"), self.export_file),
                                ("delete", tr("Löschen"), self.delete)):
            b = button(text, "ghostButton")
            b.clicked.connect(lambda checked=False, f=slot: f())
            tools.addWidget(b)
            self.buttons_[key] = b
        tools.addStretch()
        self.layout_.addLayout(tools)
        self.refresh()

    def refresh(self, select=None):
        self.templates = store.all_templates(self._db)
        self.list.clear()
        for name in self.templates:
            item = QListWidgetItem(name + ("" if name in store.BUILTIN else tr("  (eigene)")))
            item.setData(Qt.UserRole, name)
            self.list.addItem(item)
            if name == select:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0:
            self.list.setCurrentRow(0)

    def current(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def _show(self):
        name = self.current()
        if name:
            self.view.setPlainText(describe(self.templates[name]))
            self.buttons_["delete"].setEnabled(name not in store.BUILTIN)

    def apply(self):
        self.made = store.apply(self.templates[self.current()], self._db)
        self.accept()

    def save_project(self, project_id=None, name=None):
        project_id = project_id or self.project_id
        if project_id is None:
            projects = project_store.list_projects(self._db)
            if not projects:
                QMessageBox.information(self, tr("Vorlage"), tr("Es gibt noch kein Projekt."))
                return None
            names = [f"{p['name']}  (#{p['id']})" for p in projects]
            choice, ok = QInputDialog.getItem(self, tr("Vorlage"), tr("Aus welchem Projekt?"), names, 0, False)
            if not ok:
                return None
            project_id = projects[names.index(choice)]["id"]
        if name is None:
            name, ok = QInputDialog.getText(self, tr("Vorlage"), tr("Name der Vorlage:"))
            if not ok:
                return None
        try:
            name = store.save(name, store.from_project(project_id, self._db), self._db)
        except ValueError as error:
            QMessageBox.information(self, tr("Vorlage"), str(error))
            return None
        self.refresh(name)
        return name

    def import_file(self, path=None):
        path = path or QFileDialog.getOpenFileName(self, tr("Vorlage importieren"), "", "JSON (*.json)")[0]
        if not path:
            return None
        try:
            with open(path, encoding="utf-8") as f:
                name = store.import_json(f.read(), self._db)
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, tr("Importieren"), tr("Konnte nicht importiert werden: {error}", error=error))
            return None
        self.refresh(name)
        return name

    def export_file(self, path=None):
        name = self.current()
        path = path or QFileDialog.getSaveFileName(self, tr("Vorlage exportieren"), f"{name}.json", "JSON (*.json)")[0]
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(store.export_json(name, self.templates[name]))
        return path

    def delete(self):
        if store.delete(self.current(), self._db):
            self.refresh()
