"""Left icon rail: logo, Home, one icon per registered feature, profile menu at the bottom."""

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QCursor, QIcon, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QMenu, QPushButton, QScrollArea,
                               QSizePolicy, QSpacerItem, QStyle, QStyleOptionButton,
                               QStylePainter, QVBoxLayout, QWidget)
from shiboken6 import isValid

from . import brand, motion, symbols, theme
from .glass import paint_glass
from .pills import make_pill
from .widgets.common import button, label
from compago.i18n import tr
from compago import APP_NAME

RAIL_WIDTH = 76
CAPSULE_X = 10        # gap between the window edge and the glass capsule
ICON_PX = 40          # drawn at 2x for sharpness, shown at 20 px
WIDE_WIDTH = 232      # v0.65.6: the sidebar with names (like the Finder/Mail sidebar)
WIDE_MS = 260
PEEK_DELAY_MS = 220   # v0.67.5: the mouse rests this long on the narrow rail before it opens
HOVER_ALPHA = 20      # v0.67.11: the soft capsule under the mouse (the chosen pill is 22..52)
LIFT_PX = 1.5         # v0.67.10: icon and name rise this far under the mouse (open rail only)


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
        if state == QIcon.Off:                   # v0.67.11: under the mouse the grey icon brightens
            lit = QPixmap(ICON_PX, ICON_PX)
            lit.fill(Qt.transparent)
            p = QPainter(lit)
            p.setRenderHint(QPainter.Antialiasing)
            draw(p, ICON_PX, theme.TEXT)
            p.end()
            icon.addPixmap(lit, QIcon.Active, QIcon.Off)
        else:
            icon.addPixmap(pix, QIcon.Active, QIcon.On)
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


def _column_line(line, length):
    """A thin line as wide as a button with the visible part centred, so it stays in the icon
    column when the rail opens (v0.67.6)."""
    line.setFixedSize(40, 1)
    side = (40 - length) // 2
    line.setStyleSheet(f"margin-left: {side}px; margin-right: {side}px;")


