"""Kalender feature: Monat, Woche, Tag. Shows appointments plus task and project deadlines.

- ◀ Heute ▶ moves through time; Monat/Woche/Tag switches the view.
- Double-click a day: new appointment on that day. "+ Termin" adds one for the shown day.
- Click an entry: appointment → edit, task → Aufgaben, deadline → project.
- Drag an appointment or a task onto another day (month/week view) to move it.
"""

from datetime import date

from PySide6.QtCore import QMimeData, QTime, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QScrollArea, QSizePolicy, QStackedWidget, QTimeEdit, QVBoxLayout, QWidget)

from ...core import calendar as cal
from ...storage import event_store, project_store, task_store
from ...ui.glass import GlassFrame
from ...ui.widgets.common import FeaturePage, button, label
from ...ui.widgets.forms import DateField, FormDialog, project_combo
from compago.i18n import tr

VIEWS = [("month", tr("Monat")), ("week", tr("Woche")), ("day", tr("Tag"))]
REMINDERS = [(None, tr("Keine Erinnerung")), (0, tr("Zum Start")), (10, tr("10 Min. vorher")),
             (30, tr("30 Min. vorher")), (60, tr("1 Std. vorher")), (1440, tr("1 Tag vorher"))]
MIME = "application/x-compago-entry"
MAX_IN_CELL = 3


class EventDialog(FormDialog):
    def __init__(self, event=None, db_path=None, parent=None, day=None):
        super().__init__(tr("Termin bearbeiten") if event else tr("Neuer Termin"), parent)
        self._db = db_path
        self.event = event
        e = event or {"title": "", "start_date": (day or date.today()).isoformat(), "start_time": None,
                      "end_time": None, "recurrence": "none", "recur_until": None,
                      "reminder_minutes": None, "project_id": None, "description": ""}
        self.title = self.add_row(tr("TITEL"), QLineEdit(e["title"]))
        self.title.setPlaceholderText(tr("z. B. Dreh Folge 3"))
        self.day = self.add_row(tr("DATUM"), DateField(tr("Am"), e["start_date"]))
        self.day.enabled.setChecked(True)
        self.day.enabled.hide()
        times = QHBoxLayout()
        self.all_day = QCheckBox(tr("Ganztägig"))
        self.start = QTimeEdit()
        self.end = QTimeEdit()
        for w, value in ((self.start, e["start_time"] or "09:00"), (self.end, e["end_time"] or "10:00")):
            w.setDisplayFormat("HH:mm")
            w.setTime(QTime.fromString(value, "HH:mm"))
        self.all_day.toggled.connect(lambda on: (self.start.setDisabled(on), self.end.setDisabled(on)))
        self.all_day.setChecked(e["start_time"] is None and event is not None)
        times.addWidget(self.all_day)
        times.addWidget(label("von", "muted"))
        times.addWidget(self.start)
        times.addWidget(label(tr("bis"), "muted"))
        times.addWidget(self.end)
        holder = QWidget()
        holder.setLayout(times)
        self.add_row(tr("ZEIT"), holder)
        self.repeat = QComboBox()
        for key, text in cal.REPEATS:
            self.repeat.addItem(text, key)
        self.repeat.setCurrentIndex(self.repeat.findData(e["recurrence"]))
        self.add_row(tr("WIEDERHOLEN"), self.repeat)
        self.until = self.add_row(tr("WIEDERHOLEN BIS"), DateField(tr("Bis"), e["recur_until"]))
        self.reminder = QComboBox()
        for minutes, text in REMINDERS:
            self.reminder.addItem(text, minutes)
        self.reminder.setCurrentIndex(max(0, self.reminder.findData(e["reminder_minutes"])))
        self.add_row(tr("ERINNERUNG"), self.reminder)
        self.project = self.add_row(tr("PROJEKT"), project_combo(db_path, e["project_id"]))
        self.description = QPlainTextEdit(e["description"])
        self.description.setFixedHeight(70)
        self.add_row(tr("NOTIZ"), self.description)
        self.finish()
        if event:
            delete = button(tr("Löschen"), "ghostButton")
            delete.clicked.connect(self._delete)
            self.buttons.addButton(delete, self.buttons.ButtonRole.DestructiveRole)
        self.saved_id = None

    def values(self):
        timed = not self.all_day.isChecked()
        return {"title": self.title.text(), "start_date": self.day.value(),
                "start_time": self.start.time().toString("HH:mm") if timed else None,
                "end_time": self.end.time().toString("HH:mm") if timed else None,
                "recurrence": self.repeat.currentData(), "recur_until": self.until.value(),
                "reminder_minutes": self.reminder.currentData(), "project_id": self.project.currentData(),
                "description": self.description.toPlainText().strip()}

    def save(self):
        data = self.values()
        if self.event:
            event_store.update_event(self.event["id"], self._db, **data)
            self.saved_id = self.event["id"]
        else:
            title, day = data.pop("title"), data.pop("start_date")
            self.saved_id = event_store.add_event(title, day, self._db, **data)
        return self.saved_id

    def accept(self):
        try:
            self.save()
        except ValueError as error:
            text = {"An event needs a title": tr("Bitte einen Titel eingeben."),
                    "end_time is before start_time": tr("Das Ende liegt vor dem Start.")}.get(str(error), str(error))
            QMessageBox.warning(self, tr("Termin"), text)
            return
        super().accept()

    def _delete(self):
        if QMessageBox.question(self, tr("Termin löschen"), tr("„{name}“ löschen?", name=self.event["title"])
                                + (tr(" (alle Wiederholungen)") if self.event["recurrence"] != "none" else "")) \
                == QMessageBox.Yes:
            event_store.delete_event(self.event["id"], self._db)
            self.done(2)


