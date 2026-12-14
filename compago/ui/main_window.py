"""Main window of Compago.

Layers (Liquid Glass):
  Backdrop (animated dark scene, ui/glass.py) – the window's central widget
  └── screens (QStackedWidget, transparent)
        1. welcome – a glass card hosting the onboarding
        2. shell   – rail + Home (Workspaces) / feature pages
        3. lock    – password card (only when an app password is set; Ctrl+L locks)
New users see the welcome/onboarding; returning users go straight to Home
(after the lock screen, if they set a password).
"""

from datetime import datetime

from PySide6.QtCore import QEasingCurve, QEvent, QProcess, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QMainWindow, QMenu, QStackedWidget, QVBoxLayout,
                               QWidget)

from .. import APP_NAME, version_label
from ..core import user_settings
from ..system import idle
from ..system.recording_guard import RecordingGuard
from ..storage import auth_store, profile_store, settings_store
from . import brand, glass, live, theme
from .glass import Backdrop, GlassFrame
from .dot_field import DotField
from .lock_screen import LockScreen
from . import titlebar
from .onboarding import OnboardingFlow
from .overlay import DesktopOverlay
from .security_dialog import RecoveryKeyDialog, SecurityDialog
from .shell import AppShell
from .titlebar import TitleBar
from compago.i18n import tr