class _RailButton(QPushButton):
    """A rail entry. v0.67.8: the icon no longer grows under the mouse – with the rail open,
    a bigger icon pushed the name aside and looked like a jump.

    v0.67.10: with the rail open, the icon and its name rise a little under the mouse, like the
    lift of an Apple sidebar row. Only the drawing moves (never the layout), the background
    stays where it is, and a press lets the row sink back.

    v0.67.11 (developer: "hover feedback in der Leiste"): under the mouse a soft capsule fades
    in behind the row and the grey icon brightens to the text colour – narrow and open rail
    alike. Both come and go on a spring; nothing rises from below, nothing moves sideways."""
    base = 18.0

    def __init__(self):
        super().__init__()
        self.lift = 0.0                          # 0 = at rest, 1 = fully raised
        self.hover = 0.0                         # 0 = at rest, 1 = fully lit

    # ---- the lift (open rail only) ----
    def _lifts(self):
        return bool(self.property("wide")) and motion.enabled() and theme.MOTION_AMOUNT > 0

    def _stop(self, name):
        old = self.__dict__.get("_animations", {}).pop(name, None)
        if old is not None and isValid(old):
            old.stop()
            old.deleteLater()

    def _lift_to(self, target, ms):
        if not self._lifts():
            target = 0.0
        if target == self.lift and "lift" not in self.__dict__.get("_animations", {}):
            return
        if ms <= 0:
            self._stop("lift")
            return self._set_lift(target)
        motion.animate(self, "lift", self.lift, target, ms, self._set_lift)

    def _set_lift(self, value):
        self.lift = value
        self.update()

    # ---- the hover light (every rail state) ----
    def _hover_to(self, target, ms):
        if target == self.hover and "hover" not in self.__dict__.get("_animations", {}):
            return
        if ms <= 0 or not motion.enabled():
            self._stop("hover")
            return self._set_hover(target)       # "Weniger Bewegung": lit at once, no fade
        motion.animate(self, "hover", self.hover, target, ms, self._set_hover)

    def _set_hover(self, value):
        self.hover = max(0.0, min(1.0, value))
        self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self._hover_to(1.0, motion.HOVER_MS)
        self._lift_to(0.0 if self.isDown() else 1.0, motion.HOVER_MS)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._hover_to(0.0, motion.LEAVE_MS)
        self._lift_to(0.0, motion.LEAVE_MS)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        self._lift_to(0.0, motion.PRESS_MS)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        inside = self.rect().contains(event.position().toPoint())
        self._lift_to(1.0 if inside else 0.0, motion.HOVER_MS)
        if not inside:
            self._hover_to(0.0, motion.LEAVE_MS)

    def hideEvent(self, event):
        super().hideEvent(event)
        self._stop("hover")
        self._set_hover(0.0)

    def event(self, event):
        if event.type() == QEvent.DynamicPropertyChange and self.lift and not self._lifts():
            self._lift_to(0.0, 0)                 # rail closed: rest at once
        return super().event(event)

    def _capsule(self):
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        r = box.height() / 2 * theme.opt("button_radius") if theme.ROUND >= 1.0 else 14
        return box, r

    def paintEvent(self, event):
        if self.lift <= 0.0 and self.hover <= 0.0:
            return super().paintEvent(event)
        p = QStylePainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        p.drawControl(QStyle.CE_PushButtonBevel, opt)          # the background does not rise
        if self.hover > 0.0 and not self.isChecked():          # the chosen one has its lit pill
            box, r = self._capsule()
            p.setPen(Qt.NoPen)
            p.setBrush(theme.ink(round(HOVER_ALPHA * self.hover)))
            p.drawRoundedRect(box, r, r)
        opt.rect = self.style().subElementRect(QStyle.SE_PushButtonContents, opt, self)
        # whole device pixels: Windows snaps text on a fractional offset (even 1e-9 px moved the
        # name up a full pixel at the first frame), so icon and name step together and stay sharp
        dpr = self.devicePixelRatioF() or 1.0
        rise = round(LIFT_PX * self.lift * dpr) / dpr
        if rise:
            p.translate(QPointF(0.0, -rise))
        if self.hover <= 0.0 or self.isChecked():
            p.drawControl(QStyle.CE_PushButtonLabel, opt)
            return
        # cross-fade the grey icon into the bright one (QIcon.Active, see _icon); the style
        # picks the Active pixmap for a label that has focus. The grey one stays fully opaque and the
        # bright one goes over it: two half-transparent copies let the name and icon fade out
        # mid-way (measured under Windows: name alpha 255 → 193, icon darker before it brightens)
        p.drawControl(QStyle.CE_PushButtonLabel, opt)
        bright = QStyleOptionButton(opt)
        bright.state |= QStyle.State_HasFocus
        p.setOpacity(self.hover)
        p.drawControl(QStyle.CE_PushButtonLabel, bright)


