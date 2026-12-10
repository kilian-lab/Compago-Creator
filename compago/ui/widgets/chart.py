"""A small bar/line chart with axes (was part of the Daten page until Phase 55; used by
Zeit, Projekte, Verlauf, YouTube-Studio and the Home activity widget)."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ...core import datasets as rules
from .. import motion, theme
from .common import de_number
from compago.i18n import tr

SERIES_COLORS = [QColor(theme.ACCENT_HEX), QColor("#8FD3F0")]


class Chart(QWidget):
    """Line or bar chart for one or two series of (x, y). Painted with QPainter (no library)."""

    def __init__(self):
        super().__init__()
        self.series, self.kind, self.names = [], "line", []
        self.grow = 1.0                          # new data grows up from the baseline
        self.setMinimumHeight(240)

    def set_data(self, series, names, kind="line"):
        changed = series != self.series or kind != self.kind
        self.series, self.names, self.kind = series, names, kind
        if changed:
            motion.animate(self, "grow", 0.0, 1.0, motion.DATA_MS, self._grow_to)
        self.update()

    def _grow_to(self, value):
        self.grow = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(44, 10, -10, -34)
        xs = sorted({x for s in self.series for x, _ in s}, key=lambda v: (isinstance(v, str), v))
        ys = [y for s in self.series for _, y in s]
        p.setPen(QColor(theme.DIM_HEX))
        if not xs or not ys:
            p.drawText(self.rect(), Qt.AlignCenter, tr("Keine Zahlen für das Diagramm"))
            return
        low, high = min(0.0, min(ys)), max(ys)
        if high == low:
            high = low + 1
        font = QFont(self.font())                   # the chosen font (was the system default)
        if theme.PIXEL_GRID:
            font.setPixelSize(theme.font_px(11))
        else:
            font.setPointSizeF(8)
        p.setFont(font)
        for i in range(5):                                         # grid + y labels
            y = rect.bottom() - rect.height() * i / 4
            p.setPen(QPen(theme.ink(22), 1))
            p.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            p.setPen(QColor(theme.MUTED_HEX))
            p.drawText(QRectF(0, y - 8, 40, 16), Qt.AlignRight | Qt.AlignVCenter,
                       de_number(low + (high - low) * i / 4, 0 if high - low >= 8 else 1))
        step = rect.width() / max(len(xs), 1)
        every = max(1, int(70 // max(step, 1)) + 1)                 # ~70 px per x label
        for i, x in enumerate(xs):
            if i % every == 0:
                text = rules.show(x, "date")[:6] if isinstance(x, str) and len(x) == 10 and x[4] == "-" else str(x)
                p.drawText(QRectF(rect.left() + i * step, rect.bottom() + 6, 70, 20), Qt.AlignLeft, text)
        index = {x: i for i, x in enumerate(xs)}
        for n, s in enumerate(self.series):
            color = SERIES_COLORS[n % len(SERIES_COLORS)]
            pts = [(index[x], y) for x, y in s]
            def to_y(v, i=0):                      # bar by bar: later bars start a little later
                late = 0.4 * i / max(len(xs) - 1, 1)
                grow = min(1.0, max(0.0, (self.grow - late) / 0.6)) if self.grow < 1 else 1.0
                return rect.bottom() - (v - low) / (high - low) * rect.height() * grow
            if self.kind == "bar":
                width = step / (len(self.series) + 1)
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                for i, y in pts:
                    left = rect.left() + i * step + width * (n + 0.5)
                    p.drawRoundedRect(QRectF(left, to_y(y, i), width * 0.9, to_y(low, i) - to_y(y, i)), 3, 3)
            else:
                p.setPen(QPen(color, 2))
                points = [QPointF(rect.left() + i * step + step / 2, to_y(y, i)) for i, y in pts]
                for a, b in zip(points, points[1:]):
                    p.drawLine(a, b)
                p.setBrush(color)
                for pt in points:
                    p.drawEllipse(pt, 2.5, 2.5)
        p.end()
