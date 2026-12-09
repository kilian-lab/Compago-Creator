"""Desktop-Overlay (Phase 48): a small window that stays on top of every other program.

Developer, 05.12.2026: "Desktop-Overlay … baue das ein" and "bei dem Overlay könnte es eine
To-do-Liste sein, während du in einer anderen App drin bist". It shows:

    - the to-do list (overdue and today first), tick off right there, type a new task + Enter
    - CPU, RAM and GPU temperature, and the task streak (Phase 47)
    - the recording line of the Aufnahme-Wächter (Phase 49) while a recording app runs

It uses the same tasks as the app: a tick here is a finished task in Compago, counts for the
streak and may unlock a milestone. It lives as long as Compago runs – also when the main window
is closed to the notification area. Drag it by its top bar; the position is remembered.
"""

from datetime import date

import psutil
from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLineEdit, QVBoxLayout, QWidget

from ..core import achievements
from ..core.task_views import is_overdue, is_today
from ..storage import events, settings_store, task_store
from ..system.gpu import GpuMonitor
from . import theme
from .widgets.common import button, label
from compago.i18n import tr

POS_KEY = "overlay_pos"
WIDTH = 300
MAX_TASKS = 7
REFRESH_MS = 30_000
SYSTEM_MS = 3_000


def overlay_tasks(tasks, today=None, limit=MAX_TASKS):
    """Open tasks for the overlay: overdue, then today, then by priority and due date."""
    today = today or date.today().isoformat()

    def rank(t):
        group = 0 if is_overdue(t, today) else 1 if is_today(t, today) else 2
        return (group, -(t.get("priority") or 0), t.get("due_date") or "9999", t["id"])

    open_tasks = [t for t in tasks if not t["done"] and not t.get("archived")]
    return sorted(open_tasks, key=rank)[:limit]


