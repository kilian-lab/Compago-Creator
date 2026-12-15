"""Kalender feature: Monat, Woche, Tag. Shows appointments plus task and project deadlines.

- ◀ Heute ▶ moves through time; Monat/Woche/Tag switches the view.
- Double-click a day: new appointment on that day. "+ Termin" adds one for the shown day.
- Click an entry: appointment → edit, task → Aufgaben, deadline → project.
- Drag an appointment or a task onto another day (month/week view) to move it.
"""

from datetime import date

from PySide6.QtCore import QEvent, QMimeData, QRect, QRectF, QSize, QTime, Qt
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetrics, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout,
                               QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit,
                               QScrollArea, QSizePolicy, QTimeEdit, QToolTip, QVBoxLayout, QWidget)

from ...core import calendar as cal
from ...storage import event_store, project_store, task_store
from ...ui import theme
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


def _rgba(text):
    """"rgba(r, g, b, a)" or "#RRGGBB" from the theme as a QColor."""
    text = text.strip()
    if text.startswith("rgba"):
        r, g, b, a = (int(float(v)) for v in text[text.index("(") + 1:text.index(")")].split(","))
        return QColor(r, g, b, a)
    return QColor(text)


_shapes = {}


def _rounded(w, h, dpr, radius, fill, line=None):
    """A rounded rectangle as a picture, shared by every cell of the same size: antialiased
    round corners are the slow part of drawing a cell, and a month has 42 equal ones."""
    key = (w, h, dpr, radius, fill, line.rgba() if line is not None else None)
    pix = _shapes.get(key)
    if pix is None:
        if len(_shapes) > 256:
            _shapes.clear()
        pix = QPixmap(QSize(max(1, round(w * dpr)), max(1, round(h * dpr))))
        pix.setDevicePixelRatio(dpr)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(line, 1) if line is not None else Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, fill) if fill else Qt.NoBrush)
        inset = 0.5 if line is not None else 0.0
        p.drawRoundedRect(QRectF(0, 0, w, h).adjusted(inset, inset, -inset, -inset), radius, radius)
        p.end()
        _shapes[key] = pix
    return pix


