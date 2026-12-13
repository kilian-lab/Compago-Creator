"""The big clock of the lock and start screen – as LED dot matrix (default) or classic text.

v0.63.2 (developer, 10.12.2026, with a reference picture: digits made of small round dots):
every digit is a 5 × 7 grid; only the lit dots are drawn, each with a soft glow. The colour is
the style's text colour, so light styles get dark dots. Darstellung → Schrift → „Uhr“ switches
back to the classic text clock. Below sits the date as a small caption.
"""

from datetime import datetime

from PySide6.QtCore import QEvent, QPointF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..core.calendar import MONTHS, WEEKDAYS
from . import theme
from compago.i18n import tr

ROWS = 7
# 5 × 7 digits, "#" = a lit dot (classic LED shapes)
GLYPHS = {
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"),
    "3": (".###.", "#...#", "....#", "..##.", "....#", "#...#", ".###."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": ("..##.", ".#...", "#....", "####.", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "...#.", ".##.."),
    ":": (".", ".", "#", ".", "#", ".", "."),
}
DOT = 0.62          # dot diameter as a share of the grid step
GLOW = 2.1          # glow diameter as a share of the grid step


def dots(text):
    """The lit dots of `text` as (column, row) pairs, plus the number of columns."""
    out, col = [], 0
    for i, ch in enumerate(text):
        glyph = GLYPHS.get(ch)
        if glyph is None:
            continue
        if i:
            col += 1                                   # one empty column between characters
        for row, line in enumerate(glyph):
            out += [(col + x, row) for x, c in enumerate(line) if c == "#"]
        col += len(glyph[0])
    return out, col


class DotClock(QWidget):
    """HH:MM as round dots. `step` = grid step in pixels (dot centre to dot centre)."""

    def __init__(self, step=12, parent=None):
        super().__init__(parent)
        self.step = step
        self.text = "00:00"
        self.colon_on = True
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def set_time(self, text, colon_on=True):
        if (text, colon_on) != (self.text, self.colon_on):
            self.text, self.colon_on = text, colon_on
            self.setAccessibleName(text)
            self.updateGeometry()
            self.update()

    def sizeHint(self):
        _, cols = dots(self.text)
        pad = self.step                                # room for the glow
        return QSize(cols * self.step + 2 * pad, ROWS * self.step + 2 * pad)

    def paintEvent(self, event):
        lit, cols = dots(self.text)
        if not lit:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        step = self.step
        left = (self.width() - cols * step) / 2
        top = (self.height() - ROWS * step) / 2
        color = QColor(theme.TEXT_HEX)
        colon = set(self._colon_dots())
        ratio = self.devicePixelRatioF() or 1.0
        for col, row in lit:
            # centres on whole device pixels: every dot gets the same shape at any scaling
            x = round((left + (col + 0.5) * step) * ratio) / ratio
            y = round((top + (row + 0.5) * step) * ratio) / ratio
            alpha = 1.0 if self.colon_on or (col, row) not in colon else 0.35
            glow = QRadialGradient(QPointF(x, y), step * GLOW / 2)
            glow.setColorAt(0.0, theme.with_alpha(color, round(70 * alpha)))
            glow.setColorAt(1.0, theme.with_alpha(color, 0))
            p.setBrush(glow)
            p.drawEllipse(QPointF(x, y), step * GLOW / 2, step * GLOW / 2)
            p.setBrush(theme.with_alpha(color, round(255 * alpha)))
            p.drawEllipse(QPointF(x, y), step * DOT / 2, step * DOT / 2)
        p.end()

    def _colon_dots(self):
        col = 0
        for i, ch in enumerate(self.text):
            if i:
                col += 1
            if ch == ":":
                return [(col, 2), (col, 4)]
            col += len(GLYPHS.get(ch, ("",))[0])
        return []


def date_caption(now):
    return tr("{weekday}, {day}. {month}", weekday=WEEKDAYS[now.weekday()], day=now.day,
              month=MONTHS[now.month - 1])


class ClockBlock(QWidget):
    """Clock + date caption; the style (dots / classic) comes from Darstellung.

    `room`: hide the clock when the page around it is lower than this (the start card is tall).
    """

    def __init__(self, step=12, room=0, parent=None):
        super().__init__(parent)
        self.room = room
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)     # no gap when the page is tall
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        self.dots = DotClock(step)
        self.classic = QLabel("")
        self.classic.setObjectName("lockClock")
        theme.tabular(self.classic)
        self.caption = QLabel("")
        self.caption.setObjectName("lockDate")
        box.addWidget(self.dots, alignment=Qt.AlignHCenter)
        for label in (self.classic, self.caption):
            label.setAlignment(Qt.AlignCenter)
            label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            box.addWidget(label)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.tick)
        self._watched = None

    def style_name(self):
        return theme.opt("clock_style")

    def tick(self):
        now = datetime.now()
        dotted = self.style_name() == "dots"
        self.dots.setVisible(dotted)
        self.classic.setVisible(not dotted)
        if self.caption.property("dots") != dotted:
            self.caption.setProperty("dots", dotted)
            self.caption.style().unpolish(self.caption)
            self.caption.style().polish(self.caption)
        blink = dotted and not theme.REDUCED_MOTION
        self.dots.set_time(now.strftime("%H:%M"), colon_on=not blink or now.second % 2 == 0)
        self.classic.setText(now.strftime("%H:%M"))
        self.caption.setText(date_caption(now))
        self._timer.start(1000 - now.microsecond // 1000 + 5)        # next full second

    def showEvent(self, event):
        super().showEvent(event)
        if self.room and self.parentWidget() is not None and self._watched is None:
            self._watched = self.parentWidget()
            self._watched.installEventFilter(self)
        self.tick()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        if obj is self._watched and event.type() == QEvent.Resize:
            self.setVisible(obj.height() >= self.room)
        return False

    def stop(self):
        self._timer.stop()


__all__ = ["GLYPHS", "DotClock", "ClockBlock", "dots", "date_caption"]
