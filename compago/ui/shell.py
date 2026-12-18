"""The app shell after onboarding: rail on the left, Home or a feature page on the right.

Features come from the registry in compago/features (one rail icon + one page each).
The shell owns the live monitors; they only feed Home, so they only run while Home
is on screen and the window isn't minimized.
"""

import time
from datetime import datetime

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QHBoxLayout, QStackedWidget, QWidget

from ..features import FEATURES, ITEM_FEATURE, rail_features
from ..core import dates, user_settings
from ..system.gpu import GpuMonitor
from ..system.monitor import SystemMonitor
from ..system.network import NetworkMonitor
from ..system.processes import ProcessMonitor
from . import live, motion, theme
from .glass import GlassFrame, find_backdrop
from .home import HomeView
from .notifier import Notifier, Toast
from .rail import Rail
from ..storage import database, notification_store, undo
from compago.i18n import tr

HOME = "home"
LIGHT_PAGES = False      # v0.68 "Ruhe": no colour wash over a page's cards


class LazyPages(dict):
    """{feature id: page}. A page is created on first access (pages["notes"], .get, in)."""

    def __init__(self, create):
        super().__init__()
        self._create = create
        self._ids = [f.id for f in FEATURES]

    def __missing__(self, key):
        if key not in self._ids:
            raise KeyError(key)
        page = self._create(key)
        self[key] = page
        return page

    def get(self, key, default=None):
        return self[key] if key in self._ids else default

    def __contains__(self, key):
        return key in self._ids

    def created(self, key):
        """The page if it was already built, else None (never builds it)."""
        return dict.get(self, key)


