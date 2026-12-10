"""Round gauge (0..100 %) painted with QPainter."""

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .. import motion, theme

SIZE = 86
STROKE = 7
GLOW_PX = 4


class Ring(QWidget):
    def __init__(self, color=None, parent=None):
        super().__init__(parent)
        self._color = color or theme.ACCENT
        self._value = None                     # None = no reading ("–")
        self._shown = 0.0                      # glides towards the value
        self.setFixedSize(SIZE, SIZE)

    def set_value(self, value):
        self._value = None if value is None else max(0.0, min(float(value), 100.0))
        if self._value is None:
            self._show(0.0)
        else:
            motion.animate(self, "value", self._shown, self._value, motion.DATA_MS, self._show)

    def _show(self, value):
        # each step repaints the glass behind the ring, too: only draw steps one can see
        if abs(value - self._shown) < 1.0 and value != (self._value or 0.0):
            return
        self._shown = value
        self.update()

    def value(self):
        return self._value

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        inset = STROKE / 2 + GLOW_PX                # room for the soft glow
        box = QRectF(inset, inset, SIZE - 2 * inset, SIZE - 2 * inset)

        p.setPen(QPen(theme.ink(22), STROKE, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(box)                          # glass track
        if self._value is not None and self._shown > 0.1:
            span = int(-self._shown / 100 * 360 * 16)   # 1/16 degree, clockwise from 12 o'clock
            for extra, alpha in ((8, 18), (4, 34)):     # soft glow: wider, fainter strokes
                p.setPen(QPen(theme.with_alpha(self._color, alpha), STROKE + extra,
                              Qt.SolidLine, Qt.RoundCap))
                p.drawArc(box, 90 * 16, span)
            p.setPen(QPen(self._color, STROKE, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, 90 * 16, span)

        font = QFont(self.font())
        font.setPixelSize(theme.font_px(17))
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(theme.TEXT)
        text = "–" if self._value is None else f"{self._value:.0f}%"
        p.drawText(self.rect(), Qt.AlignCenter, text)
