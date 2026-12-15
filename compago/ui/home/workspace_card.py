"""One workspace card: letter icon, name, items, its project, real numbers, Start / Beenden.

Phase 34: a workspace is a work mode. It can belong to a project (open tasks, next deadline),
tracks its time while it runs (a clock on the card) and can start a focus session. An empty
card offers the programs found on this PC ("OBS Studio übernehmen").
"""

import os

from PySide6.QtCore import QPoint, QPointF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QMenu, QVBoxLayout

from ...core import dates
from ...storage import workspace_store
from ...storage.workspace_store import EMPTY_SUBTITLE
from .. import theme
from ..glass import GlassFrame
from ..widgets.common import ElidedLabel, button, label
from compago.i18n import tr


def status_text(workspace, disk_free_gb):
    """Status line from real checks. Returns (text, warn).

    - missing app/folder paths are reported first (warn)
    - with a minimum set: free space on the system drive (warn if below)
    - otherwise: how many entries there are
    """
    items = workspace["items"]
    parts, warn = [], False
    missing = [i for i in items if i["kind"] != "url" and not os.path.exists(i["path"])]
    if missing:
        parts.append(tr("1 Pfad fehlt") if len(missing) == 1 else tr("{n} Pfade fehlen", n=len(missing)))
        warn = True
    minimum = workspace.get("min_free_gb")
    if minimum and disk_free_gb is not None:
        if disk_free_gb < minimum:
            parts.append(tr("Nur {free} GB frei (min. {minimum})", free=f"{disk_free_gb:.0f}", minimum=f"{minimum:.0f}"))
            warn = True
        else:
            parts.append(tr("{n} GB frei", n=f"{disk_free_gb:.0f}"))
    if not parts:
        if not items:
            parts.append(tr("Noch keine Einträge"))
        else:
            parts.append(tr("1 Eintrag bereit") if len(items) == 1 else tr("{n} Einträge bereit", n=len(items)))
    return " · ".join(parts), warn


def duration_text(seconds):
    """3725 -> '1 h 2 min', 300 -> '5 min', 20 -> '< 1 min'."""
    minutes = seconds // 60
    if minutes < 1:
        return "< 1 min"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


def clock_text(seconds):
    hours, rest = divmod(max(0, int(seconds)), 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}"


def day_text(day):
    """'heute', 'gestern', 'morgen' or '05.12.' – lower case inside a sentence."""
    text = dates.short(day)
    return text.lower() if text in (tr("Heute"), tr("Gestern"), tr("Morgen")) else text


def link_text(numbers):
    """'Projekt X · 3 offen · fällig 05.12.' (empty without a project)."""
    if not numbers.get("project_name"):
        return ""
    parts = [numbers["project_name"]]
    if numbers["open_tasks"]:
        parts.append(tr("{n} offen", n=numbers["open_tasks"]))
    if numbers["next_due"]:
        late = numbers["next_due"] < dates.today()
        parts.append((tr("überfällig ") if late else tr("fällig ")) + day_text(numbers["next_due"]))
    return "↳ " + " · ".join(parts)


def dots_icon(color, size=18, ratio=2.0):
    """v0.64.1: the "more" button draws its three dots itself. As a font glyph (⋯) it came out as a
    tiny "---" in Segoe UI and was missing in Monocraft – a drawn icon looks the same in every font."""
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    for x in (size / 2 - 5, size / 2, size / 2 + 5):
        p.drawEllipse(QPointF(x, size / 2), 1.6, 1.6)
    p.end()
    return QIcon(pixmap)


