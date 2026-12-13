"""Zeit feature (Time Tracker): timer and manual entries per project/task, weekly report.

- Top left: the timer (project, task, note, Start/Stopp). Home shows "Zeit 0:12:03"
  while it runs.
- Manual entry: date, start time and duration ("1:30", "90" minutes, "1,5h").
- The week (◀ ▶): every entry (Focus sessions count too), total, time per project and per
  day as bars. "CSV exportieren" for the week.
"""

from datetime import date, datetime, timedelta

from PySide6.QtCore import QDate, QTime, Qt, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QDateEdit, QFileDialog, QHBoxLayout, QLineEdit, QMenu,
                               QMessageBox, QProgressBar, QTimeEdit, QVBoxLayout, QWidget)

from ...core import focus, timetrack
from ...storage import task_store, time_store
from ...ui.widgets.common import Card, FeaturePage, button, clear_list, label, scroll_list
from ...ui.widgets.forms import project_combo
from ...ui.widgets.chart import Chart
from compago.i18n import tr


class TimeView(FeaturePage):
    tick = Signal(str)          # "0:12:03" while the timer runs, "" when stopped

    def __init__(self, db_path=None):
        super().__init__(tr("Zeit"), tr("Wofür geht deine Zeit drauf? Timer oder nachtragen – Fokus-Sessions "
                                 "zählen automatisch mit."))
        self._db = db_path
        self.week_day = date.today()
        self.week_entries = []
        row = QHBoxLayout()
        row.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_timer())
        left.addWidget(self._build_manual())
        left.addStretch()
        holder = QWidget()
        holder.setLayout(left)
        holder.setFixedWidth(360)
        row.addWidget(holder)
        row.addWidget(self._build_week(), 1)
        row.addWidget(self._build_report())
        self.body.addLayout(row, 1)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.refresh()

    # ------------------------------------------------------------------ layout
    def _build_timer(self):
        card = Card(tr("Timer"))
        self.clock = label("0:00:00", "focusClock")
        self.clock.setAlignment(Qt.AlignCenter)
        card.body.addWidget(self.clock)
        self.project = project_combo(self._db, empty_text=tr("Ohne Projekt"))
        self.project.currentIndexChanged.connect(lambda _: self._fill_tasks(self.task, self.project))
        self.task = QComboBox()
        self.note = QLineEdit()
        self.note.setObjectName("inlineEdit")
        self.note.setPlaceholderText(tr("Woran? (optional)"))
        for w in (self.project, self.task, self.note):
            card.body.addWidget(w)
        self.toggle = button(tr("Start"), "ghostButton")
        self.toggle.setMinimumHeight(36)
        self.toggle.clicked.connect(self.toggle_timer)
        card.body.addWidget(self.toggle)
        return card

    def _build_manual(self):
        card = Card(tr("Nachtragen"))
        line = QHBoxLayout()
        self.m_date = QDateEdit()
        self.m_date.setCalendarPopup(True)
        self.m_date.setDisplayFormat("dd.MM.yyyy")
        self.m_date.setDate(QDate.currentDate())
        self.m_start = QTimeEdit()
        self.m_start.setDisplayFormat("HH:mm")
        self.m_start.setTime(QTime(9, 0))
        self.m_duration = QLineEdit()
        self.m_duration.setObjectName("inlineEdit")
        self.m_duration.setPlaceholderText(tr("Dauer: 1:30 / 90 / 1,5h"))
        line.addWidget(self.m_date)
        line.addWidget(self.m_start)
        card.body.addLayout(line)
        card.body.addWidget(self.m_duration)
        self.m_project = project_combo(self._db, empty_text=tr("Ohne Projekt"))
        self.m_task = QComboBox()
        self.m_project.currentIndexChanged.connect(lambda _: self._fill_tasks(self.m_task, self.m_project))
        self.m_note = QLineEdit()
        self.m_note.setObjectName("inlineEdit")
        self.m_note.setPlaceholderText(tr("Notiz"))
        for w in (self.m_project, self.m_task, self.m_note):
            card.body.addWidget(w)
        add = button(tr("Eintragen"), "ghostButton")
        add.clicked.connect(lambda: self.add_manual())
        card.body.addWidget(add)
        return card

    def _build_week(self):
        card = Card(tr("Woche"))
        nav = QHBoxLayout()
        prev = button("◀", "iconButton", tr("Vorige Woche"))
        nxt = button("▶", "iconButton", tr("Nächste Woche"))
        for b in (prev, nxt):
            b.setFixedSize(28, 28)
        prev.clicked.connect(lambda: self.set_week(self.week_day - timedelta(days=7)))
        nxt.clicked.connect(lambda: self.set_week(self.week_day + timedelta(days=7)))
        self.week_label = label("", "rowTitle")
        nav.addWidget(prev)
        nav.addWidget(nxt)
        nav.addWidget(self.week_label)
        nav.addStretch()
        export = button(tr("CSV exportieren"), "ghostButton", opens_window=True)
        export.clicked.connect(lambda: self.export_csv())
        nav.addWidget(export)
        card.body.addLayout(nav)
        self.scroll, self.list_layout = scroll_list()
        card.body.addWidget(self.scroll, 1)
        return card

    def _build_report(self):
        card = Card(tr("Auswertung"))
        card.setFixedWidth(340)
        self.total = label("", "bigName")
        card.body.addWidget(self.total)
        card.body.addWidget(label(tr("PRO PROJEKT"), "sectionLabel"))
        self.project_bars = QVBoxLayout()
        card.body.addLayout(self.project_bars)
        card.body.addWidget(label(tr("PRO TAG (STUNDEN)"), "sectionLabel"))
        self.chart = Chart()
        self.chart.setMinimumHeight(180)
        card.body.addWidget(self.chart)
        card.body.addStretch()
        return card

    # ------------------------------------------------------------------ data
    def refresh(self):
        run = time_store.running(self._db)
        self.toggle.setText(tr("Stopp") if run else tr("Start"))
        for w in (self.project, self.task, self.note):
            w.setEnabled(run is None)
        if run:
            self.project.setCurrentIndex(max(0, self.project.findData(run["project_id"])))
            self.note.setText(run["note"])
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()
            self.clock.setText("0:00:00")
            self.tick.emit("")
        self._fill_tasks(self.task, self.project)
        self._fill_tasks(self.m_task, self.m_project)
        self._fill_week()

    def set_week(self, day):
        self.week_day = day
        self._fill_week()

    def toggle_timer(self):
        if time_store.running(self._db):
            time_store.stop(self._db)
        else:
            time_store.start(self.project.currentData(), self.task.currentData(), self.note.text(), self._db)
        self.refresh()

    def add_manual(self, start=None, seconds=None, project_id=None, task_id=None, note=None):
        try:
            if start is None:
                d, t = self.m_date.date().toPython(), self.m_start.time().toPython()
                start = datetime.combine(d, t)
            if seconds is None:
                seconds = timetrack.parse_duration(self.m_duration.text())
            entry = time_store.add_manual(start, start + timedelta(seconds=seconds), self._db,
                                          project_id if project_id is not None else self.m_project.currentData(),
                                          task_id if task_id is not None else self.m_task.currentData(),
                                          note if note is not None else self.m_note.text())
        except ValueError as error:
            QMessageBox.warning(self, tr("Nachtragen"), str(error))
            return None
        self.m_duration.clear()
        self.m_note.clear()
        self.set_week(start.date())
        return entry

    def export_csv(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("Zeiten exportieren"), tr("Zeiten.csv"), tr("CSV (*.csv)"))
            if not path:
                return None
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            f.write(timetrack.to_csv(self.week_entries))
        return path

    # ------------------------------------------------------------------ internals
    def _fill_tasks(self, combo, project_combo_):
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(tr("Ohne Aufgabe"), None)
        pid = project_combo_.currentData()
        for t in task_store.list_tasks(self._db, project_id=pid) if pid else []:
            if not t["done"]:
                combo.addItem(t["text"], t["id"])
        combo.setCurrentIndex(max(0, combo.findData(current)))
        combo.blockSignals(False)

    def _fill_week(self):
        start, end = timetrack.week_of(self.week_day)
        self.week_label.setText(tr("KW {week}", week=start.isocalendar()[1]) + f" · {start:%d.%m.} – {(end - timedelta(days=1)):%d.%m.%Y}")
        self.week_entries = time_store.entries(self._db, since=start, until=end)
        clear_list(self.list_layout)
        if not self.week_entries:
            self.list_layout.insertWidget(0, label(tr("Keine Zeiten in dieser Woche."), "dim"))
        for e in self.week_entries:
            begin = datetime.fromisoformat(e["started_at"]).astimezone()
            source = {"focus": tr("Fokus"), "manual": tr("nachgetragen")}.get(e["source"], tr("Timer"))
            what = e.get("task_text") or e.get("note") or ""
            text = f"{timetrack.DAYS[begin.weekday()]} {begin:%d.%m. %H:%M}  ·  {focus.duration(e['seconds'])}  ·  {e.get('project_name') or tr('Ohne Projekt')}"
            row = label(text + (f"  ·  {what}" if what else "") + f"   ({source}{tr(', läuft') if e['running'] else ''})",
                        "rowMeta")
            if not e.get("focus"):
                row.setContextMenuPolicy(Qt.CustomContextMenu)
                row.customContextMenuRequested.connect(lambda _pos, eid=e["id"]: self._entry_menu(eid))
                row.setToolTip(tr("Rechtsklick: löschen"))
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
        rep = timetrack.report(self.week_entries, start.date())
        self.total.setText(focus.duration(rep["total"]))
        self.info_label.setText(timetrack.summary_line(rep))
        while self.project_bars.count():
            w = self.project_bars.takeAt(0).widget()
            if w:
                w.deleteLater()
        top = max([s for _, s in rep["projects"]] + [1])        # a timer just started has 0 s
        for name, seconds in rep["projects"]:
            self.project_bars.addWidget(label(f"{name}  ·  {focus.duration(seconds)}", "rowMeta"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(round(seconds / top * 100))
            self.project_bars.addWidget(bar)
        self.report = rep
        self.chart.set_data([[(day, timetrack.hours(s)) for day, s in rep["days"]]], [tr("Stunden")], "bar")

    def _entry_menu(self, entry_id):
        menu = QMenu(self)
        delete = menu.addAction(tr("Eintrag löschen"))
        if menu.exec(self.cursor().pos()) is delete:
            time_store.delete(entry_id, self._db)
            self._fill_week()

    def _tick(self):
        run = time_store.running(self._db)
        if run is None:
            self.refresh()
            return
        text = focus.clock(run["seconds"]) if run["seconds"] >= 3600 else "0:" + focus.clock(run["seconds"])
        self.clock.setText(text)
        self.tick.emit(text)