class EntryLabel(QLabel):
    """One entry in a cell; click opens it, drag moves it (events and tasks)."""

    def __init__(self, entry, view):
        super().__init__(cal.label(entry))
        self.entry, self.view = entry, view
        self.setObjectName("calEntry")
        self.setProperty("kind", entry["kind"])
        self.setProperty("done", entry["done"])
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(cal.label(entry) + (tr("\nZiehen: auf einen anderen Tag verschieben")
                                            if entry["kind"] in ("event", "task") else ""))
        self._press = None
        # narrow windows: the cell decides the width, a long entry ends in "…" (full text in the tooltip)
        self._full = cal.label(entry)
        self.setMinimumWidth(1)
        self.setSizePolicy(QSizePolicy.Ignored, self.sizePolicy().verticalPolicy())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        room = self.contentsRect().width()
        shown = self.fontMetrics().elidedText(self._full, Qt.ElideRight, room) if room > 0 else self._full
        if shown != self.text():
            self.setText(shown)

    def mousePressEvent(self, event):
        self._press = event.position().toPoint()

    def mouseMoveEvent(self, event):
        if self._press is None or self.entry["kind"] not in ("event", "task"):
            return
        if (event.position().toPoint() - self._press).manhattanLength() < 8:
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MIME, f"{self.entry['kind']}:{self.entry['id']}".encode())
        drag.setMimeData(mime)
        drag.setPixmap(self.grab())
        self._press = None
        drag.exec(Qt.MoveAction)

    def mouseReleaseEvent(self, event):
        if self._press is not None:
            self.view.open_entry(self.entry)
        self._press = None


class DayCell(QFrame):
    def __init__(self, day, view, in_month=True, tall=False):
        super().__init__()
        self.day, self.view = day, view
        self.setObjectName("dayCell")
        self.setProperty("today", day == date.today())
        self.setProperty("other", not in_month)
        self.setAcceptDrops(True)
        col = QVBoxLayout(self)
        col.setContentsMargins(8, 6, 8, 6)
        col.setSpacing(2)
        head = label(f"{cal.WEEKDAYS[day.weekday()][:2]} {day.day}." if tall else str(day.day), "dayNumber")
        if day == date.today() and not tall:          # v0.65.3: today's number in a red circle, like Apple
            head.setProperty("today", True)
            head.setFixedSize(24, 24)
            head.setAlignment(Qt.AlignCenter)
        col.addWidget(head)
        entries = view.entries.get(day, [])
        limit = len(entries) if tall else MAX_IN_CELL
        for entry in entries[:limit]:
            col.addWidget(EntryLabel(entry, view))
        if len(entries) > limit:
            more = label(tr("+ {n} weitere", n=len(entries) - limit), "dim")
            col.addWidget(more)
        col.addStretch()
        self.setToolTip(tr("Doppelklick: neuer Termin"))

    def mouseDoubleClickEvent(self, event):
        self.view.new_event(self.day)

    def mousePressEvent(self, event):
        self.view.select(self.day)          # "+ Termin" and "Tag" then use this day

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):
        kind, item_id = bytes(event.mimeData().data(MIME)).decode().split(":")
        self.view.move_entry(kind, int(item_id), self.day)
        event.acceptProposedAction()


