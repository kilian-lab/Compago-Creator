"""Small building blocks shared by Home and the feature pages."""

import shiboken6
from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractScrollArea, QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QPushButton,
                               QSizePolicy, QSpacerItem,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import theme
from ..glass import GlassFrame


# v0.65.1: titles and field labels are written normally, not in capitals (Apple style). Many
# translations are stored in capitals ("TITEL", "COLLECTION"), so they are calmed down here.
QUIET_CAPS = ("sectionLabel", "cardTitle", "fieldLabel")
ACRONYMS = {"KI", "AI", "IA", "CPU", "GPU", "RAM", "OBS", "KW", "API", "URL", "CSV", "PDF", "ID", "OK", "TV", "USB"}
_SMALL_DE = {"du", "dein", "deine", "deinen", "mit", "und", "oder", "von", "vom", "im", "in", "zum", "zur",
             "der", "die", "das", "den", "pro", "je", "auf", "für", "am", "an", "ab", "bis", "was", "wie",
             "machst", "zu", "aus", "nach", "bei", "über", "unter", "letzte", "letzten", "nächste", "nächsten"}


def calm_caps(text):
    """'DEIN ZIEL' -> 'Dein Ziel', 'PLATFORMS IN COMPARISON' -> 'Platforms in comparison'.
    Text that is not all capitals is left alone; acronyms (KI, CPU, OBS) stay as they are."""
    if not text or not text.isupper():
        return text
    from compago import i18n
    german = i18n.language() == "de"

    def one(part, first):
        core = part.strip("·:,()+–")
        if core in ACRONYMS:
            return part
        if first or (german and core.lower() not in _SMALL_DE):
            lead = len(part) - len(part.lstrip("·:,()+–"))
            return part[:lead] + part[lead:lead + 1] + part[lead + 1:].lower()
        return part.lower()

    words = []
    for i, word in enumerate(text.split(" ")):
        parts = word.split("-")                             # GLAS-STÄRKE -> Glas-Stärke, KI-CHAT -> KI-Chat
        words.append("-".join(one(p, i == 0 or k > 0) for k, p in enumerate(parts)))
    return " ".join(words)


# v0.66.0 (P6): labels that show changing numbers use figures of equal width (tnum)
TABULAR = ("chartFigure", "statValue", "procValue", "netSpeed", "focusClock", "lockClock")


def label(text, name=None, wrap=False):
    if name in QUIET_CAPS:
        text = calm_caps(text)
    lbl = QLabel(text)
    if name:
        lbl.setObjectName(name)
    if name in TABULAR:
        theme.tabular(lbl)
    lbl.setWordWrap(wrap)
    return lbl


def more(text):
    """v0.66.0 (P6): a button that opens another window says so with "…" (Apple's rule)."""
    return text if text.rstrip().endswith("…") else f"{text} …"


def button(text, name, tooltip=None, opens_window=False):
    btn = QPushButton(more(text) if opens_window else text)
    btn.setObjectName(name)
    btn.setCursor(Qt.PointingHandCursor)
    if tooltip:
        btn.setToolTip(tooltip)
    from ..pills import make_pill          # Phase 53b: real pill shape
    return make_pill(btn)


class ElidedLabel(QLabel):
    """One-line label that shortens its text with "…" when there isn't room."""

    def __init__(self, text="", name=None):
        super().__init__()
        if name:
            self.setObjectName(name)
        self._full = text
        self.setMinimumWidth(10)
        self.setText(text)

    def setText(self, text):
        self._full = text
        self.setToolTip(text)
        self._elide()

    def full_text(self):
        return self._full

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._elide()

    def _elide(self):
        shown = self.fontMetrics().elidedText(self._full, Qt.ElideRight, max(self.width(), 10))
        super().setText(shown)


def de_number(value, digits=1):
    """German number format: 9.4 -> '9,4'."""
    return f"{value:.{digits}f}".replace(".", ",")


def scroll_list():
    """An invisible scroll area with a vertical list inside.

    Returns (scroll_area, layout); add widgets to `layout`, a stretch keeps them on top.
    """
    area = QScrollArea()
    area.setObjectName("plain")
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QWidget()
    layout = QVBoxLayout(inner)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(6)
    layout.addStretch()
    area.setWidget(inner)
    return area, layout