class AppShell(QWidget):
    reset_profile_requested = Signal()
    security_requested = Signal()
    lock_requested = Signal()
    restart_requested = Signal()                 # a new language (Einstellungen → Allgemein)
    settings_changed = Signal(dict)              # Einstellungen changed (main window applies them)
    history_changed = Signal(bool, bool)         # can go back / forward (title bar ‹ ›, Phase 50)

    def __init__(self, db_path=None, parent=None):
        super().__init__(parent)
        self.setObjectName("dashboard")                 # background colour from the stylesheet
        self.setAttribute(Qt.WA_StyledBackground)

        self.monitor = SystemMonitor(self)
        self.gpu_monitor = GpuMonitor(self)
        self.process_monitor = ProcessMonitor(self)
        self.network_monitor = NetworkMonitor(self)

        from ..core import user_settings
        # Phase 55: retired areas only when "Frühere Bereiche" is on (needs a restart)
        self.rail_features = rail_features()
        self.rail = Rail(self.rail_features)
        self.rail.view_requested.connect(self.show_view)
        self.rail.reset_profile_requested.connect(self.reset_profile_requested.emit)
        self.rail.security_requested.connect(self.security_requested.emit)
        self.rail.lock_requested.connect(self.lock_requested.emit)
        self.rail.customize_requested.connect(self.customize_rail)
        self.rail.settings_requested.connect(lambda: self.show_view("settings"))

        self.home = HomeView(self.monitor, self.gpu_monitor, self.process_monitor, db_path,
                             network_monitor=self.network_monitor)
        self.home.feature_requested.connect(self.show_view)
        self.home.open_item_requested.connect(self.open_item)
        self.views = QStackedWidget()
        self.views.addWidget(self.home)

        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        # v0.67.5: the rail floats over a slot of its docked width, so it can open over the
        # page while the mouse is on it without pushing the page aside
        self.rail_slot = QWidget()
        self.rail_slot.setFixedWidth(self.rail.width())
        self.rail.docked_width_changed.connect(self.rail_slot.setFixedWidth)
        row.addWidget(self.rail_slot)
        row.addWidget(self.views, 1)
        self.rail.setParent(self)
        self.rail.raise_()

        # Ctrl+K: jump to Home and type a command, from anywhere in the app
        shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        shortcut.activated.connect(self._command_shortcut)
        # Reminders and alerts: checked once a minute, shown as a toast + on the Mitteilungen page
        self._db_path = db_path
        self.notifier = Notifier(db_path, self)
        self.toast = None
        self.notifier.created.connect(self._notification_created)
        self._shown_stamp = {}                      # page -> database stamp when last filled
        self._previous = HOME                       # the page before the current one
        self._return_to = HOME                      # where to go back after a focus session

        # Feature pages are built the first time they are needed (startup stays fast with
        # 20+ features). Focus and Zeit are built now: their timers may still be running.
        self.pages = LazyPages(self._create_page)
        for key in self.EAGER_PAGES:
            if key in self.pages:
                self.pages[key]
        # Home's workspaces start and stop focus sessions and the timer (Phase 34)
        self.home.focus_start_requested.connect(lambda project, minutes: self.pages["focus"].start(project, minutes))
        self.home.focus_stop_requested.connect(self._stop_focus)
        self.home.time_changed.connect(lambda: self.pages["time"].refresh())

        self.apply_rail_prefs()

        # Alt+←/→: through the visited pages. Ctrl+1…9: the first pages of the rail.
        # Ctrl+Z (outside text fields): bring the last deleted task or note back. F1: all shortcuts.
        self._visited, self._position = [HOME], 0
        for keys, slot in [("Alt+Left", lambda: self.go(-1)), ("Alt+Right", lambda: self.go(1)),
                           ("Ctrl+Z", self.undo), ("F1", self.show_shortcuts)] + [
                (f"Ctrl+{n}", lambda n=n: self._nth_page(n)) for n in range(1, 10)]:
            QShortcut(QKeySequence(keys), self).activated.connect(slot)

        # Ctrl+,: Einstellungen (like most apps)
        QShortcut(QKeySequence("Ctrl+,"), self).activated.connect(lambda: self.show_view("settings"))
        # v0.65.6: the sidebar with names, remembered (like View → Show Sidebar on the Mac)
        QShortcut(QKeySequence("Ctrl+Alt+S"), self).activated.connect(
            lambda: self.rail.set_expanded(not self.rail.expanded))
        from ..storage import settings_store
        self.rail.set_expanded(bool(settings_store.get("rail_expanded", False, self._db_path)), animate=False)
        self.rail.expanded_changed.connect(
            lambda on: settings_store.set("rail_expanded", on, self._db_path))

        # Ctrl+I: write down an idea, from anywhere (Phase 55: the Inbox is gone; ideas are the place)
        capture = QShortcut(QKeySequence("Ctrl+I"), self)
        capture.activated.connect(self.quick_capture)

    def load(self, profile):
        if not self.notifier.timer.isActive():
            self.notifier.start()
        self._set_unread(notification_store.unread_count(self._db_path))
        name = (profile or {}).get("name") or ""
        self.rail.set_name(name)
        self.home.load(name)
        prefs = user_settings.load(self._db_path)
        self.rail.set_avatar_color(prefs["avatar_color"])
        start = HOME if self._loaded_once else prefs["start_page"]    # the start page: once per launch
        self._loaded_once = True
        self.show_view(start if start in self.pages else HOME)

    _travelling = False
    _loaded_once = False

    def go(self, step):
        """Back (-1) or forward (+1) through the visited pages."""
        target = self._position + step
        if 0 <= target < len(self._visited):
            self._position = target
            self._emit_history()
            self._travelling = True
            try:
                self.show_view(self._visited[target])
            finally:
                self._travelling = False

    def _emit_history(self):
        self.history_changed.emit(self._position > 0, self._position < len(self._visited) - 1)

    def _nth_page(self, n):
        keys = self.rail.visible_keys()
        if n <= len(keys):
            self.show_view(keys[n - 1])

    def undo(self):
        restored = undo.restore_last(self._db_path)
        if restored:
            title, item_type, item_id = restored
            page = self.views.currentWidget()
            (self.home.refresh_overview if page is self.home else page.refresh)()
            self._notification_created({"id": 0, "category": "system", "title": tr("Wiederhergestellt"), "body": title,
                                        "item_type": item_type, "item_id": item_id})
        return restored

    def show_shortcuts(self):
        from .shortcuts import ShortcutsDialog
        ShortcutsDialog(self).exec()

    EAGER_PAGES = ("focus", "time")
    REFRESH_WHEN_NEW = ("files", "system", "appearance")   # these do not load in __init__
    # Pages that show only database content (and the date): shown again with nothing
    # written in between and on the same day, their lists are not rebuilt.
    # (A rebuild costs 20–150 ms – a visible hitch at the start of the page transition.)
    # v0.68.1 (Kilian: "ekliger Motion-Delay, wenn man lange nicht auf der Seite war"): they used
    # to count as old after every minute, so every page not seen for a minute was rebuilt on the
    # click – Projekte 150 ms, Aufgaben 100 ms before anything moved. None of them shows the time
    # of day, so the day is enough; only Home ("in 20 Min") still goes by the minute. Verlauf,
    # Mitteilungen and Zeit show only stored data too and were rebuilt on EVERY click (35–70 ms).
    CACHED_PAGES = {HOME, "tasks", "projects", "calendar", "ideas", "planner", "analytics",
                    "history", "notifications", "time"}
    MINUTE_PAGES = {HOME}

    def _create_page(self, key):
        """Build one feature page and connect it to the rest of the app."""
        feature = next(f for f in FEATURES if f.id == key)
        page = feature.factory(self._db_path)
        self.views.addWidget(page)
        if hasattr(page, "open_requested"):
            page.open_requested.connect(self.open_item)
        if hasattr(page, "attach_monitors"):
            page.attach_monitors(self.monitor, self.gpu_monitor, self.process_monitor, self.network_monitor)
        if key == "notifications":
            page.unread_changed.connect(self._set_unread)
        if hasattr(page, "feature_requested"):           # any page may send the user to another area
            page.feature_requested.connect(self.show_view)
        if hasattr(page, "assistant_request"):           # v0.69.0: the KI-Chat acts in the app
            page.assistant_request.connect(self.carry_out)
        if key == "focus":
            page.started.connect(self._focus_started)
            page.stopped.connect(self._focus_stopped)
            page.notification.connect(self._notification_created)
            page.tick.connect(self.home.set_focus)
        if key == "settings":
            page.security_requested.connect(self.security_requested.emit)
            page.lock_requested.connect(self.lock_requested.emit)
            page.reset_profile_requested.connect(self.reset_profile_requested.emit)
            page.restart_requested.connect(self.restart_requested.emit)
            page.customize_rail_requested.connect(self.customize_rail)
            page.settings_changed.connect(self._settings_changed)
            page.profile_changed.connect(self._profile_changed)
        if key == "time":
            page.tick.connect(self.home.set_timer)
            page.refresh()                      # a timer from before a restart shows up again
        return page

    def _stamp(self, key=None):
        clock = int(time.time() // 60) if key in self.MINUTE_PAGES else dates.today()
        return database.change_stamp(self._db_path), clock

    def _outdated(self, key):
        """False only for a cached page whose data cannot have changed since it was shown."""
        return key not in self.CACHED_PAGES or self._shown_stamp.get(key) != self._stamp(key)

    def current_key(self):
        if self.views.currentWidget() is self.home:
            return HOME
        return next((k for k, page in self.pages.items() if page is self.views.currentWidget()), HOME)

    # v0.65.1: every page has its colour, like Apple's apps (Calendar red, Notes yellow …). Its cards are
    # lit softly in it; buttons, the rail and the dot field stay Compago sage. "accent" = the sage itself.
    # v0.68 "Ruhe": pages are no longer washed in their colour (LIGHT_PAGES off); the colours stay
    # for the content that means them.
    PAGE_COLORS = {"ideas": "#FFD60A", "planner": "#FF9F0A", "files": "#64D2FF", "tools": "#BF5AF2",
                   "projects": "#0A84FF", "tasks": "#66D4CF", "calendar": "#FF453A", "focus": "#5E5CE6",
                   "analytics": "accent", "youtube": "#FF453A", "time": "#40C8E0", "backup": "#30D158",
                   "quickstart": "accent", "appearance": "accent", "notes": "#FFD60A", "graph": "accent"}

    def _light_page(self, key, page):
        """Wash the page's outer cards (not cards inside cards) in its colour."""
        color = self.PAGE_COLORS.get(key) if LIGHT_PAGES else None
        if not color or getattr(page, "_lit", False):
            return
        page._lit = True
        if color == "accent":
            from .dot_field import vivid
            color = vivid(theme.ACCENT_HEX)
        for frame in page.findChildren(GlassFrame):
            parent, inner = frame.parentWidget(), False
            while parent is not None and parent is not page:
                if isinstance(parent, GlassFrame):
                    inner = True
                    break
                parent = parent.parentWidget()
            if not inner and frame.wash is None:
                frame.set_wash(color, 0.6)

    def show_view(self, key):
        self._last_input = time.monotonic()        # a page change counts as acting (no prewarm right after)
        changed = key != self.current_key()
        if changed:
            self._previous = self.current_key()
            if not self._travelling:
                del self._visited[self._position + 1:]
                self._visited.append(key)
                del self._visited[:-50]
                self._position = len(self._visited) - 1
                self._emit_history()
        built = key in self.pages and self.pages.created(key) is not None
        page = self.pages.get(key)
        if page is None:
            key, page = HOME, self.home
            if self._outdated(HOME):
                self.home.refresh_overview()    # tasks/projects/notes may have changed
        elif (built and self._outdated(key)) or (not built and key in self.REFRESH_WHEN_NEW):
            page.refresh()                  # data may have changed elsewhere (a new page just loaded it)
        if key in self.CACHED_PAGES:
            self._shown_stamp[key] = self._stamp(key)
        self._light_page(key, page)
        motion.glide_groups(page)
        self.views.setCurrentWidget(page)
        self.rail.set_current(key)
        if changed:
            motion.reveal(page)
        live.attach_all(page)                   # magnets for its buttons (Phase 33)
        backdrop = find_backdrop(self)
        if backdrop is not None:
            # Phase 33: the scene drifts on every page – a little smoother on Home, which has
            # less on it than a full task list (each drift step repaints every glass panel).
            backdrop.set_fps(theme.BACKDROP_FPS_HOME if key == HOME else theme.BACKDROP_FPS, key)
            backdrop.set_animated(True)
        if key in self.LIVE_VIEWS and self.isVisible():
            self.resume()
        else:
            self.pause()

    def open_item(self, item_type, item_id):
        """Show one item (project, task, note …) in the feature that owns it."""
        key = ITEM_FEATURE.get(item_type)
        page = self.pages.get(key)
        if page is None or item_id is None:
            return False
        self.show_view(key)
        page.open_item(item_id)
        return True

    def carry_out(self, request):
        """What the assistant did that only the window can do (ai_agent.Request): the creator allowed it."""
        kind, data = request.kind, request.data
        if kind == "focus":
            self.pages["focus"].start(data.get("project_id"), data.get("minutes"))
        elif kind == "stop_focus":
            self._stop_focus()
        elif kind == "page":
            self.show_view(data["key"])
        elif kind == "file":
            self.open_item("file", data["file_id"])
            if data.get("play"):
                self.pages["files"].open_selected(data["path"])

    FOCUS_KEEP = ("home", "focus", "notifications")
    LIVE_VIEWS = (HOME, "system")                   # pages that show live PC readings

    def _focus_started(self, distraction_free):
        self._return_to = self._previous if self._previous != "focus" else HOME
        if distraction_free:
            for key, btn in self.rail.buttons.items():
                btn.setVisible(key in self.FOCUS_KEEP)
            self.rail.divider.hide()
            for line in self.rail.group_lines:
                line.hide()

    def _stop_focus(self):
        if self.pages["focus"].is_running():
            self.pages["focus"].stop()

    def _focus_stopped(self):
        self.apply_rail_prefs()                     # the user's own rail again
        self.show_view(self._return_to)             # back to where you were before

    RAIL_KEY = "rail_prefs"

    def rail_prefs(self):
        from ..storage import settings_store
        return settings_store.get(self.RAIL_KEY, {}, self._db_path) or {}

    def apply_rail_prefs(self, prefs=None):
        from ..core import navigation
        pinned, rest = navigation.arrange([f.id for f in self.rail_features],
                                          self.rail_prefs() if prefs is None else prefs)
        self.rail.arrange(pinned, rest)

    def save_rail_prefs(self, prefs):
        from ..core import navigation
        from ..storage import settings_store
        prefs = {**prefs, "layout": navigation.LAYOUT}      # chosen now: belongs to this layout
        clean = navigation.clean(prefs, [f.id for f in self.rail_features])
        settings_store.set(self.RAIL_KEY, clean, self._db_path)
        self.apply_rail_prefs(clean)
        return clean

    def _settings_changed(self, prefs):
        self.rail.set_avatar_color(prefs["avatar_color"])
        self.settings_changed.emit(prefs)

    def _profile_changed(self):
        from ..storage import profile_store
        name = (profile_store.load_profile(self._db_path) or {}).get("name") or ""
        self.rail.set_name(name)
        self.home.load(name)

    def customize_rail(self):
        from .rail_dialog import RailDialog
        dialog = RailDialog(self.rail_features, self.rail_prefs(), self)
        if dialog.exec():
            self.save_rail_prefs(dialog.prefs())

    def _notification_created(self, row):
        self._set_unread(notification_store.unread_count(self._db_path))
        page = self.pages.created("notifications")
        if page is not None and self.views.currentWidget() is page:
            page.refresh()
        if not notification_store.prefs(self._db_path)["toast"]:
            return
        if user_settings.is_quiet(user_settings.load(self._db_path), datetime.now()):
            return                                  # quiet hours: kept on the Mitteilungen page only
        if self.toast is None:
            self.toast = Toast(self.window())
            self.toast.clicked.connect(self._toast_clicked)
        self.toast.present(row)

    def _toast_clicked(self, row):
        notification_store.mark_read(row["id"], self._db_path)
        self._set_unread(notification_store.unread_count(self._db_path))
        if row.get("item_type") and row.get("item_id"):
            self.open_item(row["item_type"], row["item_id"])
        else:
            self.show_view("notifications")

    def _set_unread(self, count):
        button = self.rail.buttons.get("notifications")
        if button is not None:
            button.setToolTip(tr("Mitteilungen – {count} ungelesen", count=count) if count else tr("Mitteilungen"))
        self.home.set_unread(count)

    def quick_capture(self):
        self.show_view("ideas")
        page = self.pages["ideas"]
        page.input.setFocus()
        page.input.selectAll()

    def _command_shortcut(self):
        self.show_view(HOME)
        self.home.focus_command_bar()

    # Readings (CPU/RAM/disk, GPU, process list) only run while Home can be seen.
    def resume(self):
        if self.current_key() not in self.LIVE_VIEWS:
            return
        self.monitor.sample()               # numbers right away
        self.monitor.start()
        self.gpu_monitor.start()
        self.process_monitor.start()
        self.network_monitor.start()

    def pause(self):
        self.monitor.stop()
        self.gpu_monitor.stop()
        self.process_monitor.stop()
        self.network_monitor.stop()

    def showEvent(self, event):
        self.resume()
        self._place_rail()
        if not getattr(self, "_prewarm", None):
            self.prewarm_costs = {}                       # page -> ms it took while idle
            self.freshen_costs = {}                       # page -> ms of its last rebuild while idle
            self._prewarm = QTimer(self)
            self._prewarm.setSingleShot(True)
            self._prewarm.timeout.connect(self._prewarm_next)
            self._prewarm.start(self.PREWARM_START_MS)
            self._listen(True)
        elif not self._prewarm.isActive():
            self._prewarm.start(self.PREWARM_GAP_MS)      # v0.68.1: hidden meanwhile (lock screen): go on

    # v0.67.13 (Kilian: "Motion-Verzögerung und Lags immer noch"): the first opening of a page
    # built it right then – 50–250 ms before its motion could start. The pages of the sidebar are
    # now built one by one while nobody touches the app, so a click only shows them.
    # v0.68.1: and afterwards they are kept fresh the same way. When something was written (a task
    # ticked off on Home …) or a new day began, a page that was built already is filled again while
    # nobody touches the app – not on the click that shows it, where it held the motion back.
    PREWARM_START_MS, PREWARM_GAP_MS, PREWARM_QUIET_MS = 2500, 250, 1500   # v0.67.15: quiet 0.9 → 1.5 s
    FRESH_CHECK_MS, FRESH_GAP_MS = 2000, 100       # how often a quiet app looks for stale pages

    def _to_build(self):
        return [k for k in self.rail.visible_keys()
                if k in self.pages and k not in self.REFRESH_WHEN_NEW and self.pages.created(k) is None]

    def stale_pages(self):
        """Built pages (Home too) whose lists are out of date and are not on screen."""
        current = self.current_key()
        built = [HOME] + [k for k in dict.keys(self.pages)]
        stale = [k for k in built if k in self.CACHED_PAGES and k != current and self._outdated(k)]
        # the pages visited last first: the ones the user most likely opens next
        recent = {k: i for i, k in enumerate(self._visited)}
        return sorted(stale, key=lambda k: -recent.get(k, -1))

    def _listen(self, on):
        """The app-wide filter that notes the last input: only while there is work to wait for.
        (Every event of the app goes through it – thousands while a list is built.)"""
        app = QGuiApplication.instance()
        if on and not self._listening:
            self._listening = True
            self._last_input = time.monotonic()        # unknown until now: count it as just now
            app.installEventFilter(self)
        elif not on and self._listening:
            self._listening = False
            app.removeEventFilter(self)

    _listening = False

    def _prewarm_next(self):
        if not self.isVisible():
            return                                     # hidden (lock screen …): showEvent goes on
        todo = self._to_build()
        stale = [] if todo else self.stale_pages()
        if not todo and not stale:
            self._listen(False)                        # nothing to do: look again in a while
            self._prewarm.start(self.FRESH_CHECK_MS)
            return
        self._listen(True)
        quiet = (time.monotonic() - getattr(self, "_last_input", 0.0)) * 1000 >= self.PREWARM_QUIET_MS
        if motion.busy() or not quiet or QGuiApplication.mouseButtons() != Qt.NoButton:
            self._prewarm.start(self.PREWARM_GAP_MS * 2)     # the user acts or something moves: later
            return
        key = (todo or stale)[0]
        started = time.perf_counter()
        if todo:
            page = self.pages[key]
        else:
            page = self.home if key == HOME else self.pages[key]
            (self.home.refresh_overview if key == HOME else page.refresh)()
        self._bake(page)
        if key in self.CACHED_PAGES:
            self._shown_stamp[key] = self._stamp(key)      # just filled: the next show needs no refresh
        (self.prewarm_costs if todo else self.freshen_costs)[key] = (time.perf_counter() - started) * 1000
        self._prewarm.start(self.PREWARM_GAP_MS if todo else self.FRESH_GAP_MS)

    def _bake(self, page):
        """Style, lay out and paint a page once off screen: its next real show is then only a show."""
        page.resize(self.views.size())
        page.ensurePolished()
        if page.layout() is not None:
            page.layout().activate()
        from . import pills
        pills.apply_within(page)
        from PySide6.QtGui import QPixmap
        scratch = QPixmap(page.size() * page.devicePixelRatioF())
        scratch.setDevicePixelRatio(page.devicePixelRatioF())
        page.render(scratch)

    def prewarm_done(self):
        """True when every sidebar page that can be built ahead was built (tools/page_report.py)."""
        return not self._to_build()

    _INPUT_EVENTS = (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.Wheel, QEvent.KeyPress)

    def eventFilter(self, obj, event):
        try:
            if event.type() in self._INPUT_EVENTS:
                self._last_input = time.monotonic()
        except RuntimeError:                          # never let an exception out of a Qt override
            pass
        return False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_rail()

    def _place_rail(self):
        self.rail.move(0, 0)
        self.rail.setFixedHeight(self.height())
        self.rail.raise_()

    def hideEvent(self, event):
        self.pause()