class DayCell(QWidget):
    """One day: number, entries and "+ n weitere", all painted in one go.

    v0.67.11: a cell used to be a styled QFrame with a QLabel per entry – 42 frames and up to
    170 labels in the month view. Every drift step of the backdrop repaints the page under it,
    and the style sheet made that the most expensive repaint in the app (21 ms at 1600 × 1000,
    a visible hitch 8 times a second). Painted here it looks the same and costs a fraction.
    Click an entry: open it. Drag it: move it to another day. Double-click: new appointment."""

    PAD_X, PAD_Y, GAP = 9, 7, 2                # the old frame's 1 px border + its 8/6 px margins
    HEAD = 24

    def __init__(self, day, view, in_month=True, tall=False):
        super().__init__()
        self.day, self.view, self.tall = day, view, tall
        self.setObjectName("dayCell")
        self.setProperty("today", day == date.today())
        self.setProperty("other", not in_month)
        self.setProperty("selected", False)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)
        self.empty_text = None                    # day view without entries: a short hint
        self.entries = view.entries.get(day, [])
        self.limit = len(self.entries) if tall else MAX_IN_CELL
        self._hover = None                        # index of the entry under the mouse
        self._press = None                        # (index, point) of a press on an entry
        self._boxes = []                          # (QRect, index) of the entries painted last
        self._fonts()
        self.setMinimumSize(1, 1)
        self.setSizePolicy(QSizePolicy.Ignored if not tall else QSizePolicy.Preferred, QSizePolicy.Preferred)
        self.setToolTip(tr("Doppelklick: neuer Termin"))

    # --- geometry ----------------------------------------------------------------------
    def _fonts(self):
        base = QFont(self.font())
        self.f_entry = QFont(base)
        self.f_entry.setPixelSize(theme.px("subhead"))
        # v0.68: day numbers in the timecode voice (Geist Mono), never bold
        self.f_head = theme.font("subhead", weight_=400, family=theme.MONO)
        self.f_today = theme.font("subhead", weight_=500, family=theme.MONO)
        self.f_more = QFont(base)
        self.f_more.setPixelSize(theme.px("callout"))
        self.row_h = QFontMetrics(self.f_entry).height() + 4          # 2 px padding above and below

    def changeEvent(self, event):
        if event.type() == QEvent.FontChange:
            self._fonts()
            self._picture_key = None
            self.updateGeometry()
        super().changeEvent(event)

    def _head_height(self):
        if self.day == date.today() and not self.tall:
            return self.HEAD
        return QFontMetrics(self.f_head).height()

    def _layout(self):
        """Where everything goes: [(QRect, index or None for "+ n weitere")], head rect."""
        x, w = self.PAD_X, max(1, self.width() - 2 * self.PAD_X)
        y = self.PAD_Y + self._head_height() + self.GAP
        rows = []
        if self.empty_text:
            rows.append((QRect(x, y, w, QFontMetrics(self.f_more).height()), "empty"))
            y += rows[-1][0].height() + self.GAP
        for i in range(min(self.limit, len(self.entries))):
            rows.append((QRect(x, y, w, self.row_h), i))
            y += self.row_h + self.GAP
        if len(self.entries) > self.limit:
            rows.append((QRect(x, y, w, QFontMetrics(self.f_more).height()), "more"))
        return rows

    def sizeHint(self):
        rows = self._layout()
        bottom = rows[-1][0].bottom() + 1 if rows else self.PAD_Y + self._head_height()
        return QSize(120, bottom + self.PAD_Y)

    def minimumSizeHint(self):
        if self.tall:                              # week/day: tall enough for every entry (it scrolls)
            return QSize(1, self.sizeHint().height())
        return QSize(1, self.PAD_Y * 2 + self._head_height())

    def _entry_at(self, point):
        for rect, index in self._layout():
            if isinstance(index, int) and rect.contains(point) and rect.bottom() < self.height() - 2:
                return index
        return None

    # --- painting ----------------------------------------------------------------------
    def set_selected(self, on):
        if self.property("selected") != on:
            self.setProperty("selected", on)
            self.update()

    def paintEvent(self, event):
        # The drift of the backdrop repaints the cell 8 times a second while nothing in it
        # changes: its picture is made once (and again after a hover, a selection or a resize).
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr, self._hover, self.property("selected"), self.empty_text)
        if getattr(self, "_picture_key", None) != key:
            picture = QPixmap(QSize(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr))))
            picture.setDevicePixelRatio(dpr)
            picture.fill(Qt.transparent)
            painter = QPainter(picture)
            self._paint(painter)
            painter.end()
            self._picture, self._picture_key = picture, key
        QPainter(self).drawPixmap(0, 0, self._picture)

    def _paint(self, p):
        p.setRenderHint(QPainter.Antialiasing)
        # v0.68 "Charakter": 42 filled tiles were a wall. Now a hairline frame only; other months
        # fade out, today is marked by the red tally circle alone, a selection gets a soft fill.
        fill = 22 if self.property("selected") else 0
        line = None if self.property("other") else _rgba(theme.GLASS_DIVIDER)
        dpr = p.device().devicePixelRatioF()
        p.drawPixmap(0, 0, _rounded(self.width(), self.height(), dpr, 10, fill, line))

        head = f"{cal.WEEKDAYS[self.day.weekday()][:2]} {self.day.day}." if self.tall else str(self.day.day)
        if self.day == date.today() and not self.tall:         # Apple Calendar's red circle
            circle = QRectF(self.PAD_X, self.PAD_Y, self.HEAD, self.HEAD)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.TALLY_HEX))
            p.drawEllipse(circle)
            p.setFont(self.f_today)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(circle, Qt.AlignCenter, head)
        else:
            p.setFont(self.f_head)
            p.setPen(QColor(theme.DIM_HEX if self.property("other") else theme.MUTED_HEX))
            p.drawText(QRect(self.PAD_X, self.PAD_Y, self.width() - 2 * self.PAD_X, self._head_height()),
                       Qt.AlignLeft | Qt.AlignVCenter, head)

        for rect, index in self._layout():
            if rect.top() >= self.height() - self.PAD_Y:
                break
            if index in ("more", "empty"):
                p.setFont(self.f_more)
                p.setPen(QColor(theme.DIM_HEX))
                text = (tr("+ {n} weitere", n=len(self.entries) - self.limit) if index == "more"
                        else self.empty_text)
                p.drawText(rect, Qt.AlignLeft | Qt.AlignVCenter,
                           QFontMetrics(self.f_more).elidedText(text, Qt.ElideRight, rect.width()))
                continue
            entry = self.entries[index]
            bg = 34 if index == self._hover else (0 if entry["kind"] == "task" else 16)
            if bg:
                p.drawPixmap(rect.topLeft(), _rounded(rect.width(), rect.height(), dpr, 6, bg))
            color = theme.DIM_HEX if entry["done"] else ("#B8C4FF" if entry["kind"] == "project" else theme.TEXT_HEX)
            p.setFont(self.f_entry)
            p.setPen(QColor(color))
            room = rect.adjusted(6 + QFontMetrics(self.f_entry).horizontalAdvance("x") // 2, 0, -6, 0)
            p.drawText(room, Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(self.f_entry).elidedText(cal.label(entry), Qt.ElideRight, room.width()))

    # --- mouse -------------------------------------------------------------------------
    def event(self, event):
        if event.type() == QEvent.ToolTip:
            index = self._entry_at(event.pos())
            if index is not None:
                entry = self.entries[index]
                QToolTip.showText(event.globalPos(), cal.label(entry) + (
                    tr("\nZiehen: auf einen anderen Tag verschieben") if entry["kind"] in ("event", "task") else ""),
                    self)
                return True
        elif event.type() == QEvent.HoverLeave:
            self._set_hover(None)
        return super().event(event)

    def _set_hover(self, index):
        if index != self._hover:
            self._hover = index
            self.setCursor(Qt.PointingHandCursor if index is not None else Qt.ArrowCursor)
            self.update()

    def mouseDoubleClickEvent(self, event):
        self.view.new_event(self.day)

    def mousePressEvent(self, event):
        point = event.position().toPoint()
        index = self._entry_at(point)
        if index is not None:
            self._press = (index, point)
            return
        self._press = None
        self.view.select(self.day)          # "+ Termin" and "Tag" then use this day

    def mouseMoveEvent(self, event):
        point = event.position().toPoint()
        self._set_hover(self._entry_at(point))
        if self._press is None:
            return
        index, start = self._press
        entry = self.entries[index]
        if entry["kind"] not in ("event", "task") or (point - start).manhattanLength() < 8:
            return
        rect = next(r for r, i in self._layout() if i == index)
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MIME, f"{entry['kind']}:{entry['id']}".encode())
        drag.setMimeData(mime)
        drag.setPixmap(self.grab(rect))
        self._press = None
        drag.exec(Qt.MoveAction)

    def mouseReleaseEvent(self, event):
        if self._press is not None:
            entry = self.entries[self._press[0]]
            self._press = None
            self.view.open_entry(entry)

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
                cell.set_selected(cell.day == day)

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
        self.entries = cal.entries(start, end, events, task_store.list_tasks(self._db, due_from=start.isoformat(),
                                                           due_to=end.isoformat()),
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
            self.surface_layout.removeWidget(self.content)
            self.content.hide()                 # v0.67.11: gone at once, not after the next paint
            self.content.deleteLater()
        self.cells = {}
        self.content = QWidget()
        if self.view == "month":
            grid = QGridLayout(self.content)
            grid.setSpacing(6)
            grid.setContentsMargins(0, 0, 0, 0)
            for i, name in enumerate(cal.WEEKDAYS):
                head = label(name[:2], "calWeekday")         # v0.68: quiet, left, like the day numbers
                head.setContentsMargins(DayCell.PAD_X, 0, 0, 0)
                grid.addWidget(head, 0, i, Qt.AlignLeft | Qt.AlignBottom)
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
            self.cells[self.current].empty_text = tr("Nichts geplant. Doppelklick oder „+ Termin“.")
        scroll = QScrollArea()
        scroll.setObjectName("plain")
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.content)
        self.content = scroll
        self.surface_layout.addWidget(scroll)
