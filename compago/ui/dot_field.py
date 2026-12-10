"""The left half of the first start: the Compago mark, very large, drawn as a field of dots.

v0.64.2 (Kilian, 10.12.2026: the first start "so ähnlich" like a split sign-in screen with a
dot-matrix picture on the left). The mark already carries a dot raster, and the clock on the lock
screen is a dot matrix – so the big picture is the mark itself in that raster, cropped by the
window edges. Neutral grey dots on the background: the picture is quiet, the form on the right
keeps the one accent colour.

How it is drawn: the two links of the mark are painted once into tiny masks, one pixel per grid
cell. Each cell's coverage sets the size of its dot. The light link gets brighter dots than the
dark one, so the two links still read apart. A faint dither around the mark fades towards the
form. The finished field is cached as a pixmap and only redrawn when the size changes.
"""

import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QWidget

from . import brand, theme

STEP = 7                 # px between dot centres
MAX_R = 2.4              # radius of a fully covered cell
LIGHT_ALPHA = 150        # the light link: brighter dots …
DARK_ALPHA = 78          # … the dark link: dimmer ones
HAZE_ALPHA = 34          # the faint field around the mark


def _mask(path, transform, cols, rows):
    """Coverage 0..255 per grid cell of `path` (QImage, one pixel per cell)."""
    image = QImage(cols, rows, QImage.Format_Grayscale8)
    image.fill(0)
    p = QPainter(image)
    p.setRenderHint(QPainter.Antialiasing)
    p.setTransform(transform)
    p.fillPath(path, QColor(255, 255, 255))
    p.end()
    return image


def _noise(x, y):
    """Stable pseudo-random 0..1 per cell (no flicker between redraws)."""
    v = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
    return v - math.floor(v)


class DotField(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dotField")
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self._pixmap = None

    def minimumSizeHint(self):
        return QSize(0, 0)

    def resizeEvent(self, event):
        self._pixmap = None
        super().resizeEvent(event)

    def refresh_look(self):
        self._pixmap = None
        self.update()

    def paintEvent(self, event):
        if self._pixmap is None or self._pixmap.size() != self.size() * self.devicePixelRatioF():
            self._pixmap = self._render()
        QPainter(self).drawPixmap(0, 0, self._pixmap)

    # ---------------------------------------------------------------------------------
    def _transform(self, cols, rows):
        """Grid coordinates of the mark: about 1.25 window heights tall, its lower left part
        running past the left and bottom edges (a crop, not a centred logo)."""
        box = brand.BOX
        scale = rows * 1.25 / box.height()
        t = QTransform()
        t.translate(cols * 0.56 - box.center().x() * scale, rows * 0.58 - box.center().y() * scale)
        t.scale(scale, scale)
        return t

    def _render(self):
        ratio = self.devicePixelRatioF()
        w, h = max(1, self.width()), max(1, self.height())
        pixmap = QPixmap(round(w * ratio), round(h * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(QColor(theme.BG_HEX))
        cols, rows = w // STEP + 2, h // STEP + 2
        light, dark = brand._paths()
        transform = self._transform(cols, rows)
        light_mask, dark_mask = _mask(light, transform, cols, rows), _mask(dark, transform, cols, rows)
        ink = QColor(theme.TEXT_HEX)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for gy in range(rows):
            for gx in range(cols):
                dark_cover = dark_mask.pixelColor(gx, gy).red() / 255   # the dark link lies on top
                light_cover = light_mask.pixelColor(gx, gy).red() / 255 * (1 - dark_cover)
                fade = max(0.0, 1 - gx / cols * 1.15)                    # quieter towards the form
                if dark_cover or light_cover:
                    cover = dark_cover + light_cover
                    alpha = (DARK_ALPHA * dark_cover + LIGHT_ALPHA * light_cover) / cover
                    radius = MAX_R * (0.55 + 0.45 * cover)
                else:
                    # the haze: denser near the mark's lower left, a few random gaps like a print
                    if _noise(gx, gy) > 0.55 + 0.4 * (1 - fade):
                        continue
                    alpha, radius = HAZE_ALPHA * fade, MAX_R * 0.5
                alpha *= max(0.0, min(1.0, (cols - 2 - gx) / (cols * 0.4))) ** 1.6   # soft edge to the form
                if alpha < 4:
                    continue
                ink.setAlpha(round(alpha))
                p.setBrush(ink)
                p.drawEllipse(QPointF(gx * STEP + STEP / 2, gy * STEP + STEP / 2), radius, radius)
        p.end()
        return pixmap


__all__ = ["DotField", "STEP"]
