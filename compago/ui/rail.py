"""Left icon rail: logo, Home, one icon per registered feature, profile menu at the bottom."""

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QButtonGroup, QFrame, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget

from . import brand, motion, symbols, theme
from .glass import paint_glass
from .pills import make_pill
from .widgets.common import button, label
from compago.i18n import tr
from compago import APP_NAME

RAIL_WIDTH = 76
CAPSULE_X = 10        # gap between the window edge and the glass capsule
ICON_PX = 40          # drawn at 2x for sharpness, shown at 20 px


def _icon(draw):
    """Build an icon in two colours: muted (normal) and accent (selected).
    `draw(painter, size, color)` paints one version."""
    icon = QIcon()
    normal = QColor(theme.opt("icon")) if theme.opt("icon") else theme.MUTED
    for color, state in ((normal, QIcon.Off), (theme.ACCENT, QIcon.On)):
        pix = QPixmap(ICON_PX, ICON_PX)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        # v0.65.3: the chosen page shows the filled symbol, the others the line one (like SF Symbols)
        (getattr(draw, "filled", draw) if state == QIcon.On else draw)(p, ICON_PX, color)
        p.end()
        icon.addPixmap(pix, QIcon.Normal, state)
    return icon


def _draw_home(p, s, color):
    """A simple house: roof triangle + body."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(s * 0.5, s * 0.08), QPointF(s * 0.95, s * 0.48),
                             QPointF(s * 0.05, s * 0.48)]))
    p.drawRoundedRect(QRectF(s * 0.18, s * 0.44, s * 0.64, s * 0.48), 3, 3)


class _Icons(QWidget):
    """Holds the icons and paints the lit pill, which glides to the chosen icon."""

    def __init__(self):
        super().__init__()
        self.current, self.offset = None, 0.0

    def choose(self, btn):
        if btn is self.current:
            return
        old = self.current
        self.current = btn
        if btn is None:
            self.update()
            return
        if old is None or not old.isVisibleTo(self) or not btn.isVisibleTo(self):
            self._shift(0.0)
        else:
            way = float(old.y() - btn.y()) + self.offset           # from where it is right now
            motion.animate(self, "pill", way, 0.0, motion.travel_ms(way), self._shift, motion.NUDGE)

    def _shift(self, value):
        self.offset = value
        self.update()

    def paintEvent(self, event):
        if self.current is None or not self.current.isVisibleTo(self):
            return
        box = QRectF(self.current.geometry()).translated(0, self.offset).adjusted(.5, .5, -.5, -.5)
        fill = QLinearGradient(box.topLeft(), box.bottomLeft())
        fill.setColorAt(0, theme.ink(52))
        fill.setColorAt(1, theme.ink(22))
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(theme.ink(80), 1))
        p.setBrush(QBrush(fill))
        r = box.height() / 2 * theme.opt("button_radius") if theme.ROUND >= 1.0 else 14   # Phase 53b: a round pill
        p.drawRoundedRect(box, r, r)


class _RailButton(QPushButton):
    """The icon grows a little under the mouse."""
    base = 18.0

    def _size(self, value):
        self.setIconSize(QSize(round(value), round(value)))

    def enterEvent(self, event):
        super().enterEvent(event)
        motion.animate(self, "size", float(self.iconSize().width()), self.base + 4, 90, self._size, motion.NUDGE)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        motion.animate(self, "size", float(self.iconSize().width()), self.base, 110, self._size)


class Rail(QFrame):
    view_requested = Signal(str)            # "home" or a feature id
    reset_profile_requested = Signal()
    security_requested = Signal()           # "Passwortschutz …"
    lock_requested = Signal()               # "Jetzt sperren" (Ctrl+L)
    customize_requested = Signal()
    settings_requested = Signal()           # "Einstellungen …" (Phase 38)

    def __init__(self, features=(), parent=None):
        super().__init__(parent)
        self.setObjectName("rail")
        self.setFixedWidth(RAIL_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(CAPSULE_X + 6, 26, CAPSULE_X + 2, 26)
        layout.setSpacing(12)

        self.logo = brand.MarkLabel(40)             # the Compago mark (Figma, 03.12.2026)
        self.logo.setToolTip(APP_NAME)
        layout.addWidget(self.logo, alignment=Qt.AlignHCenter)
        layout.addSpacing(18)

        # The icons sit in an invisible scroll area: with many features (or a small window)
        # they scroll with the mouse wheel instead of being squeezed on top of each other.
        self.scroll = QScrollArea()
        self.scroll.setObjectName("plain")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(QFrame.NoFrame)
        inner = self.icons = _Icons()
        inner.setObjectName("railInner")
        inner.setAttribute(Qt.WA_TranslucentBackground)
        icons = QVBoxLayout(inner)
        icons.setContentsMargins(0, 0, 0, 0)
        icons.setSpacing(10)
        self.scroll.setWidget(inner)
        layout.addWidget(self.scroll, 1)
        outer, layout = layout, icons

        self.buttons = {}
        group = QButtonGroup(self)
        group.setExclusive(True)
        self._group = group
        entries = [("home", tr("Home – Workspaces"), _draw_home)]
        entries += [(f.id, f.title, f.draw_icon) for f in features]   # one icon per feature
        self._draws = {}
        self.pillars = {f.id: f.pillar for f in features}
        self.group_lines = []                  # Phase 55: lines between Erstellen / Verwalten / Wachsen
        for key, tip, draw in entries:
            draw = symbols.for_feature(key) or draw
            btn = _RailButton()
            btn.setObjectName("railButton")
            make_pill(btn)                       # Phase 53b: round rail buttons
            btn.setCursor(Qt.PointingHandCursor)
            btn.setToolTip(tip)
            btn.setIcon(_icon(draw))
            self._draws[key] = draw
            btn.setIconSize(QSize(18, 18))
            btn.setCheckable(True)
            btn.setFixedSize(40, 40)
            btn.clicked.connect(lambda checked=False, k=key: self.view_requested.emit(k))
            group.addButton(btn)
            layout.addWidget(btn, alignment=Qt.AlignHCenter)
            self.buttons[key] = btn
        self.divider = QFrame()
        self.divider.setObjectName("divider")
        self.divider.setFixedSize(28, 1)
        self.divider.hide()
        self._layout = layout
        self.hidden_keys = set()
        layout.addStretch()
        layout = outer

        self.apply_look()

        self.avatar = button("?", "avatar", tr("Profil"))
        self.avatar.setFixedSize(36, 36)
        layout.addWidget(self.avatar, alignment=Qt.AlignHCenter)

        self.menu = QMenu(self)
        self.settings_action = self.menu.addAction(tr("Einstellungen …	Strg+,"))
        self.settings_action.triggered.connect(self.settings_requested.emit)
        self.menu.addSeparator()
        self.reset_action = self.menu.addAction(tr("Profil neu einrichten"))
        self.reset_action.triggered.connect(self.reset_profile_requested.emit)
        self.customize_action = self.menu.addAction(tr("Leiste anpassen …"))
        self.customize_action.triggered.connect(self.customize_requested.emit)
        self.menu.addSeparator()
        self.security_action = self.menu.addAction(tr("Passwortschutz …"))
        self.security_action.triggered.connect(self.security_requested.emit)
        self.lock_action = self.menu.addAction(tr("Jetzt sperren	Strg+L"))
        self.lock_action.triggered.connect(self.lock_requested.emit)
        self.avatar.clicked.connect(self._open_menu)

    def paintEvent(self, event):
        """A floating vertical glass capsule (a little air on every side)."""
        painter = QPainter(self)
        capsule = QRectF(self.rect()).adjusted(CAPSULE_X, 12, -CAPSULE_X + 4, -12)
        paint_glass(painter, self, rect=capsule, radius=capsule.width() / 2,
                    tint=self._tint())

    def _tint(self):
        base = theme.GLASS_TINT_STRONG
        color = QColor(theme.opt("sidebar")) if theme.opt("sidebar") else QColor(base)
        alpha = base.alpha() * (3 if theme.opt("sidebar") else 1) * theme.opt("rail_glass")
        color.setAlpha(min(255, round(alpha)))
        return color

    def arrange(self, pinned, rest):
        """Show Home, then the pinned features, a thin line, then the rest; hide the others."""
        start = self._layout.indexOf(self.buttons["home"]) + 1
        for key, btn in self.buttons.items():
            if key != "home":
                self._layout.removeWidget(btn)
        self._layout.removeWidget(self.divider)
        index = start
        for key in pinned:
            self._layout.insertWidget(index, self.buttons[key], alignment=Qt.AlignHCenter)
            index += 1
        if pinned and rest:
            self._layout.insertWidget(index, self.divider, alignment=Qt.AlignHCenter)
            index += 1
        for line in self.group_lines:
            self._layout.removeWidget(line)
            line.deleteLater()
        self.group_lines = []
        previous = None
        for key in rest:
            group = self.pillars.get(key, "")
            if previous is not None and group != previous:
                line = QFrame()
                line.setObjectName("divider")
                line.setFixedSize(20, 1)
                self._layout.insertWidget(index, line, alignment=Qt.AlignHCenter)
                self.group_lines.append(line)
                index += 1
            previous = group
            self._layout.insertWidget(index, self.buttons[key], alignment=Qt.AlignHCenter)
            index += 1
        shown = set(pinned) | set(rest) | {"home"}
        self.hidden_keys = set(self.buttons) - shown
        for key, btn in self.buttons.items():
            btn.setVisible(key in shown)
            if key not in ("home",) and key not in shown:
                self._layout.addWidget(btn)          # keep it owned by the rail, just hidden
                btn.hide()
        self.divider.setVisible(bool(pinned and rest))

    def visible_keys(self):
        """Keys in the order shown (Home first)."""
        shown = [(b.y(), k) for k, b in self.buttons.items() if k not in self.hidden_keys]
        return [k for _, k in sorted(shown)]

    def refresh_icons(self):
        """Redraw the icons in the current accent/muted colours (after an appearance change)."""
        for key, btn in self.buttons.items():
            btn.setIcon(_icon(self._draws[key]))
        self.logo.refresh_look()
        self.apply_look()
        self.update()

    def apply_look(self):
        """Width, icon size and spacing (Darstellung → Layout)."""
        self.setFixedWidth(theme.opt("rail_width"))
        size = theme.opt("rail_icon")
        for btn in self.buttons.values():
            btn.base = float(size)
            btn.setIconSize(QSize(size, size))
        self._layout.setSpacing(theme.opt("rail_gap"))

    def set_current(self, key):
        if key not in self.buttons:                 # a page without an icon (Einstellungen)
            checked = self._group.checkedButton()
            if checked is not None:
                self._group.setExclusive(False)
                checked.setChecked(False)
                self._group.setExclusive(True)
            self.icons.choose(None)
            self.avatar.setProperty("active", key == "settings")
            self.avatar.style().unpolish(self.avatar)
            self.avatar.style().polish(self.avatar)
            return
        if self.avatar.property("active"):
            self.avatar.setProperty("active", False)
            self.avatar.style().unpolish(self.avatar)
            self.avatar.style().polish(self.avatar)
        self.buttons[key].setChecked(True)
        self.icons.choose(self.buttons[key])
        if self.buttons[key].isVisibleTo(self):
            self.scroll.ensureWidgetVisible(self.buttons[key], 0, 8)   # the active icon is never scrolled away

    def set_name(self, name):
        self.avatar.setText((name[:1] or "?").upper())
        self.avatar.setToolTip(tr("Profil: {name} – Klick: Einstellungen und mehr", name=name))

    def set_avatar_color(self, color):
        """The name icon in the user's colour (Einstellungen → Profil); "" = the theme's look."""
        if color:
            dark = "#101010"
            self.avatar.setStyleSheet(f"QPushButton#avatar {{ background: {color}; color: {dark}; border: none; }}")
        else:
            self.avatar.setStyleSheet("")

    def _open_menu(self):
        self.menu.exec(self.avatar.mapToGlobal(QPoint(self.avatar.width() + 8, 0)))
