"""Small building blocks shared by Home and the feature pages."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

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
            item.widget().deleteLater()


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
        self.body = QVBoxLayout()
        self.body.setSpacing(16)
        outer.addLayout(self.body, 1)
        if theme.DENSITY != 1.0 or theme.opt("content"):
            self.refresh_look()

    def refresh_look(self):
        """After an appearance change: margins and width."""
        d = theme.DENSITY
        self.layout().setContentsMargins(round(56 * d), round(36 * d), round(56 * d), round(36 * d))
        self.body.setSpacing(round(16 * d))
        for card in self.findChildren(Card):
            card.refresh_look()
        limit = theme.opt("content")
        self.setMaximumWidth(limit if limit >= 600 else 16777215)

    # ---- v0.65.6: a large title that gets smaller while the page's list scrolls (like iOS) ----
    TITLE_PX, SMALL_TITLE_PX, SQUEEZE_PX = theme.px("large_title"), theme.px("title2"), 96

    def showEvent(self, event):
        super().showEvent(event)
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
