"""Create or edit a project: name, status, priority, deadline, category, look, description."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QComboBox, QFileDialog, QHBoxLayout, QLineEdit, QMessageBox,
                               QPlainTextEdit, QWidget)

from ...storage import project_store
from ...ui.widgets.common import button
from ...ui.widgets.forms import DateField, FormDialog, priority_combo
from compago.i18n import tr


class ProjectDialog(FormDialog):
    def __init__(self, project_id=None, db_path=None, parent=None):
        super().__init__(tr("Projekt bearbeiten") if project_id else tr("Neues Projekt"), parent)
        self._db, self._id = db_path, project_id
        p = project_store.get_project(project_id, db_path) if project_id else None
        p = p or {"name": "", "status": "aktiv", "priority": 0, "deadline": None, "description": "",
                  "category": "", "icon": "", "cover": "", "color": None}
        self.name = self.add_row(tr("NAME"), QLineEdit(p["name"]))
        self.name.setPlaceholderText(tr("z. B. Solar Motor Miniatur"))
        self.status = QComboBox()
        for key in project_store.STATUSES:
            self.status.addItem(tr(project_store.STATUS_LABEL[key]), key)
        self.status.setCurrentIndex(self.status.findData(p["status"]))
        self.add_row(tr("STATUS"), self.status)
        self.priority = self.add_row(tr("PRIORITÄT"), priority_combo(p["priority"]))
        self.deadline = self.add_row(tr("DEADLINE"), DateField(tr("Deadline"), p["deadline"]))
        self.category = QLineEdit(p["category"])
        self.category.setPlaceholderText(tr("z. B. Technik, Schule, Video"))
        self.add_row(tr("KATEGORIE"), self.category)
        self.color, self.cover = p["color"], p["cover"]
        look = QWidget()
        line = QHBoxLayout(look)
        line.setContentsMargins(0, 0, 0, 0)
        self.icon = QLineEdit(p["icon"])
        self.icon.setMaxLength(4)
        self.icon.setFixedWidth(70)
        self.icon.setPlaceholderText(tr("Symbol"))
        self.icon.setToolTip(tr("Ein Emoji (Windows-Taste + Punkt) oder 1–2 Buchstaben"))
        line.addWidget(self.icon)
        self.color_button = button("", "ghostButton", tr("Farbe des Projekts"))
        self.color_button.clicked.connect(self.pick_color)
        self.cover_button = button("", "ghostButton", tr("Titelbild (die Datei bleibt, wo sie ist)"))
        self.cover_button.clicked.connect(self.pick_cover)
        for b in (self.color_button, self.cover_button):
            line.addWidget(b)
        line.addStretch()
        self.add_row(tr("AUSSEHEN"), look)
        self._show_look()
        self.description = QPlainTextEdit(p["description"])
        self.description.setPlaceholderText(tr("Worum geht es? Was ist das Ziel?"))
        self.description.setFixedHeight(100)
        self.add_row(tr("BESCHREIBUNG"), self.description)
        self.finish(tr("Speichern") if project_id else tr("Anlegen"))
        self.saved_id = None

    def _show_look(self):
        self.color_button.setText(tr("Farbe {color}", color=self.color) if self.color else tr("Farbe …"))
        self.cover_button.setText(tr("Titelbild entfernen") if self.cover else tr("Titelbild …"))

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.color or "#B7BCEB"), self, tr("Projektfarbe"))
        if color.isValid():
            self.color = color.name().upper()
            self._show_look()

    def pick_cover(self):
        if self.cover:
            self.cover = ""
        else:
            self.cover, _ = QFileDialog.getOpenFileName(self, tr("Titelbild"), "",
                                                        tr("Bilder (*.png *.jpg *.jpeg *.webp *.bmp)"))
        self._show_look()

    def save(self):
        name = self.name.text().strip()
        if not name:
            return None
        data = {"category": self.category.text().strip(), "icon": self.icon.text().strip(),
                "cover": self.cover, "color": self.color, "status": self.status.currentData(), "priority": self.priority.currentData(),
                "deadline": self.deadline.value(),
                "description": self.description.toPlainText().strip()}
        if self._id:
            project_store.update_project(self._id, self._db, name=name, **data)
            self.saved_id = self._id
        else:
            self.saved_id = project_store.add_project(name, self._db, **data)
        return self.saved_id

    def accept(self):
        if self.save() is None:
            QMessageBox.warning(self, tr("Projekt"), tr("Bitte einen Namen für das Projekt eingeben."))
            return
        super().accept()