class Rail(QFrame):
    view_requested = Signal(str)            # "home" or a feature id
    reset_profile_requested = Signal()
    security_requested = Signal()           # "Passwortschutz …"
    lock_requested = Signal()               # "Jetzt sperren" (Ctrl+L)
    customize_requested = Signal()
    settings_requested = Signal()           # "Einstellungen …" (Phase 38)
    expanded_changed = Signal(bool)         # v0.65.6: the user showed or hid the names
    docked_width_changed = Signal(int)      # v0.67.5: the room the page has to leave (not the peek)

    def __init__(self, features=(), parent=None):
        super().__init__(parent)
        self.setObjectName("rail")
        self.setFixedWidth(RAIL_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(CAPSULE_X + 6, 26, CAPSULE_X + 2, 26)
        layout.setSpacing(12)

        self.logo = brand.MarkLabel(40)             # the Compago mark (Figma, 03.12.2026)
        self.logo.setAccessibleName(APP_NAME)
        self._logo_gap = self._column(layout, self.logo)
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
        self.names = {}
        self.expanded = False
        # v0.67.5: with the mouse on the narrow rail it opens over the page (names shown), and
        # closes again when the mouse leaves; the page does not move
        self.peeking = False
        self._peek_timer = QTimer(self)
        self._peek_timer.setSingleShot(True)
        self._peek_timer.setInterval(PEEK_DELAY_MS)
        self._peek_timer.timeout.connect(lambda: self.set_peek(True))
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
            btn.setAccessibleName(tip)           # v0.67.8: no tooltip, the open rail shows the name
            btn.setIcon(_icon(draw))
            self._draws[key] = draw
            self.names[key] = tr("Home") if key == "home" else tip
            btn.setIconSize(QSize(18, 18))
            btn.setCheckable(True)
            btn.setFixedSize(40, 40)
            btn.clicked.connect(lambda checked=False, k=key: self.view_requested.emit(k))
            group.addButton(btn)
            layout.addWidget(btn, alignment=Qt.AlignLeft)
            self.buttons[key] = btn
        self.divider = QFrame()
        self.divider.setObjectName("divider")
        _column_line(self.divider, 28)
        self.divider.hide()
        self._layout = layout
        self.hidden_keys = set()
        layout.addStretch()
        layout = outer

        self.apply_look()

        self.toggle = button("", "railToggle", tr("Seitenleiste mit Namen ein- oder ausblenden (Strg+Alt+S)"))
        self.toggle.setFixedSize(36, 28)
        self.toggle.clicked.connect(lambda: self.set_expanded(not self.expanded))
        self._toggle_gap = self._column(layout, self.toggle)
        self._toggle_icon()

        self.avatar = button("?", "avatar", tr("Profil"))
        self.avatar.setFixedSize(36, 36)
        self._avatar_gap = self._column(layout, self.avatar)
        self._place_column()

        self.menu = QMenu(self)
        self.settings_action = self.menu.addAction(tr("Einstellungen …	Strg+,"))
        self.settings_action.triggered.connect(self.settings_requested.emit)
        self.menu.addSeparator()
        self.reset_action = self.menu.addAction(tr("Profil neu einrichten"))
        self.reset_action.triggered.connect(self.reset_profile_requested.emit)
        self.customize_action = self.menu.addAction(tr("Leiste anpassen …"))
        self.customize_action.triggered.connect(self.customize_requested.emit)
        self.names_action = self.menu.addAction(tr("Namen in der Leiste zeigen	Strg+Alt+S"))
        self.names_action.setCheckable(True)
        self.names_action.triggered.connect(lambda on: self.set_expanded(on))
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
        if not self.expanded and self.width() > theme.opt("rail_width"):
            # v0.67.8: opened over the page – a solid base first, so no strip of the page
            # shows through at the edge (the glass only knows the backdrop, not the page)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(theme.BG)
            r = min(capsule.width() / 2, 28.0)
            painter.drawRoundedRect(capsule, r, r)
        paint_glass(painter, self, rect=capsule, radius=min(capsule.width() / 2, 28.0),   # v0.65.6: wide = a panel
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
            self._layout.insertWidget(index, self.buttons[key], alignment=Qt.AlignLeft)
            index += 1
        if pinned and rest:
            self._layout.insertWidget(index, self.divider, alignment=Qt.AlignLeft)
            index += 1
        for line in self.group_lines:
            self._layout.removeWidget(line)
            line.deleteLater()
        self.group_lines = []
        from compago.features import PILLARS
        previous = None
        for key in rest:
            group = self.pillars.get(key, "")
            if previous is not None and group != previous:
                line = QFrame()
                line.setObjectName("divider")
                _column_line(line, 20)
                line.setProperty("narrow_only", True)
                self._layout.insertWidget(index, line, alignment=Qt.AlignLeft)
                self.group_lines.append(line)
                index += 1
            if group != previous and PILLARS.get(group):
                head = label(PILLARS[group], "railSection")      # v0.65.6: a section title, like the Finder
                head.setProperty("wide_only", True)
                self._layout.insertWidget(index, head)
                self.group_lines.append(head)
                index += 1
            previous = group
            self._layout.insertWidget(index, self.buttons[key], alignment=Qt.AlignLeft)
            index += 1
        shown = set(pinned) | set(rest) | {"home"}
        self.hidden_keys = set(self.buttons) - shown
        for key, btn in self.buttons.items():
            btn.setVisible(key in shown)
            if key not in ("home",) and key not in shown:
                self._layout.addWidget(btn)          # keep it owned by the rail, just hidden
                btn.hide()
        self.divider.setVisible(bool(pinned and rest))
        self._apply_wide()

    # ---- v0.65.6: the sidebar with names (Strg+Alt+S, the button above the profile) ----
    def set_expanded(self, on, animate=True):
        on = bool(on)
        if on == self.expanded:
            return
        self._peek_timer.stop()
        was_peeking, self.peeking = self.peeking, False
        self.expanded = on
        self.names_action.setChecked(on)
        self._toggle_icon()
        start, end = float(self.width()), float(self._width())
        if was_peeking:                          # pinned while open: the page makes room now
            self.docked_width_changed.emit(round(end))
        if on:
            self._apply_wide()                   # names in at once; the rail opens around them
        if animate and self.isVisible() and theme.MOTION_AMOUNT > 0:
            motion.animate(self, "width", start, end, WIDE_MS, self._set_width,
                           motion.SPRING if on else motion.ENTER, self._apply_wide)
        else:
            self._set_width(end)
            self._apply_wide()
        self.expanded_changed.emit(on)

    def _set_width(self, value):
        self.setFixedWidth(round(value))
        if not self.peeking:
            self.docked_width_changed.emit(round(value))

    # ---- v0.67.5: open over the page while the mouse is on the rail ----
    def enterEvent(self, event):
        super().enterEvent(event)
        if not self.expanded and not self.peeking:
            self.set_peek(True)                  # v0.67.6: at once, no waiting

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self._peek_timer.stop()
        if self.peeking and not self.rect().contains(self.mapFromGlobal(QCursor.pos())):
            self.set_peek(False)

    def set_peek(self, on):
        if self.expanded or on == self.peeking:
            return
        if on:
            self.peeking = True
            self.raise_()
            self._apply_wide()
        end = float(WIDE_WIDTH if on else theme.opt("rail_width"))

        def closed():
            self.peeking = False
            self._apply_wide()
        if self.isVisible() and theme.MOTION_AMOUNT > 0:
            motion.animate(self, "width", float(self.width()), end, WIDE_MS, self._set_width,
                           motion.SPRING if on else motion.ENTER, None if on else closed)
        else:
            self._set_width(end)
            if not on:
                closed()

    # ---- v0.67.6: every icon keeps its place whether the rail is narrow, peeking or wide ----
    def _column(self, layout, widget):
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        gap = QSpacerItem(0, 0, QSizePolicy.Fixed, QSizePolicy.Minimum)
        row.addItem(gap)
        row.addWidget(widget)
        row.addStretch()
        layout.addLayout(row)
        return (row, gap, widget)

    def _column_offset(self):
        """Where a 40 px button sits in the narrow rail (it used to be centred there)."""
        inner = theme.opt("rail_width") - (CAPSULE_X + 6) - (CAPSULE_X + 2)
        return max(0, (inner - 40) // 2)

    def _place_column(self):
        off = self._column_offset()
        self._layout.setContentsMargins(off, 0, 0, 0)
        for entry in (getattr(self, "_logo_gap", None), getattr(self, "_toggle_gap", None),
                      getattr(self, "_avatar_gap", None)):
            if entry is None:
                continue
            row, gap, widget = entry
            gap.changeSize(off + (40 - widget.width()) // 2, 0, QSizePolicy.Fixed, QSizePolicy.Minimum)
            row.invalidate()

    def _width(self):
        return WIDE_WIDTH if self.expanded else theme.opt("rail_width")

    def _apply_wide(self):
        wide = self.expanded or self.peeking
        for key, btn in self.buttons.items():
            btn.setText(("  " + self.names[key]) if wide else "")
            btn.setProperty("wide", wide)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            if wide:
                btn.setMinimumWidth(40)
                btn.setMaximumWidth(16777215)
            else:
                btn.setFixedWidth(40)
            self._layout.setAlignment(btn, Qt.Alignment() if wide else Qt.AlignLeft)
        # v0.67.6: section titles only in the pinned wide sidebar; while it only peeks open,
        # nothing is added above the icons, so they do not jump up and down
        for item in self.group_lines:
            item.setVisible(bool(item.property("wide_only")) == self.expanded)
        self.icons.update()

    def _toggle_icon(self):
        self.toggle.setIcon(QIcon(symbols.pixmap("sidebar-simple", 18, theme.MUTED, filled=self.expanded)))
        self.toggle.setIconSize(QSize(18, 18))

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
        if not getattr(self, "peeking", False):          # an open peek keeps its width
            self._set_width(self._width() if hasattr(self, "expanded") else theme.opt("rail_width"))
        if hasattr(self, "_layout"):
            self._place_column()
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
