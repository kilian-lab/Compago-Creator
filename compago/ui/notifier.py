"""Background check for reminders and alerts, plus the small toast that shows them.

`Notifier` looks once a minute (and shortly after start) for due reminders
(core/reminders.py), stores new ones (notification_store ignores repeats) and emits
`created` for each. The shell shows a toast; optionally Windows shows a desktop pop-up via
Qt's own QSystemTrayIcon (no extra library).
"""

import shutil
from datetime import datetime

import psutil
from PySide6.QtCore import QObject, QPoint, Qt, QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QSystemTrayIcon, QVBoxLayout

from ..core import achievements, reminders, user_settings
from ..storage import event_store, events, notification_store, project_store, task_store
from ..system.monitor import system_drive
from . import motion, theme
from .glass import GlassFrame
from .widgets.common import button, label
from compago.i18n import tr
from compago import APP_NAME

CHECK_MS = 60_000
FIRST_CHECK_MS = 3_000
TOAST_MS = 7_000


def free_gb():
    try:
        return shutil.disk_usage(system_drive()).free / 1e9
    except OSError:
        return None


class Notifier(QObject):
    created = Signal(dict)          # a stored notification row

    def __init__(self, db_path=None, parent=None):
        super().__init__(parent)
        self._db = db_path
        self._tray = None
        self._busy = 0                  # checks in a row with a very busy processor
        self.timer = QTimer(self)
        self.timer.setInterval(CHECK_MS)
        self.timer.timeout.connect(self.check)
        # Phase 47: a finished task may complete a milestone – look right away, not a minute later
        self._wins_timer = QTimer(self)
        self._wins_timer.setSingleShot(True)
        self._wins_timer.setInterval(300)
        self._wins_timer.timeout.connect(self.check_achievements)
        unsubscribe = events.subscribe(self._event)
        self.destroyed.connect(lambda *_: unsubscribe())

    def _event(self, name, payload):
        db = payload.get("db_path")
        if name in ("task_completed", "project_status_changed") and (db is None or str(db) == str(self._db)):
            self._wins_timer.start()

    def check_achievements(self, now=None):
        """New milestones become notifications ("erfolg"); returns the new rows."""
        now = now or datetime.now()
        candidates = [{"category": "erfolg", "title": tr("Erfolg: {name}", name=m["title"]),
                       "body": tr("Weiter so! Alle Erfolge stehen unter Einstellungen → Deine Bilanz."),
                       "item_type": None, "item_id": None, "key": f"erfolg:{m['id']}"}
                      for m in achievements.check(self._db, now)]
        return self._store(candidates, now)

    def start(self):
        self.timer.start()
        QTimer.singleShot(FIRST_CHECK_MS, self.check)

    def check(self, now=None):
        """Create every due notification; returns the new rows."""
        now = now or datetime.now()
        today = now.date().isoformat()
        if psutil.cpu_percent(interval=None) >= reminders.HIGH_PERCENT:
            self._busy += 1
        else:
            self._busy = 0
        candidates = reminders.due(
            now, event_store.list_events(self._db, today, today), task_store.list_tasks(self._db),
            project_store.list_projects(self._db), free_gb(),
            (), psutil.virtual_memory().percent, self._busy)
        return self._store(candidates, now) + self.check_achievements(now)

    def notify(self, candidates):
        """Store ready-made candidates (Aufnahme-Wächter, Phase 49); returns the new rows."""
        return self._store(candidates, datetime.now())

    def _store(self, candidates, now):
        new = []
        for c in candidates:
            nid = notification_store.add(c["category"], c["title"], self._db, body=c["body"],
                                         item_type=c["item_type"], item_id=c["item_id"],
                                         dedupe_key=c["key"])
            if nid:
                row = notification_store.get(nid, self._db)
                new.append(row)
                self.created.emit(row)
        if new and notification_store.prefs(self._db)["desktop"] and                 not user_settings.is_quiet(user_settings.load(self._db), now):
            self._desktop(new)
        return new

    def tray(self):
        """The Compago icon in the Windows notification area (None where there is none)."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        if self._tray is None:
            from .brand import app_icon
            self._tray = QSystemTrayIcon(app_icon(), self)
            self._tray.setToolTip(APP_NAME)
            self._tray.show()
        return self._tray

    def _desktop(self, rows):
        if self.tray() is None:
            return
        title = rows[0]["title"] if len(rows) == 1 else tr("{n} neue Mitteilungen", n=len(rows))
        body = rows[0]["body"] if len(rows) == 1 else ", ".join(r["title"] for r in rows[:3])
        self._tray.showMessage(title, body, QSystemTrayIcon.Information, 6000)


class Toast(GlassFrame):
    """Glass card in the top-right corner of the window, like a macOS notification (v0.65.3; it used to
    sit bottom right, over the content). Click opens the item."""
    clicked = Signal(dict)

    def __init__(self, parent):
        super().__init__(parent, radius=18, tint=theme.GLASS_TINT_STRONG, glass=True)
        self.setObjectName("glassCard")
        self.setFixedWidth(340)
        col = QVBoxLayout(self)
        col.setContentsMargins(18, 14, 18, 14)
        col.setSpacing(4)
        self.meta = label("", "greetingMeta")
        self.title = label("", "rowTitle", wrap=True)
        self.body = label("", "rowMeta", wrap=True)
        # v0.54.3: the card lies over the page, so it can be closed without opening the item
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(self.meta, 1)
        self.close_button = button("×", "iconButton", tr("Schließen"))
        self.close_button.setFixedSize(22, 22)
        self.close_button.clicked.connect(self.dismiss)
        top.addWidget(self.close_button)
        col.addLayout(top)
        for w in (self.title, self.body):
            col.addWidget(w)
        self.setCursor(Qt.PointingHandCursor)
        self.row = None
        self._pending = 0
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self._leave)
        self.hide()

    def present(self, row):
        """Show a notification (if several arrive at once, the card counts them)."""
        if self.isVisible() and self.row is not None:
            self._pending += 1
        else:
            self._pending = 0
        self.row = row
        category = tr(notification_store.CATEGORY_LABEL.get(row["category"], ""))
        extra = "  ·  " + tr("+{n} weitere", n=self._pending) if self._pending else ""
        self.meta.setText(f"{category}{extra}")
        self.title.setText(row["title"])
        self.body.setText(row["body"])
        self.adjustSize()
        parent = self.parentWidget()
        end = QPoint(parent.width() - self.width() - 20, 20)
        arriving = not self.isVisible()
        self.move(QPoint(parent.width(), end.y()) if arriving and motion.enabled() else end)
        self.show()
        self.raise_()
        if arriving:                                   # glides in from the right
            motion.animate(self, "slide", self.pos(), end, motion.SPRING_MS, self.move, motion.SPRING)
        self._hide.start(TOAST_MS)

    def _leave(self):
        away = QPoint(self.parentWidget().width(), self.y())
        motion.animate(self, "slide", self.pos(), away, 180, self.move, motion.EXIT, self.hide)

    def dismiss(self):
        """× closes the card without opening the item."""
        self._hide.stop()
        self._leave()

    def enterEvent(self, event):                       # reading it: do not slide away
        self._hide.stop()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self.isVisible():
            self._hide.start(TOAST_MS // 2)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        self.hide()
        if self.row:
            self.clicked.emit(self.row)
