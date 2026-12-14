"""Home (Concept F "Workspaces").

    COMPAGO        [ > command bar ……………… Ctrl K ]        21:48
    Guten Abend, Alex
    Was machst du jetzt?
    [Aufnahme] [Schnitt] [Upload] [Fokus]   (+ Neuer Workspace)
    widgets in a grid (dashboard_board.py) – "Anpassen" moves, adds and removes them
"""

import time
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QGridLayout, QHBoxLayout, QInputDialog, QMessageBox,
                               QScrollArea, QVBoxLayout, QWidget)

from ...core import app_finder, launch
from ...core.commands import ITEM_KINDS, Command, build_commands, item_commands
from ...core import dates, user_settings
from ...core.dates import today
from ...features import command_features
from ...storage import (content_store, event_store, file_store, launcher_store, post_store, project_store,
                        settings_store, task_store, time_store, workspace_store)
from ..widgets.channel_card import ChannelCard
from .. import theme
from ..widgets.common import Card, button, label
from ...core.timetext import greeting_for
from .command_bar import CommandBar
from .dashboard_board import DashboardBoard
from .greeting_overlay import GreetingOverlay
from .overview_cards import ProjectsCard, TodayCard
from .processes_card import ProcessesCard
from .system_card import SystemCard
from .workspace_card import WorkspaceCard
from .workspace_dialog import WorkspaceDialog
from compago.i18n import tr
from compago import APP_NAME

COLUMNS = 4
NARROW = 1060
MIN_CONTENT = 480                 # v0.67.1: was 760; a window snapped to a third is ~560 here
NARROW_PAGE = 640                 # below this the page margins shrink (window snapped to a third)
RECENT_KEY = "recent_commands"
RECENT_MAX = 6
NAV_KINDS = ("workspace", "feature", "app", "folder", "url") + ITEM_KINDS
START_GRACE_S = 20     # apps may need a moment to appear in the process list


