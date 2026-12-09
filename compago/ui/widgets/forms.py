"""Small form pieces shared by the task, project and list dialogs."""

from datetime import date

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                               QHBoxLayout, QLabel, QVBoxLayout, QWidget)

from ...storage import project_store
from .. import motion
from .common import label
from compago.i18n import tr

PRIORITIES = [(0, tr("Keine")), (1, tr("Niedrig  !")), (2, tr("Mittel  !!")), (3, tr("Hoch  !!!"))]


class DateField(QWidget):
    """A date that may be empty: a checkbox switches the date on or off."""

    def __init__(self, text=tr("Datum"), value=None, parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.enabled = QCheckBox(text)
        self.edit = QDateEdit()
        self.edit.setCalendarPopup(True)
        self.edit.setDisplayFormat("dd.MM.yyyy")
        self.enabled.toggled.connect(self.edit.setEnabled)
        row.addWidget(self.enabled)
        row.addWidget(self.edit, 1)
        self.set_value(value)

    def set_value(self, value):
        self.enabled.setChecked(bool(value))
        self.edit.setEnabled(bool(value))
        d = date.fromisoformat(value) if value else date.today()
        self.edit.setDate(QDate(d.year, d.month, d.day))

    def value(self):
        """'YYYY-MM-DD' or None."""
        if not self.enabled.isChecked():
            return None
        return self.edit.date().toString("yyyy-MM-dd")


def priority_combo(value=0):
    combo = QComboBox()
    for number, text in PRIORITIES:
        combo.addItem(text, number)
    combo.setCurrentIndex(max(0, combo.findData(int(value or 0))))
    return combo


def project_combo(db_path=None, value=None, empty_text=tr("Kein Projekt")):
    """Active projects (plus the current one even if archived)."""
    combo = QComboBox()
    combo.addItem(empty_text, None)
    projects = project_store.list_projects(db_path)
    if value and not any(p["id"] == value for p in projects):
        current = project_store.get_project(value, db_path)
        if current:
            projects.append(current)
    for p in projects:
        combo.addItem(p["name"], p["id"])
    combo.setCurrentIndex(max(0, combo.findData(value)))
    return combo


class FormDialog(QDialog):
    """Dialog frame: rows of (LABEL, widget), then Speichern / Abbrechen."""

    def __init__(self, title, parent=None, width=480):
        super().__init__(parent)
        self.setObjectName("formDialog")
        self.setWindowTitle(title)
        self.setMinimumWidth(width)
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(22, 20, 22, 20)
        self.layout_.setSpacing(8)

    def showEvent(self, event):
        super().showEvent(event)
        # 07.12.2026: long wrapped texts lost their last line (the height was measured before the
        # real font and width were known) – measure again now and let the dialog grow
        grew = False
        for text in self.findChildren(QLabel):
            if text.wordWrap() and text.isVisible():
                need = text.heightForWidth(text.width())
                if need > text.height():
                    text.setMinimumHeight(need)
                    grew = True
        if grew:
            self.adjustSize()
        from .. import live
        live.attach_all(self)                       # magnetic buttons in dialogs too
        if motion.enabled():                        # dialogs fade in
            self.setWindowOpacity(0.0)
            motion.animate(self, "fade", 0.0, 1.0, motion.SMALL_MS, self.setWindowOpacity)

    def add_row(self, text, widget):
        if text:
            self.layout_.addWidget(label(text, "sectionLabel"))
        self.layout_.addWidget(widget)
        return widget

    def finish(self, ok_text=tr("Speichern")):
        self.layout_.addSpacing(8)
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(ok_text)
        buttons.button(QDialogButtonBox.Cancel).setText(tr("Abbrechen"))
        buttons.button(QDialogButtonBox.Cancel).setObjectName("ghostButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        self.layout_.addWidget(buttons, alignment=Qt.AlignRight)
        self.buttons = buttons