class WorkspaceCard(GlassFrame):
    start_requested = Signal(int)
    stop_requested = Signal(int)
    edit_requested = Signal(int)
    adopt_requested = Signal(int)            # take over the suggested programs

    def __init__(self, workspace):
        super().__init__()
        self.setObjectName("workspaceCard")
        self.workspace = workspace
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(lambda pos: self._open_menu(self.mapToGlobal(pos)))
        self.setMinimumHeight(206)
        self.set_hoverable()

        body = QVBoxLayout(self)
        body.setContentsMargins(22, 22, 22, 22)
        body.setSpacing(6)

        top = QHBoxLayout()
        self.icon = label((workspace["name"][:1] or "?").upper(), "wsIcon")
        self.icon.setFixedSize(44, 44)
        self.icon.setAlignment(Qt.AlignCenter)
        from .. import symbols
        self._symbol = symbols.for_workspace(workspace["name"])
        if self._symbol:                     # v0.65.5: a symbol for what the space is for, like Apple's Focus modes
            self.icon.setText("")
            # v0.68 "Charakter": the colour is a clip colour in an editing bin – it marks the symbol,
            # it does not wash the card (four tinted cards in a row were the loudest thing on Home)
            self._color = QColor(symbols.SYMBOL_COLORS.get(self._symbol, theme.TEXT_HEX))
            self.icon.setPixmap(symbols.pixmap(self._symbol, 22, self._color))
        top.addWidget(self.icon)
        top.addStretch()
        self.active_label = label(tr("Aktiv"), "wsActive")
        self.active_label.hide()
        top.addWidget(self.active_label, alignment=Qt.AlignTop)
        self.more = button("", "moreButton", tr("Bearbeiten"))
        self.more.setIcon(dots_icon(theme.MUTED_HEX))
        self.more.setIconSize(QSize(18, 18))
        self.more.setFixedSize(28, 28)
        self.more.clicked.connect(
            lambda: self._open_menu(self.more.mapToGlobal(QPoint(0, self.more.height()))))
        top.addWidget(self.more, alignment=Qt.AlignTop)
        body.addLayout(top)
        body.addSpacing(10)

        self.name_label = ElidedLabel(workspace["name"], "wsName")
        self.items_label = ElidedLabel(tr(workspace["subtitle"] or EMPTY_SUBTITLE), "wsItems")
        self.link_label = ElidedLabel("", "wsLink")
        self.status_label = ElidedLabel("", "wsStatus")
        body.addWidget(self.name_label)
        body.addWidget(self.items_label)
        body.addWidget(self.link_label)
        body.addWidget(self.status_label)
        body.addStretch()

        self.suggestions = []
        self._numbers = {}
        self._disk_text = ("", False)
        self.start_button = button(tr("Starten"), "wsStart")
        self.start_button.setFixedHeight(36)
        self.start_button.clicked.connect(self._primary)
        body.addWidget(self.start_button)
        self.set_active(False)

    def _primary(self):
        ws_id = self.workspace["id"]
        if self.is_active():
            self.stop_requested.emit(ws_id)
        elif not workspace_store.can_start(self.workspace) and self.suggestions:
            self.adopt_requested.emit(ws_id)
        else:
            self.start_requested.emit(ws_id)

    def set_suggestions(self, suggestions):
        """Programs/links found on this PC – offered while the card is still empty."""
        self.suggestions = suggestions
        self._update_button()

    def set_numbers(self, numbers):
        """Project, open tasks, next deadline, time today (workspace_store.stats)."""
        self._numbers = numbers
        if not self.workspace["items"]:
            self.items_label.setText(tr("Keine Programme – Zeit und Projekt") if self.workspace.get("project_id")
                                     else tr(EMPTY_SUBTITLE))
        self.link_label.setText(link_text(numbers))
        self.link_label.setVisible(bool(self.link_label.full_text()))
        self._show_status()

    def set_clock(self, seconds):
        """The running clock (time tracking) next to "Aktiv"; None = no clock."""
        self.active_label.setText(tr("Aktiv") if seconds is None else clock_text(seconds))

    def _update_button(self):
        empty = not workspace_store.can_start(self.workspace)
        if self.is_active():
            text, tip = tr("Beenden"), tr("Zeiterfassung und Fokus dieses Workspaces stoppen")
        elif empty and self.suggestions:
            names = [name for _, name, _ in self.suggestions]
            text = tr("{name} übernehmen", name=names[0] if len(names) == 1 else f"{names[0]} + {len(names) - 1}")
            tip = tr("Gefunden auf diesem PC: ") + ", ".join(names)
        elif empty:
            text, tip = tr("Einrichten"), tr("Apps, Ordner, Links oder ein Projekt hinzufügen")
        else:
            text, tip = tr("Starten"), ""
        self.start_button.setText(text)
        self.start_button.setToolTip(tip)

    def _show_status(self):
        text, warn = self._disk_text
        if text == tr("Noch keine Einträge") and workspace_store.can_start(self.workspace):
            text = ""
        seconds = self._numbers.get("seconds_today", 0)
        if seconds >= 60:
            text = tr("Heute {time}", time=duration_text(seconds)) + (f" · {text}" if text else "")
        self.status_label.setText(text)
        self._set_prop(self.status_label, "warn", warn)

    def update_status(self, disk_free_gb):
        self._disk_text = status_text(self.workspace, disk_free_gb)
        self._show_status()

    def set_active(self, active):
        """Active = its time is being tracked, or started by Compago in this session (apps still running)."""
        self.active_label.setVisible(active)
        if not active:
            self.set_clock(None)
        for widget in (self, self.icon):
            self._set_prop(widget, "active", active)
        if getattr(self, "_symbol", None):          # dark symbol on the bright active circle
            from .. import symbols
            self.icon.setPixmap(symbols.pixmap(self._symbol, 22, theme.BG if active else self._color,
                                               filled=active))
        self._set_prop(self.start_button, "running", active)
        self._update_button()
        # active = brighter glass with a white edge glow
        self.set_tint(theme.GLASS_TINT_ACTIVE if active else None)
        self.set_glow(active)

    def is_active(self):
        return bool(self.property("active"))

    def _open_menu(self, global_pos):
        menu = QMenu(self)
        edit = menu.addAction(tr("Bearbeiten …"))
        start = menu.addAction(tr("Erneut starten") if self.is_active() else tr("Starten"))
        stop = menu.addAction(tr("Beenden")) if self.is_active() else None
        chosen = menu.exec(global_pos)
        if chosen is edit:
            self.edit_requested.emit(self.workspace["id"])
        elif chosen is start:
            self.start_requested.emit(self.workspace["id"])
        elif chosen is not None and chosen is stop:
            self.stop_requested.emit(self.workspace["id"])

    @staticmethod
    def _set_prop(widget, name, value):
        if widget.property(name) != value:
            widget.setProperty(name, value)
            widget.style().unpolish(widget)      # re-read [name="true"] stylesheet rules
            widget.style().polish(widget)
