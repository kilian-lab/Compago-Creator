"""The command bar: type, see matches, Enter starts the top one. Ctrl+K focuses it."""

from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtWidgets import (QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QSizePolicy, QVBoxLayout, QWidget)

from ...core.commands import search_commands
from .. import theme
from ..glass import GlassFrame, find_backdrop
from ..widgets.common import label
from compago.i18n import tr

WIDTH, HEIGHT = 620, 46
MIN_WIDTH = 300


class CommandBar(QWidget):
    run_requested = Signal(object)      # a core.commands.Command

    def __init__(self, commands_provider, parent=None, recent_provider=None):
        """`commands_provider()` returns the current list of Command objects;
        `recent_provider()` the recently run ones (shown when the bar is empty)."""
        super().__init__(parent)
        self._provider = commands_provider
        self._recent = recent_provider or (lambda: [])
        self._matches = []
        # full width when there is room, shrinks with a narrow window (snapped to a third)
        self.setFixedHeight(HEIGHT)
        self.setMinimumWidth(MIN_WIDTH)
        self.setMaximumWidth(WIDTH)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.edit = QLineEdit(self)
        self.edit.setObjectName("commandBar")
        self.edit.setFixedHeight(HEIGHT)
        self.edit.resize(WIDTH, HEIGHT)
        self.edit.setPlaceholderText(tr("Suchen oder starten: Projekt, Aufgabe, Idee, „Starte Aufnahme“ …"))
        self.edit.textEdited.connect(self._update_matches)
        self.edit.returnPressed.connect(self.run_selected)
        self.edit.installEventFilter(self)

        # ">" on the left and the "Ctrl K" hint on the right sit inside the field
        inner = QHBoxLayout(self.edit)
        inner.setContentsMargins(16, 0, 12, 0)
        prompt = label(">", "prompt")
        kbd = label("Ctrl K", "kbd")
        for w in (prompt, kbd):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        kbd.setFixedHeight(20)
        kbd.setAlignment(Qt.AlignCenter)
        inner.addWidget(prompt, alignment=Qt.AlignVCenter)
        inner.addStretch()
        inner.addWidget(kbd, alignment=Qt.AlignVCenter)

        self.results = None             # created on first use (needs the window)

    # --- public ------------------------------------------------------------------
    def sizeHint(self):
        return QSize(WIDTH, HEIGHT)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.edit.resize(self.width(), HEIGHT)

    def focus_bar(self):
        self.edit.setFocus()
        self.edit.selectAll()

    def matches(self):
        return list(self._matches)

    def run_selected(self):
        if not self._matches:
            return
        row = self.results.currentRow() if self.results and self.results.isVisible() else 0
        command = self._matches[max(row, 0)]
        self._reset()
        self.run_requested.emit(command)

    # --- internals -------------------------------------------------------------
    def _ensure_results(self):
        if self.results is None:
            # A floating glass frame, child of the main window, so it sits above the cards.
            self.popup = GlassFrame(self.window(), radius=22, tint=theme.GLASS_TINT_STRONG, glass=True)   # popover (P4)
            self.popup.setObjectName("commandPopup")
            inner = QVBoxLayout(self.popup)
            inner.setContentsMargins(10, 10, 10, 10)
            self.results = QListWidget()
            self.results.setObjectName("commandResults")
            self.results.setFocusPolicy(Qt.NoFocus)     # typing stays in the bar
            self.results.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            self.results.itemClicked.connect(self._clicked)
            inner.addWidget(self.results)
            self.popup.hide()
        return self.results

    def _update_matches(self, text):
        if text.strip():
            self._matches = search_commands(text, self._provider())
        else:
            self._matches = list(self._recent())[:6]        # recent commands
        results = self._ensure_results()
        results.clear()
        if not self._matches:
            self.popup.hide()
            return
        for cmd in self._matches:
            results.addItem(QListWidgetItem(cmd.label))
        results.setCurrentRow(0)
        top_left = self.edit.mapTo(self.window(), QPoint(0, HEIGHT + 8))
        row_h = results.sizeHintForRow(0) or 34
        rect = QRect(top_left.x(), top_left.y(), self.width(), row_h * len(self._matches) + 30)
        if not self.popup.isVisible() or self.popup.geometry() != rect:
            # floating glass: blur the Home content under the list once (list hidden)
            self.popup.hide()
            backdrop = find_backdrop(self)
            if backdrop is not None:
                self.popup.capture_behind(
                    backdrop, QRect(self.window().mapTo(backdrop, rect.topLeft()), rect.size()))
            self.popup.setGeometry(rect)
        self.popup.show()
        self.popup.raise_()

    def _clicked(self, item):
        self.results.setCurrentItem(item)
        self.run_selected()

    def _reset(self):
        self.edit.clear()
        self._matches = []
        if self.results:
            self.popup.hide()

    def eventFilter(self, obj, event):
        if obj is self.edit and event.type() == QEvent.KeyPress and self.results \
                and self.results.isVisible():
            key = event.key()
            if key in (Qt.Key_Down, Qt.Key_Up):
                step = 1 if key == Qt.Key_Down else -1
                row = (self.results.currentRow() + step) % self.results.count()
                self.results.setCurrentRow(row)
                return True
            if key == Qt.Key_Escape:
                self._reset()
                return True
        if obj is self.edit and event.type() == QEvent.FocusIn and not self.edit.text()                 and self.window().isVisible():
            self._update_matches("")
        if obj is self.edit and event.type() == QEvent.FocusOut and self.results:
            self.popup.hide()
        return super().eventFilter(obj, event)