def clear_list(layout):
    """Remove every widget from a scroll_list() layout (keeps the final stretch)."""
    while layout.count() > 1:
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()        # v0.67.11: not painted once more before it is deleted
            item.widget().deleteLater()


STACKED_MIN_H = 300      # a stacked panel keeps at least this height, the page scrolls instead


def _panels(layout):
    """The framed panels (cards, columns) placed directly in a horizontal box layout."""
    found = []
    for i in range(layout.count()):
        w = layout.itemAt(i).widget()
        if isinstance(w, QFrame) and not isinstance(w, (QLabel, QAbstractScrollArea)):
            found.append(w)
    return found


def _regrid(grid, narrow, width):
    """A grid of cards gets fewer columns in a narrow window (and its own back when wide)."""
    items = [grid.itemAt(i) for i in range(grid.count())]
    widgets = [i.widget() for i in items]
    if len(widgets) < 2 or not all(isinstance(w, QFrame) and not isinstance(w, QLabel) for w in widgets):
        return
    if narrow and width:
        saved = grid.property("wide_places")
        if not saved:
            places = [grid.getItemPosition(i) for i in range(grid.count())]
            columns = max(c + cs for _r, c, _rs, cs in places)
            if columns < 2:
                return
            grid.setProperty("wide_places", [(id(w),) + tuple(p) for w, p in zip(widgets, places)])
        gap = max(0, grid.horizontalSpacing())
        widest = max(w.minimumSizeHint().width() for w in widgets)
        cols = max(1, min(len(widgets), (width + gap) // max(1, widest + gap)))
        order = sorted(widgets, key=lambda w: grid.getItemPosition(grid.indexOf(w))[:2])
        for w in order:
            grid.removeWidget(w)
        for n, w in enumerate(order):
            grid.addWidget(w, n // cols, n % cols)
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        for c in range(cols, grid.columnCount()):
            grid.setColumnStretch(c, 0)
    elif not narrow and grid.property("wide_places"):
        places = {p[0]: p[1:] for p in grid.property("wide_places")}
        grid.setProperty("wide_places", None)
        if set(places) != {id(w) for w in widgets}:
            return                          # the page refilled the grid meanwhile
        for w in widgets:
            grid.removeWidget(w)
        for w in widgets:
            r, c, rs, cs = places[id(w)]
            grid.addWidget(w, r, c, rs, cs)
            grid.setColumnStretch(c, 1)


def reflow(root, narrow, width=None):
    """Stack side-by-side panels below each other in a narrow window, and back again.

    Horizontal box layouts that hold two or more framed panels change direction. Rows of
    chips and buttons that are wider than `width` become a FlowRow that wraps (and still
    looks like a plain row once the window is wide again)."""
    stack, seen = [root], []
    while stack:
        layout = stack.pop()
        seen.append(layout)
        for i in range(layout.count()):
            item = layout.itemAt(i)
            if item.layout() is not None:
                stack.append(item.layout())
            elif item.widget() is not None and item.widget().layout() is not None:
                stack.append(item.widget().layout())
            elif isinstance(item.widget(), QScrollArea) and item.widget().widget() is not None \
                    and item.widget().widget().layout() is not None:
                stack.append(item.widget().widget().layout())
        if isinstance(layout, QGridLayout):
            _regrid(layout, narrow, width)
        if not isinstance(layout, QBoxLayout):
            continue
        panels = _panels(layout)
        if len(panels) < 2:
            continue
        tall = [w for w in panels if w.findChild(QAbstractScrollArea) is not None or w.sizeHint().height() >= 200]
        if not tall and not layout.property("stacked"):
            continue                    # a row of small tiles (numbers) stays a row
        horizontal = layout.direction() in (QBoxLayout.LeftToRight, QBoxLayout.RightToLeft)
        stacked = layout.property("stacked") is True
        if narrow and horizontal:
            layout.setDirection(QBoxLayout.TopToBottom)
            layout.setProperty("stacked", True)
            for w in panels:
                w.setProperty("wide_min_h", w.minimumHeight())
                if w in tall:
                    w.setMinimumHeight(max(w.minimumHeight(), STACKED_MIN_H))
        elif not narrow and stacked:
            layout.setDirection(QBoxLayout.LeftToRight)
            layout.setProperty("stacked", False)
            for w in panels:
                w.setMinimumHeight(w.property("wide_min_h") or 0)
    if narrow and width:
        for layout in reversed(seen):           # deepest rows first
            if (isinstance(layout, QBoxLayout) and layout.direction() == QBoxLayout.LeftToRight
                    and layout.count() >= 2
                    and layout.minimumSize().width() > width * 0.6):
                _flowify(layout)


def _fills(item):
    """Cards and panels (not buttons, chips or labels) widen to fill a wrapped line."""
    w = item.widget()
    return (w is not None and (isinstance(w, QFrame) and not isinstance(w, (QLabel, QAbstractScrollArea))
                               or w.objectName() == "flowGroup"
                               or _expands(w.sizePolicy()) and not isinstance(w, QPushButton)))


def _expands(policy):
    return bool(policy.horizontalPolicy().value & QSizePolicy.PolicyFlag.ExpandFlag.value)


class FlowRow(QLayout):
    """A row of chips and buttons that wraps onto further lines when it does not fit.

    While everything fits on one line it behaves like a QHBoxLayout (stretches and
    expanding widgets share the free space, items are centred vertically), so a wide
    window looks exactly as before."""

    def __init__(self, parent=None, spacing=8):
        super().__init__(parent)
        self._items = []
        self.setSpacing(spacing)

    # --- QLayout plumbing
    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Horizontal

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, apply=True)

    def sizeHint(self):
        m = self.contentsMargins()
        visible = self._visible()
        w = sum(i.sizeHint().width() for i in visible) + self.spacing() * max(0, len(visible) - 1)
        h = max((i.sizeHint().height() for i in visible), default=0)
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def minimumSize(self):
        m = self.contentsMargins()
        visible = self._visible()
        w = max((i.minimumSize().width() for i in visible), default=0)
        h = max((i.minimumSize().height() for i in visible), default=0)
        return QSize(w + m.left() + m.right(), h + m.top() + m.bottom())

    def _visible(self):
        return [i for i in self._items if not i.isEmpty() and i.spacerItem() is None]

    def _place(self, rect, apply):
        m = self.contentsMargins()
        area = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        gap = self.spacing()
        widths = {id(i): i.sizeHint().width() for i in self._visible()}
        one_line = sum(widths.values()) + gap * max(0, len(widths) - 1)
        if one_line <= area.width():
            return self._place_line(area, apply, one_line) + m.top() + m.bottom()
        # wrap: fill lines left to right; cards on a line share its free space
        lines, line, used = [], [], 0
        for item in self._visible():
            w = min(item.sizeHint().width(), area.width())
            if line and used + gap + w > area.width():
                lines.append(line)
                line, used = [], 0
            used += (gap if line else 0) + w
            line.append((item, w))
        if line:
            lines.append(line)
        y = area.y()
        for n, line in enumerate(lines):
            line_h = max(item.sizeHint().height() for item, _w in line)
            grow = [item for item, _w in line if _fills(item)]
            free = area.width() - sum(w for _i, w in line) - gap * (len(line) - 1)
            if grow and n == len(lines) - 1 and len(lines) > 1:
                # last line: cards keep the width of the line above so the grid stays even
                above = lines[n - 1]
                free = min(free, max(0, sum(w for _i, w in above) // max(1, len(above)) * len(grow)
                                     - sum(w for i, w in line if i in grow)))
            share = free // len(grow) if grow else 0
            x = area.x()
            for item, w in line:
                w += share if item in grow else 0
                if apply:
                    item.setGeometry(QRect(x, y, w, line_h if item in grow else item.sizeHint().height()))
                x += w + gap
            y += line_h + gap
        return max(0, y - gap - area.y()) + m.top() + m.bottom()

    def _place_line(self, area, apply, used):
        """Everything fits: lay out like a QHBoxLayout."""
        items = [i for i in self._items if not i.isEmpty() or i.spacerItem() is not None]
        free = max(0, area.width() - used)
        springs = [i for i in items if i.spacerItem() is not None
                   and _expands(i.spacerItem().sizePolicy())]
        if not springs:
            springs = [i for i in items if i.spacerItem() is None and i.widget() is not None
                       and _expands(i.widget().sizePolicy())]
        share = free // len(springs) if springs else 0
        line_h = max((i.sizeHint().height() for i in items if i.spacerItem() is None), default=0)
        if apply:
            x = area.x()
            for item in items:
                if item.spacerItem() is not None:
                    x += item.sizeHint().width() + (share if item in springs else 0)
                    continue
                hint = item.sizeHint()
                w = hint.width() + (share if item in springs else 0)
                h = min(hint.height(), max(line_h, area.height()))
                item.setGeometry(QRect(x, area.y() + (max(line_h, area.height()) - h) // 2, w, h))
                x += w + self.spacing()
        return line_h


def _flowify(box):
    """Move the items of a horizontal QHBoxLayout into a FlowRow at the same place.
    Rows that hold nested layouts are left alone (they cannot move safely)."""
    parent = box.parent()
    if box.property("flowed"):
        return None
    owner = parent if isinstance(parent, QWidget) and parent.layout() is box else None
    if owner is None:
        if not isinstance(parent, QBoxLayout):
            return None
        index = parent.indexOf(box)
        if index < 0:
            return None
    flow = FlowRow(spacing=max(6, box.spacing()))
    flow.setContentsMargins(box.contentsMargins())
    while box.count():
        item = box.takeAt(0)
        if item.widget() is not None:
            flow.addWidget(item.widget())
        elif item.layout() is not None:          # a nested group moves as one piece
            sub = item.layout()
            sub.setParent(None)
            holder = QWidget(box.parentWidget())
            holder.setObjectName("flowGroup")
            holder.setLayout(sub)
            flow.addWidget(holder)
        elif item.spacerItem() is not None:
            flow.addItem(QSpacerItem(item.spacerItem().sizeHint().width(), 0,
                                     item.spacerItem().sizePolicy().horizontalPolicy(),
                                     QSizePolicy.Minimum))
    box.setProperty("flowed", True)
    if owner is not None:                   # the row is the widget's own layout: swap it
        shiboken6.delete(box)
        owner.setLayout(flow)
        return flow
    stretch = parent.stretch(index)
    parent.takeAt(index)
    parent.insertLayout(index, flow, stretch)
    return flow


class _PageBody(QWidget):
    """The inside of a page's scroll area. Wide, it fits the window exactly like before
    (no height-for-width, so wrapped text never makes the page taller than the window);
    narrow, it takes its natural height and the page scrolls."""

    narrow = False

    def hasHeightForWidth(self):
        return self.narrow and super().hasHeightForWidth()

    def heightForWidth(self, width):
        # QScrollArea asks the layout directly whether it has height-for-width, so say "no
        # extra height" here as well while wide
        return super().heightForWidth(width) if self.narrow else 0

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        return hint if self.narrow else QSize(hint.width(), 0)


class FeaturePage(QWidget):
    """Frame for a feature page: big title, muted subtitle, optional info on the right,
    then `self.body` for the feature's own content. Same margins as Home.

    `open_requested(item_type, item_id)` asks the shell to show an item in its own
    feature (e.g. a task row in a project opens the task). `open_item(id)` is called
    on the page that owns the item type.
    """

    open_requested = Signal(str, int)

    def __init__(self, title, subtitle, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(56, 36, 56, 36)
        outer.setSpacing(0)
        head = QHBoxLayout()
        text = QVBoxLayout()
        text.setSpacing(4)
        self.title_label = label(title, "pageTitle")
        self.subtitle_label = label(subtitle, "muted")
        text.addWidget(self.title_label)
        text.addWidget(self.subtitle_label)
        head.addLayout(text)
        head.addStretch()
        self.info_label = label("", "dim")              # e.g. "6 Beiträge"
        head.addWidget(self.info_label, alignment=Qt.AlignBottom)
        outer.addLayout(head)
        outer.addSpacing(22)
        # v0.67.1: the body sits in an invisible scroll area. Wide, it fits exactly and never
        # scrolls; in a narrow window (Snap in thirds) side-by-side panels stack and scroll.
        self.body_scroll = QScrollArea()
        self.body_scroll.setObjectName("plain")
        self.body_scroll.setWidgetResizable(True)
        self.body_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body_scroll.setFrameShape(QFrame.NoFrame)
        inner = _PageBody()
        inner.setObjectName("pageBody")
        self.body = QVBoxLayout(inner)
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(16)
        self.body_scroll.setWidget(inner)
        self.body.setSizeConstraint(QLayout.SetNoConstraint)
        outer.addWidget(self.body_scroll, 1)
        self._narrow = False
        if theme.DENSITY != 1.0 or theme.opt("content"):
            self.refresh_look()

    # ---- v0.67.1: narrow windows (Windows Snap in thirds, half a laptop screen) ----
    NARROW_PX = 640          # below this page width, side-by-side panels stack

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._check_narrow()

    def _check_narrow(self):
        if not self.isVisible():
            return                  # a page still being built has a made-up size: wait until it shows
        narrow = self.width() < self.NARROW_PX
        if narrow != self._narrow:
            self._narrow = narrow
            # after this resize is done: changing layouts while Qt lays them out crashes
            QTimer.singleShot(0, self._reflow)
            self.subtitle_label.setWordWrap(narrow)
            self.refresh_look()

    def _reflow(self):
        inner = self.body.parentWidget()
        inner.narrow = self._narrow
        self._fit_body()
        self.body.invalidate()
        reflow(self.body, self._narrow, self.width() - 2 * round(20 * theme.DENSITY))

    def _fit_body(self):
        """Wide: the body is pressed into the window like before (no minimum from its layout).
        Narrow: it keeps its minimum height and the page scrolls."""
        inner = self.body.parentWidget()
        if self._narrow:
            self.body.setSizeConstraint(QLayout.SetDefaultConstraint)
        else:
            self.body.setSizeConstraint(QLayout.SetNoConstraint)
            inner.setMinimumSize(0, 0)

    def _margins(self):
        d = theme.DENSITY
        side, top = (20, 24) if getattr(self, "_narrow", False) else (56, 36)
        return round(side * d), round(top * d)

    def refresh_look(self):
        """After an appearance change: margins and width."""
        d = theme.DENSITY
        side, top = self._margins()
        self.layout().setContentsMargins(side, top, side, top)
        self.body.setSpacing(round(16 * d))
        for card in self.findChildren(Card):
            card.refresh_look()
        limit = theme.opt("content")
        self.setMaximumWidth(limit if limit >= 600 else 16777215)

    # ---- v0.65.6: a large title that gets smaller while the page's list scrolls (like iOS) ----
    TITLE_PX, SMALL_TITLE_PX, SQUEEZE_PX = theme.px("large_title"), theme.px("title2"), 96

    def showEvent(self, event):
        super().showEvent(event)
        self._check_narrow()
        from PySide6.QtWidgets import QAbstractScrollArea
        seen = self.__dict__.setdefault("_followed", set())
        for area in self.findChildren(QAbstractScrollArea):
            if id(area) not in seen:
                seen.add(id(area))
                area.verticalScrollBar().valueChanged.connect(
                    lambda value, a=area: self._squeeze_title(a, value))

    def _squeeze_title(self, area, value):
        if area.height() < 240:                 # a small list inside a card does not move the title
            return
        t = min(1.0, max(0, value) / self.SQUEEZE_PX)
        px = round(self.TITLE_PX - (self.TITLE_PX - self.SMALL_TITLE_PX) * t)
        if px == getattr(self, "_title_px", self.TITLE_PX):
            return
        self._title_px = px
        self.title_label.setStyleSheet("" if px == self.TITLE_PX else
                                       f"font-size: {px}px; letter-spacing: {theme.tracking(px)}px;")
        self.subtitle_label.setVisible(px > self.SMALL_TITLE_PX + 4 and bool(self.subtitle_label.text()))

    def refresh(self):
        """Feature pages reload their data from the database when shown."""

    def open_item(self, item_id):
        """Show one item (override in features that own an item type)."""


class Card(GlassFrame):
    """Glass panel with a title row (sentence case since v0.65.1, like Apple's widget titles).

    Subclasses add their content to `self.body`; extra header widgets (buttons,
    counters) go into `self.header` after the stretch.
    """

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(22, 20, 22, 20)
        self.body.setSpacing(12)
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        self.title_label = label(title, "cardTitle")
        self.header.addWidget(self.title_label)
        self.header.addStretch()
        self.body.addLayout(self.header)

    def showEvent(self, event):
        super().showEvent(event)
        if theme.DENSITY != 1.0 and not hasattr(self, "_base"):
            self.refresh_look()

    def refresh_look(self):
        if not hasattr(self, "_base"):                 # some cards have their own margins
            m = self.body.contentsMargins()
            self._base = (m.left(), m.top(), m.right(), m.bottom(), self.body.spacing())
        d = theme.DENSITY
        self.body.setContentsMargins(*(round(v * d) for v in self._base[:4]))
        self.body.setSpacing(round(self._base[4] * d))