class MainWindow(QMainWindow):
    def __init__(self, db_path=None):
        """`db_path`: database file; None = COMPAGO_DB or the default in %APPDATA%."""
        super().__init__()
        self._db_path = db_path
        # Closing really frees the window (and all its glass panels and timers),
        # instead of leaving it for Python's shutdown to clean up in random order.
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(APP_NAME)
        self.resize(1440, 900)
        self.setMinimumSize(640, 560)          # v0.67.1: Snap in thirds on Full HD
        # Phase 50: our own black title bar instead of the grey Windows one (Snap etc. stay,
        # see ui/titlebar.py)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self._frame_installed = False
        # the saved appearance (Darstellung) is applied before any widget is built
        from . import appearance
        saved, custom = appearance.load(db_path)
        appearance.apply(saved, None, custom)
        # v0.66.0 (P6): "System" follows the system's light / dark switch while Compago runs
        from PySide6.QtGui import QGuiApplication
        hints = QGuiApplication.styleHints()
        if hasattr(hints, "colorSchemeChanged"):
            hints.colorSchemeChanged.connect(lambda _scheme: self._follow_system_look(db_path))
        # Phase 53 Matt-Glas: a see-through window must be made so before it is created;
        # switching the style later takes effect at the next start
        self.see_through = theme.SEE_THROUGH and titlebar.see_through_supported()
        # Phase 53c: a transparent window background, so the corners can be cut round
        # v0.54.1: not with Matt-Glas: there the frosted desktop is drawn by Windows (with its own
        # round corner), and a second, rounder corner of ours inside it looked broken
        self.rounded = titlebar.native_frames() and bool(theme.WINDOW_RADIUS) and not self.see_through
        if self.see_through or self.rounded:
            self.setAttribute(Qt.WA_TranslucentBackground, True)
        glass.WINDOW_SEE_THROUGH = self.see_through
        glass.WINDOW_ROUNDED = self.rounded
        self.setStyleSheet(theme.STYLESHEET)
        icon = brand.app_icon()                       # taskbar and title bar: the Compago mark
        self.setWindowIcon(icon)
        QApplication.instance().setWindowIcon(icon)   # dialogs too, in the current accent

        # One backdrop behind everything; every glass panel reads its blurred copy.
        self.backdrop = Backdrop()
        self.setCentralWidget(self.backdrop)
        self.screens = QStackedWidget()
        layers = QVBoxLayout(self.backdrop)
        layers.setContentsMargins(0, 0, 0, 0)
        layers.setSpacing(0)
        self.titlebar = TitleBar(self)
        layers.addWidget(self.titlebar)
        layers.addWidget(self.screens)
        # v0.54.2 (developer: "ein kleines v.- unten in die ecke damit man sieht welche version man hat")
        self.version_tag = QLabel(version_label(), self.backdrop)
        self.version_tag.setObjectName("versionTag")
        self.version_tag.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.version_tag.adjustSize()

        self.welcome = self._build_welcome()
        self.shell = AppShell(db_path)
        self.shell.reset_profile_requested.connect(self.show_onboarding)
        self.home = self.shell.home
        self.pages = self.shell.pages            # feature pages by id (e.g. "youtube_pipeline")
        self.shell.security_requested.connect(self.open_security)
        self.shell.lock_requested.connect(self.lock)
        self.shell.restart_requested.connect(self.restart_app)
        self.shell.history_changed.connect(self.titlebar.set_history)
        self.titlebar.back_requested.connect(lambda: self._navigate(-1))
        self.titlebar.forward_requested.connect(lambda: self._navigate(1))
        self.lock_screen = LockScreen(db_path)
        self.lock_screen.unlocked.connect(self._unlock)
        self.lock_screen.recovered.connect(self._recovered)
        self.screens.addWidget(self.welcome)
        self.screens.addWidget(self.shell)
        self.screens.addWidget(self.lock_screen)
        self._before_lock = None                 # the screen to return to after unlocking
        self.security_dialog = self.recovery_dialog = None
        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(self.lock)
        # Phase 46: F11 switches full screen on and off (also on the lock screen)
        self._was_maximized = False
        fullscreen = QShortcut(QKeySequence(Qt.Key_F11), self)
        fullscreen.setContext(Qt.ApplicationShortcut)
        fullscreen.activated.connect(self.toggle_fullscreen)
        # Einstellungen (Phase 38): auto lock after idle time, close to the notification area
        self.prefs = user_settings.load(db_path)
        self.shell.settings_changed.connect(self._prefs_changed)
        self._quitting = False
        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(15_000)               # one cheap Windows call every 15 s
        self.idle_timer.timeout.connect(self.check_idle)
        self.idle_timer.start()
        live.attach_all(self)                    # magnetic push buttons everywhere (Phase 33)
        # Phase 48/49: Desktop-Overlay and Aufnahme-Wächter (both follow Einstellungen → Allgemein)
        self.overlay = None
        self.guard = RecordingGuard(self.prefs, self)
        self.guard.alert.connect(self.shell.notifier.notify)
        self.guard.status.connect(self._recording_status)
        self._recording_text = ""
        from .update_panel import check_on_start          # Phase 59: a newer version → one notification
        self._update_timer = check_on_start(self, db_path)
        QTimer.singleShot(12000, lambda: _youtube_daily(db_path))   # v0.59: the history grows by itself

        profile = profile_store.load_profile(db_path)
        if auth_store.has_password(db_path):
            self.lock()                          # unlocking then opens Home or the onboarding
            self._before_lock = None
        elif profile:
            self.show_app()
        else:
            self.show_onboarding()

    def _build_welcome(self):
        """The first start as a split screen: the questions on the left, on the right a preview of
        the numbers Compago follows, drawn in dots (v0.64.2 → v0.64.4, unslop pass 12.12.2026)."""
        page = QWidget()
        page.setObjectName("startPage")
        page.setAttribute(Qt.WA_StyledBackground)
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        left = QWidget()
        left.setObjectName("startPanel")
        column = QVBoxLayout(left)
        column.setContentsMargins(64, 32, 64, 32)
        column.setSpacing(0)
        self.wordmark = brand.Wordmark(mark_size=24, vertical=False, name="brandSmall")
        column.addWidget(self.wordmark, 0, Qt.AlignLeft)
        column.addStretch(1)
        self.onboarding = OnboardingFlow(self._db_path)
        self.onboarding.setMaximumWidth(400)
        self.onboarding.pulse_requested.connect(self.backdrop.pulse)
        self.onboarding.finished.connect(self.show_app)
        self.onboarding.recovery_key_created.connect(self._show_recovery_key)
        self.onboarding.restart_requested.connect(self.restart_app)
        column.addWidget(self.onboarding)
        column.addStretch(1)
        foot = QHBoxLayout()
        self.tagline = QLabel(tr("Deine Daten bleiben auf diesem PC"))
        self.tagline.setObjectName("startFoot")
        foot.addWidget(self.tagline)
        foot.addStretch()
        language = self.onboarding.language_box          # quiet, bottom right of the column
        language.setObjectName("startLanguage")
        foot.addWidget(language)
        column.addLayout(foot)
        row.addWidget(left, 9)

        self.dot_field = DotField()
        row.addWidget(self.dot_field, 11)
        return page

    def show_onboarding(self):
        """First start, or "Profil neu einrichten" (answers prefilled)."""
        self.onboarding.start(profile_store.load_profile(self._db_path))
        self.screens.setCurrentWidget(self.welcome)
        self.backdrop.set_animated(False)        # v0.64.2: the start page is opaque, nothing to animate
        self._enter_welcome()

    def _enter_welcome(self):
        """v0.64.4: one entrance – the form fades and rises 20 px, slowly while the preview widgets build up."""
        self.dot_field.play()
        if theme.REDUCED_MOTION:
            return
        effect = QGraphicsOpacityEffect(self.onboarding)
        self.onboarding.setGraphicsEffect(effect)
        anim = QVariantAnimation(self)
        anim.setDuration(1400)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutQuint)
        anim.valueChanged.connect(lambda v: (effect.setOpacity(v),
                                             self.onboarding.setContentsMargins(0, round(20 * (1 - v)), 0, 0)))
        anim.finished.connect(lambda: self.onboarding.setGraphicsEffect(None))   # no effect left behind
        anim.start(QVariantAnimation.DeleteWhenStopped)

    # ---------------------------------------------------------------- lock
    def is_locked(self):
        return self.screens.currentWidget() is self.lock_screen

    def lock(self):
        """Show the lock screen (Ctrl+L). Without a password there is nothing to lock."""
        if self.is_locked() or not auth_store.has_password(self._db_path):
            return
        current = self.screens.currentWidget()
        self._before_lock = current if current is not self.lock_screen else None
        if current is self.shell:
            self.shell.pause()
        for dialog in (self.security_dialog, self.recovery_dialog):
            if dialog is not None and dialog.isVisible():
                dialog.reject()
        self.screens.setCurrentWidget(self.lock_screen)
        if self.overlay is not None:
            self.overlay.stop()
        self.backdrop.set_fps(theme.BACKDROP_FPS_START)
        self.backdrop.set_animated(True)
        self.lock_screen.start()

    def _unlock(self):
        target, self._before_lock = self._before_lock, None
        if target is self.welcome:
            self.screens.setCurrentWidget(self.welcome)
        elif target is self.shell or profile_store.load_profile(self._db_path):
            self.show_app()
        else:
            self.show_onboarding()

    def _recovered(self):
        """Unlocked with the recovery key: the password is gone, offer to set a new one."""
        self._unlock()
        self.open_security()

    def open_security(self):
        self.security_dialog = SecurityDialog(self._db_path, self)
        self.security_dialog.finished.connect(self._security_closed)
        self.security_dialog.open()

    def _security_closed(self):
        page = self.shell.pages.created("settings")
        if page is not None:
            page.refresh_security()

    # ---------------------------------------------------------------- Einstellungen
    def _prefs_changed(self, prefs):
        self.prefs = prefs
        self.apply_helpers()

    def apply_helpers(self):
        """Overlay and recording guard as the settings say. The overlay hides while locked
        (it shows your tasks)."""
        want_overlay = self.prefs["overlay"] and not self.is_locked()
        if want_overlay:
            if self.overlay is None:
                self.overlay = DesktopOverlay(self._db_path)
                self.overlay.closed_by_user.connect(self._overlay_closed)
            if not self.overlay.isVisible():
                self.overlay.start()
            self.overlay.set_recording(self._recording_text)
        elif self.overlay is not None and self.overlay.isVisible():
            self.overlay.stop()
        self.guard.settings = dict(self.prefs)
        if self.prefs["guard"]:
            if not self.guard.timer.isActive():
                self.guard.start()
        elif self.guard.timer.isActive():
            self.guard.stop()

    def stop_helpers(self):
        self.guard.stop()
        if self.overlay is not None:
            self.overlay.stop()
            self.overlay.close()

    def _overlay_closed(self):
        self.prefs = user_settings.save("overlay", False, self._db_path)
        page = self.shell.pages.created("settings")
        if page is not None and hasattr(page, "refresh_general"):
            page.settings = dict(self.prefs)
            page.refresh_general()

    def _recording_status(self, text):
        self._recording_text = text
        if self.overlay is not None:
            self.overlay.set_recording(text)

    def check_idle(self, idle_seconds=None):
        """Auto lock: no input on the PC for the chosen minutes (needs a password)."""
        minutes = self.prefs["auto_lock_min"]
        if not minutes or self.is_locked() or not auth_store.has_password(self._db_path):
            return False
        idle_seconds = idle.seconds() if idle_seconds is None else idle_seconds
        if idle_seconds is not None and idle_seconds >= minutes * 60:
            self.lock()
            return True
        return False

    def quit_app(self):
        self._quitting = True
        self.stop_helpers()
        self.close()
        QApplication.quit()

    def restart_app(self):
        """Start a fresh Compago (the new language is read at start), then quit this one."""
        from ..system.app_path import start_command, start_folder      # also as installed Compago.exe
        program, *arguments = start_command()
        started = QProcess.startDetached(program, arguments, start_folder())
        if started[0] if isinstance(started, tuple) else started:
            self.quit_app()

    def _navigate(self, step):
        if self.screens.currentWidget() is self.shell:
            self.shell.go(step)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_version_tag()
        if hasattr(self, "dot_field"):
            self.dot_field.setVisible(self.width() >= 880)      # narrow window: only the questions

    def _place_version_tag(self):
        """Bottom right, inside the round window corner, above every page."""
        tag = self.version_tag
        tag.adjustSize()
        inset = 8 + glass.window_radius(self) // 2
        tag.move(self.backdrop.width() - tag.width() - inset, self.backdrop.height() - tag.height() - 6)
        tag.raise_()

    # --- own title bar (Phase 50) --------------------------------------------------
    def showEvent(self, event):
        super().showEvent(event)
        if not self._frame_installed:
            self._frame_installed = True
            titlebar.install_frame(self, self.see_through, own_corners=self.rounded)
        self.titlebar.window_state_changed()
        self._place_version_tag()

    def _follow_system_look(self, db_path):
        from . import appearance
        try:
            saved, custom = appearance.load(db_path)
            if saved["preset"] == "system":
                appearance.apply(saved, self, custom)
        except Exception:                      # never let an exception out of a Qt signal (PySide)
            pass

    def nativeEvent(self, event_type, message):
        handled = titlebar.native_event(self, self.titlebar, bytes(event_type), message)
        return handled if handled is not None else super().nativeEvent(event_type, message)

    def toggle_fullscreen(self):
        """F11: full screen on / off; leaving it returns to maximized if the window was."""
        # Own flag: a frameless window that fills the screen when maximized is also reported
        # as "full screen" by Qt, so isFullScreen() alone cannot tell F11 from □ (Phase 50).
        if self.in_fullscreen():
            self._fullscreen = False
            self.showMaximized() if self._was_maximized else self.showNormal()
        else:
            self._was_maximized = self.isMaximized()
            self._fullscreen = True
            self.showFullScreen()
        self.titlebar.window_state_changed()

    def in_fullscreen(self):
        return self.__dict__.get("_fullscreen", False) and self.isFullScreen()

    def show_from_tray(self):
        if self.in_fullscreen():                 # back from the tray stays full screen
            self.show()
        else:
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def _tray_ready(self):
        tray = self.shell.notifier.tray()
        if tray is None:
            return None
        if tray.contextMenu() is None:
            menu = QMenu(self)
            menu.addAction(tr("Compago öffnen"), self.show_from_tray)
            menu.addSeparator()
            menu.addAction(tr("Beenden"), self.quit_app)
            tray.setContextMenu(menu)
            self._tray_menu = menu
            tray.activated.connect(lambda reason: self.show_from_tray() if reason in (
                tray.ActivationReason.Trigger, tray.ActivationReason.DoubleClick) else None)
        return tray

    def closeEvent(self, event):
        """With "Beim Schließen im Infobereich weiterlaufen": hide instead of quitting."""
        if self.prefs["close_to_tray"] and not self._quitting:
            tray = self._tray_ready()
            if tray is not None:
                event.ignore()
                self.hide()
                if not self.__dict__.get("_tray_hint_shown"):
                    self._tray_hint_shown = True
                    tray.showMessage(tr("Compago läuft weiter"), tr("Klick auf das Compago-Symbol holt es zurück. "
                                     "Rechtsklick → Beenden."), tray.MessageIcon.Information, 4000)
                return
        self.stop_helpers()
        super().closeEvent(event)

    def _show_recovery_key(self, key):
        self.recovery_dialog = RecoveryKeyDialog(key, self)
        self.recovery_dialog.open()

    def changeEvent(self, event):
        """Minimized: pause the backdrop and all live readings; restored: continue."""
        if event.type() == QEvent.WindowStateChange:
            if self.isMinimized():
                self.backdrop.pause()
                self.shell.pause()
            else:
                self.backdrop.resume()
                if self.screens.currentWidget() is self.shell:
                    self.shell.resume()
            self.titlebar.window_state_changed()       # □ / restore icon, hidden in full screen
            self.backdrop.update()                     # round corners only when not maximized
        super().changeEvent(event)

    def show_app(self):
        """Rail + Home (Workspaces); features are one click away in the rail."""
        self.shell.load(profile_store.load_profile(self._db_path))
        self.screens.setCurrentWidget(self.shell)
        self.backdrop.set_fps(theme.BACKDROP_FPS_HOME if self.shell.current_key() == "home"
                              else theme.BACKDROP_FPS, self.shell.current_key())
        # Phase 44: no greeting card on Home any more – the lock screen greets at login.
        self.apply_helpers()                     # Phase 48/49: overlay + recording guard


def _youtube_daily(db_path=None):
    """v0.59 (developer: "there are no graphs" – one entry only): fetch today's public YouTube numbers
    once a day after the start, not only when Analytics is open, so the history fills up."""
    import threading
    from ..integrations import youtube, youtube_public
    from ..storage import stats_store
    try:
        if not youtube_public.due(db_path) or youtube.active_channel(db_path):
            return
        handle = stats_store.profiles(db_path)["youtube"]["handle"]
    except Exception:                                # noqa: BLE001 – a start must never fail on this
        return

    def run():
        try:
            youtube_public.sync(handle, db_path)
        except Exception:                            # noqa: BLE001 – offline etc.: next start tries again
            pass
    threading.Thread(target=run, name="compago-yt-daily", daemon=True).start()
