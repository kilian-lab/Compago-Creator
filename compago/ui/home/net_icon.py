"""Small network icon painted with QPainter: 4 signal bars (Wi-Fi) or a plug (LAN)."""

import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .. import theme

W, H = 22, 16


class NetIcon(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(W, H)
        self._kind = "offline"
        self._signal = None

    def set_status(self, kind, signal=None):
        self._kind, self._signal = kind, signal
        self.update()

    def filled_bars(self):
        """Wi-Fi: 1 bar per started 25 % (85 % -> 4). Otherwise 0."""
        if self._kind != "wifi" or not self._signal:
            return 0
        return min(4, max(1, math.ceil(self._signal / 25)))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        if self._kind == "lan":
            # plug: a rounded box with three little pins on top
            p.setBrush(theme.ACCENT)
            p.drawRoundedRect(QRectF(4, 6, 14, 9), 2, 2)
            for x in (6, 10, 14):
                p.drawRect(QRectF(x, 2, 2, 4))
            return
        bar_w, gap = 4, 2
        on = self.filled_bars()
        for i in range(4):
            h = H * (i + 1) / 4
            p.setBrush(theme.ACCENT if i < on else theme.TRACK)
            p.drawRoundedRect(QRectF(i * (bar_w + gap), H - h, bar_w, h), 1, 1)