class HomeView(QWidget):
    launched = Signal(int)              # workspace id (handy for tests/other views)
    feature_requested = Signal(str)     # command bar: "YouTube-Pipeline öffnen" -> feature id
    open_item_requested = Signal(str, int)  # a project/task/note/list to show in its feature
    focus_start_requested = Signal(object, int)   # project id (or None), minutes
    focus_stop_requested = Signal()
    time_changed = Signal()                 # the timer was started or stopped here

    def __init__(self, monitor, gpu_monitor, process_monitor, db_path=None, parent=None,
                 network_monitor=None):
        super().__init__(parent)
        self._db = db_path
        self._monitor = monitor
        self._started = {}              # workspace id -> time Compago started it (this session)
        self._run = None                # (workspace id, start as monotonic time) of the tracked one
        self._suggested = {}            # workspace name -> programs found on this PC (looked up once)
        self.cards = {}
        self._columns = COLUMNS

        content = QWidget()
        col = QVBoxLayout(content)
        self._content = col
        d = theme.DENSITY
        col.setContentsMargins(round(56 * d), round(36 * d), round(56 * d), round(36 * d))
        col.setSpacing(0)

        # --- header: brand | command bar | clock (bar stays exactly centred)
        header = self.header = QGridLayout()
        header.setVerticalSpacing(14)
        brand = label(APP_NAME, "brand")
        brand.setTextFormat(Qt.RichText)
        self.command_bar = CommandBar(self._commands, recent_provider=self._recent_commands)
        self.command_bar.run_requested.connect(self.run_command)
        self.clock = label("", "clock")
        self.unread_button = button("", "chip", tr("Mitteilungen öffnen"))
        self.unread_button.setMinimumWidth(76)
        self.unread_button.hide()
        self.unread_button.clicked.connect(lambda: self.feature_requested.emit("notifications"))
        right = QHBoxLayout()
        right.setSpacing(14)
        right.addStretch()
        self.focus_button = button("", "chip", tr("Fokus-Session läuft – öffnen"))
        self.focus_button.setMinimumWidth(110)
        self.focus_button.hide()
        self.focus_button.clicked.connect(lambda: self.feature_requested.emit("focus"))
        right.addWidget(self.focus_button)
        self.timer_button = button("", "chip", tr("Zeiterfassung läuft – öffnen"))
        self.timer_button.setMinimumWidth(110)
        self.timer_button.hide()
        self.timer_button.clicked.connect(lambda: self.feature_requested.emit("time"))
        right.addWidget(self.timer_button)
        right.addWidget(self.unread_button)
        right.addWidget(self.clock)
        header.addWidget(brand, 0, 0, Qt.AlignLeft | Qt.AlignVCenter)
        header.addWidget(self.command_bar, 0, 1, Qt.AlignCenter)
        header.addLayout(right, 0, 2, Qt.AlignRight | Qt.AlignVCenter)
        header.setColumnStretch(0, 1)
        header.setColumnStretch(2, 1)
        col.addLayout(header)
        col.addSpacing(22)

        self.greeting = label("", "greetingSmall")
        col.addWidget(self.greeting)
        col.addSpacing(4)
        col.addWidget(label(tr("Was machst du jetzt?"), "bigQuestion"))
        col.addSpacing(22)

        # --- workspace cards
        self.grid = QGridLayout()
        self.grid.setSpacing(16)
        for c in range(COLUMNS):
            self.grid.setColumnStretch(c, 1)
        col.addLayout(self.grid)
        col.addSpacing(22)

        # --- the widgets (your work, system …): arranged by the dashboard board
        self.today_card, self.projects_card = TodayCard(), ProjectsCard()
        for card in (self.today_card, self.projects_card):
            card.open_requested.connect(self.open_item_requested.emit)
            card.create_requested.connect(self.quick_create)
        self.system = SystemCard(monitor, gpu_monitor, network_monitor)
        self.system.clicked.connect(lambda: self.feature_requested.emit("system"))
        self.processes = ProcessesCard(process_monitor)
        self.channel = ChannelCard(tr("Kanal heute"))
        self.channel.title_label.setObjectName("sectionLabel")
        self.dashboard = DashboardBoard(
            {"tasks": self.today_card, "projects": self.projects_card, "system": self.system,
             "processes": self.processes,
             "channel": self.channel}, db_path)
        self.dashboard.open_requested.connect(self.open_item_requested.emit)
        self.dashboard.create_requested.connect(self.quick_create)
        self.dashboard.feature_requested.connect(self.feature_requested.emit)
        self.dashboard.focus_requested.connect(self.focus_start_requested.emit)
        col.addWidget(self.dashboard)
        col.addStretch()

        scroll = QScrollArea()
        scroll.setObjectName("plain")
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        # an explicit minimum (instead of the layout's) lets the content follow the window, so a
        # wide dashboard gets squeezed, notices it and switches to its narrow arrangement
        content.setMinimumWidth(MIN_CONTENT)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self._clock_timer = QTimer(self)
        self._clock_timer.timeout.connect(self._tick_clock)
        self._clock_timer.start(10_000)
        self._tick_clock()
        self._run_timer = QTimer(self)          # the clock on a running workspace card (1 s)
        self._run_timer.setInterval(1000)
        self._run_timer.timeout.connect(self._tick_run)

        monitor.updated.connect(self._update_statuses)
        process_monitor.updated.connect(self._check_running)

        # Startup greeting card: floats above Home; Esc closes it while it is shown.
        self.greeting_overlay = GreetingOverlay(self)
        self._esc = QShortcut(QKeySequence(Qt.Key_Escape), self)
        self._esc.setEnabled(False)
        self._esc.activated.connect(self.dismiss_greeting)
        self.greeting_overlay.dismissed.connect(lambda: self._esc.setEnabled(False))

    # --- loading -----------------------------------------------------------------------
    def load(self, name):
        """Called when the app opens (after onboarding or for returning users)."""
        workspace_store.ensure_defaults(self._db)    # 4 empty defaults, only the very first time
        self.greeting.setText(f"{greeting_for(datetime.now().hour)}, {name}")
        self.refresh()

    def refresh(self):
        while self.grid.count():
            old = self.grid.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        self.cards = {}
        spaces = workspace_store.list_workspaces(self._db)
        for n, ws in enumerate(spaces):
            card = WorkspaceCard(ws)
            card.start_requested.connect(self.start_workspace)
            card.stop_requested.connect(self.stop_workspace)
            card.edit_requested.connect(self.edit_workspace)
            card.adopt_requested.connect(self.adopt_suggestions)
            if not workspace_store.can_start(ws):
                card.set_suggestions(self.suggestions_for(ws))
            self.grid.addWidget(card, n // self._columns, n % self._columns)
            self.cards[ws["id"]] = card
        if len(spaces) < workspace_store.MAX_WORKSPACES:
            new = button(tr("+  Neuer Workspace"), "newWorkspace", opens_window=True)
            new.setMinimumHeight(64)
            new.clicked.connect(self.new_workspace)
            # v0.64.1: inset like the glass cards (their shadow margin), so the edges line up
            tile = QWidget()
            box = QVBoxLayout(tile)
            m = theme.GLASS_SHADOW_PX
            box.setContentsMargins(m, m, m, m)
            box.addWidget(new)
            n = len(spaces)
            self.grid.addWidget(tile, n // self._columns, n % self._columns)
        self._update_statuses()
        self.refresh_overview()

    def suggestions_for(self, ws):
        if ws["name"] not in self._suggested:
            self._suggested[ws["name"]] = app_finder.suggestions(ws["name"])
        return self._suggested[ws["name"]]

    def sync_workspaces(self):
        """Card states from the data: which one tracks time right now, numbers of each."""
        run = time_store.running(self._db)
        tracked = run["workspace_id"] if run and run.get("workspace_id") in self.cards else None
        self._run = (tracked, time.monotonic() - run["seconds"]) if tracked else None
        for ws_id, card in self.cards.items():
            active = ws_id == tracked or (ws_id in self._started and not self._tracks(card.workspace))
            card.set_active(active)
            card.set_numbers(workspace_store.stats(card.workspace, self._db))
        self._tick_run()
        if self._run and self.isVisible():
            self._run_timer.start()
        else:
            self._run_timer.stop()

    @staticmethod
    def _tracks(ws):
        return bool(ws.get("track_time"))

    def _tick_run(self):
        if self._run is None:
            return
        ws_id, started = self._run
        card = self.cards.get(ws_id)
        if card is not None:
            card.set_clock(time.monotonic() - started)

    def showEvent(self, event):
        super().showEvent(event)
        if self._run:
            self._run_timer.start()

    def hideEvent(self, event):
        self._run_timer.stop()
        super().hideEvent(event)

    def _margins(self):
        d = theme.DENSITY
        side, top = (20, 24) if self.width() < NARROW_PAGE else (56, 36)
        return round(side * d), round(top * d)

    def refresh_look(self):
        """After an appearance change."""
        d = theme.DENSITY
        side, top = self._margins()
        self._content.setContentsMargins(side, top, side, top)
        self.dashboard.refresh_look()
        for card in self.findChildren(Card):
            card.refresh_look()

    def set_focus(self, text):
        """'Fokus 12:34' next to the clock while a focus session runs."""
        self.focus_button.setText(tr("Fokus {time}", time=text))
        self.focus_button.setVisible(bool(text))

    def set_timer(self, text):
        """'Zeit 0:12:03' next to the clock while the time tracker runs."""
        self.timer_button.setText(tr("Zeit {time}", time=text))
        self.timer_button.setVisible(bool(text))
        if not text and self._run:                   # stopped on the Zeit page: the card stops too
            self.sync_workspaces()

    def set_unread(self, count):
        """'3 neu' next to the clock while there are unread notifications."""
        self.unread_button.setText(tr("{n} neu", n=count))
        self.unread_button.setVisible(count > 0)

    def refresh_overview(self):
        """Reload the Home widgets (also when Home is shown again)."""
        self.dashboard.load()
        self.sync_workspaces()

    # --- actions -----------------------------------------------------------------------
    def start_workspace(self, workspace_id):
        """Open its programs, track its time on its project, start its focus session."""
        ws = workspace_store.get_workspace(workspace_id, self._db)
        if ws is None:
            return
        if not workspace_store.can_start(ws):
            # Nothing to start yet: open the editor instead of pretending.
            self.edit_workspace(workspace_id)
            return
        errors = launch.launch_workspace(ws) if ws["items"] else []
        if ws["track_time"]:
            time_store.start(ws["project_id"], db_path=self._db, workspace_id=workspace_id)
            self.time_changed.emit()
        if ws["focus_minutes"]:
            self.focus_start_requested.emit(ws["project_id"], ws["focus_minutes"])
        workspace_store.mark_used(workspace_id, self._db)
        self._started[workspace_id] = time.monotonic()
        self.sync_workspaces()
        self.launched.emit(workspace_id)
        if errors:
            QMessageBox.warning(self, tr("Nicht alles konnte starten"), "\n".join(errors))

    def stop_workspace(self, workspace_id):
        """Beenden: its time tracking and its focus session stop (programs stay open)."""
        ws = workspace_store.get_workspace(workspace_id, self._db)
        run = time_store.running(self._db)
        if run and run.get("workspace_id") == workspace_id:
            time_store.stop(self._db)
            self.time_changed.emit()
        if ws and ws["focus_minutes"] and self._started.get(workspace_id):
            self.focus_stop_requested.emit()
        self._started.pop(workspace_id, None)
        self.sync_workspaces()

    def adopt_suggestions(self, workspace_id):
        """Take over what was found on this PC for an empty workspace."""
        ws = workspace_store.get_workspace(workspace_id, self._db)
        if ws is None:
            return
        for kind, name, target in self.suggestions_for(ws):
            if kind == "focus":
                workspace_store.set_link(workspace_id, ws["project_id"], ws["track_time"], target, self._db)
            else:
                workspace_store.add_item(workspace_id, kind, name, target, self._db)
        self.refresh()

    def is_active(self, workspace_id):
        return workspace_id in self._started

    def edit_workspace(self, workspace_id):
        dialog = WorkspaceDialog(workspace_id, self._db, self)
        dialog.exec()
        if dialog.deleted:
            self._started.pop(workspace_id, None)
        self.refresh()

    def new_workspace(self):
        name, ok = QInputDialog.getText(self, tr("Neuer Workspace"), tr("Name (z. B. Streaming):"))
        if ok and name.strip():
            new_id = workspace_store.add_workspace(name.strip(), self._db)
            if new_id:
                self.refresh()
                self.edit_workspace(new_id)

    def quick_create(self, kind, title=None):
        """Create a task / project / idea from Home and open it. Returns (kind, id) or None."""
        if kind == "project" and title is None:
            from ...features.projects.dialog import ProjectDialog
            dialog = ProjectDialog(None, self._db, self)
            if not dialog.exec() or not dialog.saved_id:
                return None
            item_id = dialog.saved_id
        else:
            if title is None:
                prompt = {"task": tr("Neue Aufgabe für heute:"), "idea": tr("Neue Idee")}[kind]
                title, ok = QInputDialog.getText(self, tr("Neu"), prompt)
                if not ok or not title.strip():
                    return None
            if kind == "task":
                item_id = task_store.add_task(title, self._db, due_date=today())
            elif kind == "idea":
                item_id = content_store.add_idea(self._db, title=title.strip())
            else:
                item_id = project_store.add_project(title, self._db)
        self.refresh_overview()
        self.open_item_requested.emit(kind, item_id)
        return kind, item_id

    def run_command(self, command):
        if command.kind in NAV_KINDS:
            self._remember(command)
        if command.kind.startswith("create_"):
            self.quick_create(command.kind[len("create_"):], command.target)
            return
        if command.kind in ITEM_KINDS:
            self.open_item_requested.emit(command.kind, command.target)
            return
        if command.kind == "feature":
            self.feature_requested.emit(command.target)
            return
        if command.kind == "workspace":
            self.start_workspace(command.target)
            return
        error = launch.launch_item(command.kind, command.target)
        if error:
            QMessageBox.warning(self, tr("Konnte nicht öffnen"), error)

    def focus_command_bar(self):
        self.dismiss_greeting()
        self.command_bar.focus_bar()

    def show_greeting(self, greeting, quote):
        self._esc.setEnabled(True)
        self.greeting_overlay.present(greeting, quote)

    def dismiss_greeting(self):
        self.greeting_overlay.dismiss()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.greeting_overlay.reposition()
        columns = COLUMNS if self.width() >= NARROW else 2
        side, top = self._margins()
        if self._content.contentsMargins().left() != side:
            self._content.setContentsMargins(side, top, side, top)
        if columns != self._columns:                 # narrow window: two workspace cards per row
            self._columns = columns
            # narrow window: the command bar gets its own line
            self.header.removeWidget(self.command_bar)
            if columns < COLUMNS:
                self.header.addWidget(self.command_bar, 1, 0, 1, 3, Qt.AlignCenter)
            else:
                self.header.addWidget(self.command_bar, 0, 1, Qt.AlignCenter)
            for c in range(COLUMNS):
                self.grid.setColumnStretch(c, 1 if c < columns else 0)
            if self.cards:
                self.refresh()

    # --- live updates ------------------------------------------------------------------
    def _commands(self):
        commands = build_commands(workspace_store.list_workspaces(self._db),
                                  launcher_store.list_launchers(self._db),
                                  command_features())
        return commands + item_commands(project_store.list_projects(self._db, archived=None),
                                        task_store.list_tasks(self._db),
                                        events=event_store.list_events(self._db), others=self._other_items())

    def _other_items(self):
        """(kind, word, title, id, text) of the smaller modules, for the global search."""
        db = self._db
        rows = [("idea", tr("Idee"), i["title"], i["id"], i["description"])
                for a in (False, True) for i in content_store.list_ideas(db, archived=a)]
        rows += [("file", tr("Datei"), f["name"], f["id"], f["note"]) for f in file_store.list_files(db, limit=5000)]
        rows += [("post", tr("Beitrag"), p["title"], p["id"], p.get("caption") or "") for p in post_store.list_posts(db)]
        return rows

    def _remember(self, command):
        recent = [r for r in settings_store.get(RECENT_KEY, [], self._db)
                  if r[2:4] != [command.kind, command.target]]
        recent.insert(0, [command.label, command.name, command.kind, command.target])
        settings_store.set(RECENT_KEY, recent[:RECENT_MAX], self._db)

    def _recent_commands(self):
        """Recently run commands that still exist (deleted items drop out)."""
        alive = {(c.kind, c.target) for c in self._commands()}
        return [Command(label, name, kind, target)
                for label, name, kind, target in settings_store.get(RECENT_KEY, [], self._db)
                if (kind, target) in alive]

    def _update_statuses(self, stats=None):
        stats = stats or self._monitor.latest
        free = stats["disk_free_gb"] if stats else None
        for card in self.cards.values():
            card.update_status(free)

    def _check_running(self, result):
        """Keep "Läuft" honest: if a workspace has .exe apps and none of them is
        running any more (after a short grace period), it is no longer active."""
        running = result.get("running_exes", set())
        now = time.monotonic()
        for ws_id, started in list(self._started.items()):
            card = self.cards.get(ws_id)
            if card is None:
                continue
            exes = [i["path"].lower() for i in card.workspace["items"]
                    if i["kind"] == "app" and i["path"].lower().endswith(".exe")]
            if exes and now - started > START_GRACE_S and not any(e in running for e in exes):
                del self._started[ws_id]
                if not (self._run and self._run[0] == ws_id):     # its time still runs: stays active
                    card.set_active(False)

    def _tick_clock(self):
        now = datetime.now()
        self.clock.setText(f"{dates.WEEKDAYS_SHORT[now.weekday()]} {now:%d.%m.}   {now:%H:%M}")
