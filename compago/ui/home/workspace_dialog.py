"""Small editor for one workspace: name, items (app / folder / URL), its project, time tracking,
focus session and minimum free space."""

import os
import sys
from pathlib import Path
from urllib.parse import urlparse

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFileDialog, QHBoxLayout, QInputDialog, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QSpinBox, QVBoxLayout)

from ...core.launch import normalize_url
from ...storage import workspace_store
from ...system.monitor import system_drive
from ..widgets.common import button, label
from ..widgets.forms import project_combo
from compago.i18n import tr

KIND_LABEL = {"app": tr("App"), "folder": tr("Ordner"), "url": tr("Link")}


class WorkspaceDialog(QDialog):
    def __init__(self, workspace_id, db_path=None, parent=None):
        super().__init__(parent)
        self.setObjectName("workspaceDialog")
        self.setWindowTitle(tr("Workspace bearbeiten"))
        self.setMinimumWidth(520)
        self._id = workspace_id
        self._db = db_path
        self.deleted = False
        ws = workspace_store.get_workspace(workspace_id, db_path)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(10)

        layout.addWidget(label(tr("NAME"), "sectionLabel"))
        self.name_edit = QLineEdit(ws["name"])
        layout.addWidget(self.name_edit)

        layout.addSpacing(6)
        layout.addWidget(label(tr("WAS GESTARTET WIRD"), "sectionLabel"))
        self.items = QListWidget()
        self.items.setObjectName("itemList")
        self.items.setMinimumHeight(150)
        layout.addWidget(self.items)

        row = QHBoxLayout()
        for text, slot in ((tr("+ App"), self._add_app), (tr("+ Ordner"), self._add_folder),
                           (tr("+ Link"), self._add_url)):
            b = button(text, "ghostButton")
            b.clicked.connect(slot)
            row.addWidget(b)
        row.addStretch()
        self.remove_button = button(tr("Entfernen"), "ghostButton")
        self.remove_button.clicked.connect(self._remove_selected)
        row.addWidget(self.remove_button)
        layout.addLayout(row)

        layout.addSpacing(6)
        layout.addWidget(label(tr("VERBUNDEN MIT"), "sectionLabel"))
        self.project = project_combo(db_path, ws.get("project_id"))
        layout.addWidget(self.project)
        self.track_time = QCheckBox(tr("Zeit erfassen, solange der Workspace läuft"))
        self.track_time.setChecked(bool(ws.get("track_time", 1)))
        layout.addWidget(self.track_time)
        focus_row = QHBoxLayout()
        focus_row.addWidget(label(tr("Fokus-Session beim Start"), "muted"))
        self.focus_minutes = QSpinBox()
        self.focus_minutes.setRange(0, 240)
        self.focus_minutes.setSingleStep(5)
        self.focus_minutes.setSuffix(" min")
        self.focus_minutes.setSpecialValueText("aus")   # 0 = no focus session
        self.focus_minutes.setValue(int(ws.get("focus_minutes") or 0))
        self.focus_minutes.setFixedWidth(120)
        focus_row.addStretch()
        focus_row.addWidget(self.focus_minutes)
        layout.addLayout(focus_row)

        layout.addSpacing(6)
        layout.addWidget(label(tr("MINDESTENS FREI AUF {drive} (GB)", drive=system_drive()[:2]), "sectionLabel"))
        self.min_free = QSpinBox()
        self.min_free.setRange(0, 20000)
        self.min_free.setSpecialValueText("aus")       # 0 = no check
        self.min_free.setValue(int(ws["min_free_gb"] or 0))
        self.min_free.setFixedWidth(120)
        layout.addWidget(self.min_free)

        layout.addSpacing(10)
        bottom = QHBoxLayout()
        delete = button(tr("Workspace löschen"), "textButton")
        delete.clicked.connect(self._delete)
        bottom.addWidget(delete)
        bottom.addStretch()
        done = button(tr("Fertig"), "wsStart")
        done.setProperty("running", True)              # white primary look
        done.setFixedSize(120, 36)
        done.clicked.connect(self.accept)
        bottom.addWidget(done)
        layout.addLayout(bottom)

        self.finished.connect(self._save)
        self._reload_items()

    # --- items (saved immediately) ---------------------------------------------
    def add_item(self, kind, name, path):
        workspace_store.add_item(self._id, kind, name, path, self._db)
        self._reload_items()

    def _reload_items(self):
        self.items.clear()
        for item in workspace_store.get_workspace(self._id, self._db)["items"]:
            entry = QListWidgetItem(f"{KIND_LABEL[item['kind']]}  ·  {item['name']}")
            entry.setToolTip(item["path"])
            entry.setData(Qt.UserRole, item["id"])
            self.items.addItem(entry)
        if not self.items.count():
            hint = QListWidgetItem(tr("Noch leer – füge unten Apps, Ordner oder Links hinzu."))
            hint.setFlags(Qt.NoItemFlags)
            self.items.addItem(hint)

    def _add_app(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Programm wählen"), "", tr("Programme (*.exe *.lnk);;Alle Dateien (*)") if sys.platform == "win32" else "")
        if path:
            self.add_item("app", Path(path).stem, os.path.normpath(path))

    def _add_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Ordner wählen"))
        if path:
            path = os.path.normpath(path)
            self.add_item("folder", Path(path).name or path, path)

    def _add_url(self):
        text, ok = QInputDialog.getText(self, tr("Link hinzufügen"), tr("Adresse (z. B. studio.youtube.com):"))
        url = normalize_url(text) if ok else ""
        if url:
            self.add_item("url", urlparse(url).netloc or url, url)

    def _remove_selected(self):
        entry = self.items.currentItem()
        if entry and entry.data(Qt.UserRole):
            workspace_store.remove_item(entry.data(Qt.UserRole), self._db)
            self._reload_items()

    # --- name, minimum, delete -----------------------------------------------------
    def _save(self):
        if self.deleted:
            return
        name = self.name_edit.text().strip()
        if name:
            workspace_store.rename_workspace(self._id, name, self._db)
        workspace_store.set_min_free(self._id, self.min_free.value(), self._db)
        workspace_store.set_link(self._id, self.project.currentData(), self.track_time.isChecked(),
                                 self.focus_minutes.value(), self._db)

    def _delete(self):
        name = self.name_edit.text().strip() or tr("diesen Workspace")
        answer = QMessageBox.question(self, tr("Löschen"), tr("„{name}“ mit allen Einträgen löschen?", name=name))
        if answer == QMessageBox.Yes:
            workspace_store.delete_workspace(self._id, self._db)
            self.deleted = True
            self.accept()
