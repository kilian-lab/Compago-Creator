"""Edit (or create) one task: text, description, priority, start/due date, project, tags."""

from datetime import datetime, timedelta

from PySide6.QtCore import QDate, QDateTime, QTime
from PySide6.QtWidgets import QCheckBox, QComboBox, QDateTimeEdit, QLineEdit, QMessageBox, QPlainTextEdit

from ...core.calendar import REPEATS
from ...storage import tag_store, task_store
from ...storage.entities import TASK
from ...ui.widgets.forms import DateField, FormDialog, priority_combo, project_combo
from compago.i18n import tr


class TaskDialog(FormDialog):
    def __init__(self, task_id=None, db_path=None, parent=None, project_id=None):
        """task_id=None creates a new task (optionally inside `project_id`)."""
        super().__init__(tr("Aufgabe bearbeiten") if task_id else tr("Neue Aufgabe"), parent)
        self._db, self._id = db_path, task_id
        task = task_store.get_task(task_id, db_path) if task_id else None
        task = task or {"text": "", "description": "", "priority": 0, "due_date": None,
                        "start_date": None, "project_id": project_id, "recurrence": "none",
                        "parent_id": None, "category": "", "remind_at": None}
        self.text = self.add_row(tr("AUFGABE"), QLineEdit(task["text"]))
        self.description = QPlainTextEdit(task["description"] or "")
        self.description.setPlaceholderText(tr("Details, Schritte, Links …"))
        self.description.setFixedHeight(90)
        self.add_row(tr("BESCHREIBUNG"), self.description)
        self.priority = self.add_row(tr("PRIORITÄT"), priority_combo(task["priority"]))
        self.start = self.add_row(tr("START"), DateField(tr("Startdatum"), task["start_date"]))
        self.due = self.add_row(tr("FÄLLIG"), DateField(tr("Fällig am"), task["due_date"]))
        self.remind = QCheckBox(tr("Erinnern am"))
        self.remind_at = QDateTimeEdit()
        self.remind_at.setCalendarPopup(True)
        self.remind_at.setDisplayFormat("dd.MM.yyyy HH:mm")
        when = datetime.fromisoformat(task["remind_at"]) if task["remind_at"] else \
            (datetime.now() + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        self.remind_at.setDateTime(QDateTime(QDate(when.year, when.month, when.day), QTime(when.hour, when.minute)))
        self.remind.setChecked(bool(task["remind_at"]))
        self.remind_at.setEnabled(bool(task["remind_at"]))
        self.remind.toggled.connect(self.remind_at.setEnabled)
        self.add_row(tr("ERINNERUNG"), self.remind)
        self.add_row("", self.remind_at)
        self.category = self.add_row(tr("KATEGORIE"), QLineEdit(task["category"]))
        self.project = self.add_row(tr("PROJEKT"), project_combo(db_path, task["project_id"]))
        self.repeat = QComboBox()
        for key, text in REPEATS:
            self.repeat.addItem(text, key)
        self.repeat.setCurrentIndex(max(0, self.repeat.findData(task["recurrence"])))
        self.repeat.setToolTip(tr("Beim Abhaken entsteht die nächste Aufgabe mit dem nächsten Datum."))
        if task["parent_id"]:                       # subtasks follow their parent
            self.project.setEnabled(False)
        else:
            self.add_row(tr("WIEDERHOLEN"), self.repeat)
        tags = ", ".join(tag_store.tags_for(TASK, task_id, db_path)) if task_id else ""
        self.tags = QLineEdit(tags)
        self.tags.setPlaceholderText(tr("z. B. video, schnitt"))
        self.add_row(tr("TAGS (mit Komma getrennt)"), self.tags)
        self.finish()
        self.saved_id = None

    def values(self):
        return {"text": self.text.text(), "description": self.description.toPlainText().strip(),
                "priority": self.priority.currentData(), "start_date": self.start.value(),
                "due_date": self.due.value(), "project_id": self.project.currentData(),
                "recurrence": self.repeat.currentData(), "category": self.category.text(),
                "remind_at": self.remind_at.dateTime().toString("yyyy-MM-ddTHH:mm")
                if self.remind.isChecked() else None}

    def save(self):
        """Write to the database. Returns the task id, or None if the text is empty."""
        data = self.values()
        if not data["text"].strip():
            return None
        if self._id:
            task_store.update_task(self._id, self._db, **data)
            task_id = self._id
        else:
            text = data.pop("text")
            task_id = task_store.add_task(text, self._db, **data)
        tag_store.set_tags(TASK, task_id, self.tags.text(), self._db)
        self.saved_id = task_id
        return task_id

    def accept(self):
        if self.save() is None:
            QMessageBox.warning(self, tr("Aufgabe"), tr("Bitte einen Text für die Aufgabe eingeben."))
            return
        super().accept()
