"""Fokus feature: work on one project with everything relevant in front of you.

Start: pick a project (or none), a timer (25/50/90 min or none) and, if you like,
"Ablenkungsfrei" (the rail then only shows Home, Fokus and Mitteilungen). While a session
runs you see the timer, the project's open tasks (tick them off here), its
deadlines and linked items. "Beenden" stores the session and takes you back to where you
were before. When the timer runs out you get a notification suggesting a break.
"""

from datetime import date

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from ...core import dates, focus
from ...storage import focus_store, link_store, notification_store, project_store, task_store
from ...storage.entities import LABEL, PROJECT
from ...ui.widgets.common import Card, FeaturePage, button, clear_list, label, scroll_list
from ...ui.widgets.forms import project_combo
from ...ui.widgets.task_row import TaskRow
from ..projects.view import LinkList
from compago.i18n import tr


class FocusView(FeaturePage):
    started = Signal(bool)              # distraction-free on/off (for the shell)
    stopped = Signal()
    notification = Signal(dict)         # "time is up" (the shell shows it as a toast)
    tick = Signal(str)                  # timer text for Home ("" = no session)

    def __init__(self, db_path=None):
        super().__init__(tr("Fokus"), tr("Ein Projekt, ein Timer, alles Wichtige daneben. Der Rest wartet."))
        self._db = db_path
        self.distraction_free = False
        self.task_rows = {}
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)
        self.stack.addWidget(self._build_start())
        self.stack.addWidget(self._build_session())
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.refresh()

    # ------------------------------------------------------------------ layout
    def _build_start(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        card = Card(tr("Fokus starten"))
        card.setFixedWidth(420)
        card.body.addWidget(label(tr("Projekt"), "muted"))
        self.project = project_combo(self._db, empty_text=tr("Ohne Projekt"))
        card.body.addWidget(self.project)
        card.body.addWidget(label(tr("Timer"), "muted"))
        self.preset = QComboBox()
        for minutes, text in focus.PRESETS:
            self.preset.addItem(text, minutes)
        card.body.addWidget(self.preset)
        self.calm = QCheckBox(tr("Ablenkungsfrei (nur Home, Fokus und Mitteilungen in der Leiste)"))
        card.body.addWidget(self.calm)
        self.break_hint = QCheckBox(tr("Am Ende an eine Pause erinnern"))
        self.break_hint.setChecked(True)
        card.body.addWidget(self.break_hint)
        go = button(tr("Fokus starten"), "primary")
        go.setMinimumHeight(40)
        go.clicked.connect(lambda: self.start(self.project.currentData(), self.preset.currentData(),
                                              self.calm.isChecked()))
        card.body.addWidget(go)
        card.body.addStretch()
        row.addWidget(card, alignment=Qt.AlignTop)

        self.stats_card = Card(tr("Statistik"))
        self.stats_today = label("", "bigName")
        self.stats_week = label("", "bodyText")
        self.stats_card.body.addWidget(self.stats_today)
        self.stats_card.body.addWidget(self.stats_week)
        self.stats_card.body.addWidget(label(tr("Diese Woche pro Projekt"), "muted"))
        self.per_project = LinkList(tr("Noch keine Fokus-Zeit diese Woche."))
        self.stats_card.body.addWidget(self.per_project)
        self.stats_card.body.addWidget(label(tr("Letzte Sessions"), "muted"))
        self.history = LinkList(tr("Noch keine Sessions."))
        self.stats_card.body.addWidget(self.history)
        self.stats_card.body.addStretch()
        self.stats_card.setMaximumWidth(520)
        row.addWidget(self.stats_card, 1)
        row.addStretch()
        return page

    def _build_session(self):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)
        head = QHBoxLayout()
        text = QVBoxLayout()
        self.session_project = label("", "bigName")
        self.session_info = label("", "rowMeta")
        text.addWidget(self.session_project)
        text.addWidget(self.session_info)
        head.addLayout(text, 1)
        self.clock = label("00:00", "focusClock")
        head.addWidget(self.clock)
        end = button(tr("Beenden"), "ghostButton")
        end.clicked.connect(self.stop)
        head.addWidget(end, alignment=Qt.AlignVCenter)
        col.addLayout(head)

        grid = QHBoxLayout()
        grid.setSpacing(16)
        self.tasks_card = Card(tr("Offene Aufgaben"))
        self.task_scroll, self.task_list = scroll_list()
        self.tasks_card.body.addWidget(self.task_scroll, 1)
        grid.addWidget(self.tasks_card, 3)
        side = QVBoxLayout()
        side.setSpacing(16)
        self.deadlines_card, self.deadlines = self._side_card(tr("Deadlines"), tr("Keine Deadlines."))
        self.links_card, self.links = self._side_card(tr("Verknüpft"), tr("Nichts verknüpft."))
        for card in (self.deadlines_card, self.links_card):
            side.addWidget(card)
        side.addStretch()
        grid.addLayout(side, 2)
        col.addLayout(grid, 1)
        return page

    def _side_card(self, title, empty):
        card = Card(title)
        rows = LinkList(empty)
        rows.clicked.connect(self.open_requested.emit)
        card.body.addWidget(rows)
        return card, rows

    # ------------------------------------------------------------------ public
    def start(self, project_id=None, minutes=None, distraction_free=False):
        session_id = focus_store.start(project_id, minutes, self._db)
        self.distraction_free = distraction_free
        self.started.emit(distraction_free)
        self.refresh()
        return session_id

    def stop(self):
        finished = focus_store.stop(db_path=self._db)
        self.distraction_free = False
        self.timer.stop()
        self.tick.emit("")
        self.stopped.emit()
        self.refresh()
        return finished

    def refresh(self):
        session = focus_store.active(self._db)
        if session is None:
            self._fill_start()
            self.stack.setCurrentIndex(0)
            self.timer.stop()
            self.info_label.setText("")
            return
        self._fill_session(session)
        self.stack.setCurrentIndex(1)
        if not self.timer.isActive():
            self.timer.start()
        self._tick()

    def is_running(self):
        return focus_store.active(self._db) is not None

    # ------------------------------------------------------------------ internals
    def _fill_start(self):
        current = self.project.currentData()
        fresh = project_combo(self._db, current, empty_text=tr("Ohne Projekt"))
        self.project.clear()
        for i in range(fresh.count()):
            self.project.addItem(fresh.itemText(i), fresh.itemData(i))
        self.project.setCurrentIndex(max(0, self.project.findData(current)))
        fresh.deleteLater()
        all_sessions = focus_store.sessions(self._db)
        s = focus.stats(all_sessions)
        self.stats_today.setText(tr("Heute: {time}", time=focus.duration(s["today"])))
        self.stats_week.setText(tr("Diese Woche: {time}", time=focus.duration(s["week"])))
        self.per_project.set_rows([(name, focus.duration(sec), None, None)
                                   for name, sec in sorted(s["projects"].items(), key=lambda x: -x[1])])
        self.history.set_rows([(x["project_name"] or tr("Ohne Projekt"),
                                f"{focus.local_day(x['started_at']):%d.%m.}  ·  {focus.duration(x['seconds'])}",
                                "project" if x["project_id"] else None, x["project_id"] or 0)
                               for x in all_sessions[:8]])

    def _fill_session(self, session):
        pid = session["project_id"]
        self.session_project.setText(session["project_name"] or tr("Fokus ohne Projekt"))
        planned = tr("Timer {n} Min.", n=session["planned_minutes"]) if session["planned_minutes"] else tr("ohne Timer")
        self.session_info.setText(planned + "  ·  " + (tr("ablenkungsfrei") if self.distraction_free else tr("normal")))
        clear_list(self.task_list)
        self.task_rows = {}
        tasks = [t for t in task_store.list_tasks(self._db, project_id=pid) if not t["done"]] if pid \
            else [t for t in task_store.list_tasks(self._db) if not t["done"] and t["due_date"]
                  and t["due_date"] <= date.today().isoformat()]
        self.tasks_card.title_label.setText(tr("OFFENE AUFGABEN") if pid else tr("HEUTE FÄLLIG"))
        if not tasks:
            self.task_list.insertWidget(0, label(tr("Keine offenen Aufgaben."), "dim"))
        for t in tasks:
            row = TaskRow(t, show_project=not pid)
            row.toggled.connect(self._toggle)
            self.task_list.insertWidget(self.task_list.count() - 1, row)
            self.task_rows[t["id"]] = row
        if pid:
            project = project_store.get_project(pid, self._db)
            deadlines = []
            if project and project["deadline"]:
                deadlines.append((tr("Projekt-Deadline"), dates.short(project["deadline"]), "project", pid))
            deadlines += [(t["text"], dates.short(t["due_date"]), "task", t["id"])
                          for t in sorted(tasks, key=lambda t: t["due_date"] or "9") if t["due_date"]]
            self.deadlines.set_rows(deadlines)
            self.links.set_rows([(l["title"], LABEL[l["type"]], l["type"], l["id"])
                                 for l in link_store.connected(PROJECT, pid, self._db)])
        else:
            for rows in (self.deadlines, self.links):
                rows.set_rows([])

    def _toggle(self, task_id, done):
        task_store.set_done(task_id, done, self._db)
        self.refresh()

    def _tick(self):
        session = focus_store.active(self._db)
        if session is None:
            self.timer.stop()
            self.tick.emit("")
            return
        text, finished = focus.timer_state(session)
        self.clock.setText(text if not finished else "00:00")
        self.info_label.setText(tr("Fokus läuft · {time}", time=text))
        self.tick.emit(text)
        if finished and self.break_hint.isChecked():
            nid = notification_store.add("erinnerung", tr("Fokus-Zeit vorbei"), self._db,
                                         body=tr("Gute Arbeit. Zeit für eine kurze Pause?"),
                                         dedupe_key=f"focus-end:{session['id']}")
            if nid:
                self.notification.emit(notification_store.get(nid, self._db))