class DesktopOverlay(QWidget):
    closed_by_user = Signal()                   # × pressed: the setting is switched off

    def __init__(self, db_path=None):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setObjectName("desktopOverlay")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Compago Overlay")
        self._db = db_path
        self._drag = None
        self.boxes = {}
        self.setFixedWidth(WIDTH)

        col = QVBoxLayout(self)
        col.setContentsMargins(16, 12, 16, 14)
        col.setSpacing(8)
        top = QHBoxLayout()
        self.title = label("COMPAGO", "cardTitle")
        top.addWidget(self.title)
        top.addStretch()
        self.streak = label("", "rowMeta")
        top.addWidget(self.streak)
        self.fold_button = button("–", "ghostButton", tr("Einklappen"))
        self.fold_button.setFixedSize(28, 24)
        self.fold_button.setStyleSheet("padding: 0px;")
        self.fold_button.clicked.connect(self.toggle_folded)
        top.addWidget(self.fold_button)
        close = button("×", "ghostButton", tr("Overlay ausschalten (Einstellungen → Allgemein)"))
        close.setFixedSize(28, 24)
        close.setStyleSheet("padding: 0px;")
        close.clicked.connect(self._close_clicked)
        top.addWidget(close)
        col.addLayout(top)

        self.system = label("", "rowMeta")
        col.addWidget(self.system)
        self.recording = label("", "rowTitle", wrap=True)
        self.recording.hide()
        col.addWidget(self.recording)

        self.content = QWidget()
        body = QVBoxLayout(self.content)
        body.setContentsMargins(0, 2, 0, 0)
        body.setSpacing(4)
        self.task_list = QVBoxLayout()
        self.task_list.setSpacing(2)
        body.addLayout(self.task_list)
        self.empty = label(tr("Nichts offen. Schreib unten eine Aufgabe."), "rowMeta", wrap=True)
        body.addWidget(self.empty)
        self.add_field = QLineEdit()
        self.add_field.setPlaceholderText(tr("Neue Aufgabe für heute … (Enter)"))
        self.add_field.returnPressed.connect(self.add_task)
        body.addWidget(self.add_field)
        col.addWidget(self.content)

        self.gpu = GpuMonitor(self, interval_ms=SYSTEM_MS)
        self.gpu.updated.connect(self._gpu_updated)
        self._gpu = None
        psutil.cpu_percent(interval=None)
        self.system_timer = QTimer(self)
        self.system_timer.setInterval(SYSTEM_MS)
        self.system_timer.timeout.connect(self.update_system)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(REFRESH_MS)
        self.refresh_timer.timeout.connect(self.refresh)
        self._soon = QTimer(self)                       # a change elsewhere: refresh once, shortly
        self._soon.setSingleShot(True)
        self._soon.setInterval(250)
        self._soon.timeout.connect(self.refresh)
        unsubscribe = events.subscribe(self._event)
        self.destroyed.connect(lambda *_: unsubscribe())

    # --- life ---------------------------------------------------------------------
    def start(self):
        self.setStyleSheet(theme.STYLESHEET)           # own window: the app's look (current theme)
        self.refresh()
        self.update_system()
        self.system_timer.start()
        self.refresh_timer.start()
        self.gpu.start()
        self.adjustSize()
        self.move(self._start_position())
        self.show()

    def stop(self):
        self.system_timer.stop()
        self.refresh_timer.stop()
        self.gpu.stop()
        self.hide()

    def _close_clicked(self):
        self.stop()
        self.closed_by_user.emit()

    def _event(self, name, payload):
        if name.startswith("task_"):
            self._soon.start()

    # --- content ------------------------------------------------------------------
    def refresh(self):
        while self.task_list.count():
            item = self.task_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.boxes = {}
        today = date.today().isoformat()
        for task in overlay_tasks(task_store.list_tasks(self._db), today):
            mark = "! " if is_overdue(task, today) else ""
            box = QCheckBox(mark + task["text"])
            box.setToolTip(tr("Abhaken = in Compago erledigt"))
            box.toggled.connect(lambda on, tid=task["id"]: self.tick(tid, on))
            self.task_list.addWidget(box)
            self.boxes[task["id"]] = box
        self.empty.setVisible(not self.boxes)
        values = achievements.facts(self._db)
        days = values["current_streak"]
        self.streak.setText(tr("Serie {n}", n=days) + (" ✓" if values["done_today"] else ""))
        self.adjustSize()

    def tick(self, task_id, on):
        task_store.set_done(task_id, on, self._db)      # events -> the app and the streak see it
        self._soon.start()

    def add_task(self):
        text = self.add_field.text().strip()
        if not text:
            return
        task_store.add_task(text, self._db, due_date=date.today().isoformat())
        self.add_field.clear()
        self.refresh()

    def toggle_folded(self):
        self.content.setVisible(not self.content.isVisible())
        self.fold_button.setText("–" if self.content.isVisible() else "+")
        self.adjustSize()

    def set_recording(self, text):
        """Phase 49: '' hides the line."""
        self.recording.setText(text)
        self.recording.setVisible(bool(text))
        self.adjustSize()

    def _gpu_updated(self, stats):
        self._gpu = stats

    def update_system(self):
        parts = [f"CPU {psutil.cpu_percent(interval=None):.0f} %", f"RAM {psutil.virtual_memory().percent:.0f} %"]
        if self._gpu and self._gpu.get("temp_c") is not None:
            parts.append(f"GPU {self._gpu['temp_c']:.0f} °C")
        self.system.setText("  ·  ".join(parts))

    # --- position and look --------------------------------------------------------
    def _start_position(self):
        stored = settings_store.get(POS_KEY, None, self._db)
        screens = QGuiApplication.screens()
        if isinstance(stored, list) and len(stored) == 2:
            point = QPoint(int(stored[0]), int(stored[1]))
            if any(s.availableGeometry().contains(point) for s in screens):
                return point
        area = QGuiApplication.primaryScreen().availableGeometry()
        return QPoint(area.right() - WIDTH - 24, area.top() + 24)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, event):
        if self._drag is not None:
            self._drag = None
            settings_store.set(POS_KEY, [self.x(), self.y()], self._db)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        fill = QColor(theme.PANEL)
        fill.setAlpha(232)
        p.fillPath(path, fill)
        p.setPen(QPen(theme.ink(40), 1))
        p.drawPath(path)