class CalendarView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("Kalender"), tr("Termine und alle Deadlines aus Aufgaben und Projekten an einem "
                                     "Ort. Doppelklick auf einen Tag: neuer Termin. Ziehen verschiebt."))
        self._db = db_path
        self.view = "month"
        self.current = date.today()
        self.entries = {}
        self.cells = {}

        bar = QHBoxLayout()
        prev = button("◀", "iconButton", tr("Zurück"))
        today = button(tr("Heute"), "ghostButton")
        nxt = button("▶", "iconButton", tr("Weiter"))
        for b in (prev, nxt):
            b.setFixedSize(28, 28)
        prev.clicked.connect(lambda: self.go_to(cal.shift(self.view, self.current, -1)))
        nxt.clicked.connect(lambda: self.go_to(cal.shift(self.view, self.current, 1)))
        today.clicked.connect(lambda: self.go_to(date.today()))
        for w in (prev, today, nxt):
            bar.addWidget(w)
        self.period = label("", "bigName")
        bar.addSpacing(12)
        bar.addWidget(self.period)
        bar.addStretch()
        self.show_done = QCheckBox(tr("Erledigte Aufgaben"))
        self.show_done.toggled.connect(lambda _: self.refresh())
        bar.addWidget(self.show_done)
        group = QButtonGroup(self)
        self.view_buttons = {}
        for key, text in VIEWS:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(70)
            chip.clicked.connect(lambda checked=False, k=key: self.go_to(self.current, k))
            group.addButton(chip)
            bar.addWidget(chip)
            self.view_buttons[key] = chip
        add = button(tr("+ Termin"), "ghostButton", opens_window=True)
        add.clicked.connect(lambda: self.new_event(self.current))
        bar.addWidget(add)
        self.body.addLayout(bar)

        self.surface = GlassFrame()
        self.surface.setObjectName("glassCard")
        self.surface_layout = QVBoxLayout(self.surface)
        self.surface_layout.setContentsMargins(12, 12, 12, 12)
        self.content = None
        self.body.addWidget(self.surface, 1)
        self.view_buttons["month"].setChecked(True)
        self.refresh()

    # --- public ----------------------------------------------------------------------
    def go_to(self, day, view=None):
        self.current = day
        if view:
            self.view = view
            self.view_buttons[view].setChecked(True)
        self.refresh()

    def select(self, day):
        old = self.cells.get(self.current)
        self.current = day
        for cell in (old, self.cells.get(day)):
            if cell is not None:
                cell.setProperty("selected", cell.day == day)
                cell.style().unpolish(cell)
                cell.style().polish(cell)

    def open_item(self, event_id):
        event = event_store.get_event(event_id, self._db)
        if event:
            self.go_to(date.fromisoformat(event["start_date"]), "day")

    def range(self):
        if self.view == "month":
            grid = cal.month_grid(self.current.year, self.current.month)
            return grid[0][0], grid[-1][-1]
        if self.view == "week":
            days = cal.week_days(self.current)
            return days[0], days[-1]
        return self.current, self.current

    def refresh(self):
        start, end = self.range()
        events = event_store.list_events(self._db, start.isoformat(), end.isoformat())
        self.entries = cal.entries(start, end, events, task_store.list_tasks(self._db),
                                   project_store.list_projects(self._db), self.show_done.isChecked())
        self.period.setText(cal.title_for(self.view, self.current))
        n = sum(1 for day in self.entries.values() for e in day if e["kind"] == "event")
        self.info_label.setText(tr("{n} Termine im Zeitraum", n=n) if n != 1 else tr("1 Termin im Zeitraum"))
        self._rebuild()

    def new_event(self, day):
        dialog = EventDialog(None, self._db, self, day=day)
        if dialog.exec():
            self.refresh()
        return dialog.saved_id

    def open_entry(self, entry):
        if entry["kind"] == "event":
            if EventDialog(event_store.get_event(entry["id"], self._db), self._db, self).exec():
                pass
            self.refresh()
        else:
            self.open_requested.emit(entry["kind"], entry["id"])

    def move_entry(self, kind, item_id, day):
        """Drop target: events change their (first) date, tasks their due date."""
        if kind == "event":
            event_store.move_event(item_id, day.isoformat(), self._db)
        elif kind == "task":
            task_store.update_task(item_id, self._db, due_date=day.isoformat())
        self.refresh()

    # --- internals ---------------------------------------------------------------------
    def _rebuild(self):
        if self.content is not None:
            self.content.deleteLater()
        self.cells = {}
        self.content = QWidget()
        if self.view == "month":
            grid = QGridLayout(self.content)
            grid.setSpacing(6)
            grid.setContentsMargins(0, 0, 0, 0)
            for i, name in enumerate(cal.WEEKDAYS):
                grid.addWidget(label(name[:2], "sectionLabel"), 0, i, Qt.AlignCenter)
            for w, week in enumerate(cal.month_grid(self.current.year, self.current.month)):
                for i, day in enumerate(week):
                    cell = DayCell(day, self, in_month=day.month == self.current.month)
                    grid.addWidget(cell, w + 1, i)
                    self.cells[day] = cell
            for r in range(1, 7):
                grid.setRowStretch(r, 1)
            for c in range(7):
                grid.setColumnStretch(c, 1)
            self.surface_layout.addWidget(self.content)
            return
        row = QHBoxLayout(self.content)
        row.setSpacing(6)
        row.setContentsMargins(0, 0, 0, 0)
        days = cal.week_days(self.current) if self.view == "week" else [self.current]
        for day in days:
            cell = DayCell(day, self, tall=True)
            row.addWidget(cell, 1)
            self.cells[day] = cell
        if self.view == "day" and not self.entries.get(self.current):
            self.cells[self.current].layout().insertWidget(
                1, label(tr("Nichts geplant. Doppelklick oder „+ Termin“."), "dim"))
        scroll = QScrollArea()
        scroll.setObjectName("plain")
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.content)
        self.content = scroll
        self.surface_layout.addWidget(scroll)
