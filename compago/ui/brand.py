"""The Compago mark (Figma "Compago · Technisch und Salbeigrün", 03.12.2026).

Painted with QPainter from the exact Figma geometry in brand_shapes.py: the light link, the
dark link and its sage dot raster (clipped to the dark link, as the Figma mask does). Sharp
at every size, no SVG renderer needed.

In the Compago colours (the default look) the mark uses the Figma colours exactly. With another
accent (a preset or the user's own colour) it takes that accent, so it always fits the theme.

- paint_mark(painter, rect)          the mark, centred in rect, aspect kept
- mark_pixmap(size)                  cached pixmap (high-DPI aware)
- app_icon()                         window/taskbar icon: the mark on a dark rounded tile
- MarkLabel                          a QWidget that shows the mark
- Wordmark                           mark + "Compago" in a row or a column
"""

import re
from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import brand_shapes as shapes
from . import theme

from compago import APP_NAME

NAME = APP_NAME
TAGLINE = "Die App wächst mit dir"           # v0.64.0, translated with tr() where it is shown
SAGE = shapes.LIGHT_COLOR                   # #D5E3BE – the Compago accent
SAGE_BG = "#0B0E0B"                         # the Figma background
# the mark's own box inside the Figma frame (both links together)
_DARK_W, _DARK_H = 139.86, 179.812
_LIGHT_W, _LIGHT_H = 143.64, 149.499
BOX = QRectF(shapes.LIGHT_AT[0], shapes.DARK_AT[1],
             shapes.DARK_AT[0] + _DARK_W - shapes.LIGHT_AT[0],
             shapes.LIGHT_AT[1] + _LIGHT_H - shapes.DARK_AT[1])


def path_from_svg(d):
    """QPainterPath from an SVG path with absolute M, L, H, V, C, Z (what Figma exports here)."""
    path = QPainterPath()
    tokens = re.findall(r"[A-DF-Za-df-z]|-?\d*\.?\d+(?:[eE]-?\d+)?", d)
    i, cmd, x, y = 0, None, 0.0, 0.0

    def num():
        nonlocal i
        i += 1
        return float(tokens[i - 1])

    while i < len(tokens):
        if tokens[i].isalpha():                    # any command letter; unknown ones fail below
            cmd = tokens[i]
            i += 1
            if cmd == "Z":
                path.closeSubpath()
                continue
        if cmd == "M":
            x, y = num(), num()
            path.moveTo(x, y)
            cmd = "L"                              # further pairs after M are lines
        elif cmd == "L":
            x, y = num(), num()
            path.lineTo(x, y)
        elif cmd == "H":
            x = num()
            path.lineTo(x, y)
        elif cmd == "V":
            y = num()
            path.lineTo(x, y)
        elif cmd == "C":
            c1, c2 = QPointF(num(), num()), QPointF(num(), num())
            x, y = num(), num()
            path.cubicTo(c1, c2, QPointF(x, y))
        else:
            raise ValueError(f"unsupported SVG path command near token {i}")
    return path


@lru_cache(maxsize=1)
def _paths():
    light = path_from_svg(shapes.LIGHT_PATH).translated(*shapes.LIGHT_AT)
    dark = path_from_svg(shapes.DARK_PATH).translated(*shapes.DARK_AT)
    return light, dark


def _mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


def colors(accent=None, background=None):
    """(light, dark base, dots) – the Figma colours for the Compago accent, else derived from the accent."""
    accent = QColor(accent or theme.ACCENT_HEX)
    if accent.name().upper() == SAGE.upper():
        return QColor(shapes.LIGHT_COLOR), QColor(shapes.DARK_COLOR), QColor(shapes.DOT_COLOR)
    background = QColor(background or theme.BG_HEX)
    # same proportions as the Figma colours: base ≈ 20 % accent, dots ≈ 85 % accent over the background
    return accent, _mix(background, accent, 0.2), _mix(background, accent, 0.85)


def paint_mark(painter, rect, accent=None, background=None):
    """The mark, centred in `rect` with its aspect ratio kept."""
    rect = QRectF(rect)
    scale = min(rect.width() / BOX.width(), rect.height() / BOX.height())
    light_color, base_color, dot_color = colors(accent, background)
    light, dark = _paths()
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.translate(rect.center().x() - BOX.center().x() * scale, rect.center().y() - BOX.center().y() * scale)
    painter.scale(scale, scale)
    painter.setPen(Qt.NoPen)
    painter.fillPath(light, light_color)            # Figma order: the light link lies below …
    painter.fillPath(dark, base_color)              # … the dark link with its raster on top
    painter.setClipPath(dark)
    dots_visible = scale * 1.4 >= 0.6               # far too small to see: the base alone
    if dots_visible:
        painter.translate(*shapes.DARK_AT)
        painter.setBrush(dot_color)
        painter.setPen(QPen(QColor("black"), shapes.DOT_STROKE))
        for cx, cy, r in shapes.DOTS:
            painter.drawEllipse(QPointF(cx, cy), r, r)
    painter.restore()


_cache = {}
SUPERSAMPLE_PX = 480            # small marks are painted at least this big, then scaled down


def mark_pixmap(size, accent=None, ratio=2.0):
    """The mark as a transparent pixmap of `size` (logical px; QSize or int)."""
    size = QSize(size, size) if isinstance(size, int) else QSize(size)
    key = (size.width(), size.height(), accent or theme.ACCENT_HEX, theme.BG_HEX, ratio)
    if key not in _cache:
        target = QSize(round(size.width() * ratio), round(size.height() * ratio))
        # The raster has ~35 dots across: painted straight into a small pixmap they turn into
        # grain. Painted large and scaled down smoothly they blend like in Figma's own preview.
        factor = max(1, -(-SUPERSAMPLE_PX // max(1, min(target.width(), target.height()))))
        big = QPixmap(target * factor)
        big.fill(Qt.transparent)
        p = QPainter(big)
        paint_mark(p, QRectF(big.rect()), accent)
        p.end()
        pix = big if factor == 1 else big.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pix.setDevicePixelRatio(ratio)
        _cache[key] = pix
    return _cache[key]


def app_icon(accent=None):
    """Window and taskbar icon: the mark on a dark rounded tile (several sizes)."""
    icon = QIcon()
    for px in (16, 24, 32, 48, 64, 128, 256):
        pix = QPixmap(px, px)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(SAGE_BG if (accent or theme.ACCENT_HEX).upper() == SAGE.upper() else theme.BG_HEX))
        p.drawRoundedRect(QRectF(0, 0, px, px), px * 0.22, px * 0.22)
        inner = round(px * 0.72)
        p.drawPixmap(round((px - inner) / 2), round((px - inner) / 2), mark_pixmap(inner, accent, ratio=1.0))
        p.end()
        icon.addPixmap(pix)
    return icon


class MarkLabel(QWidget):
    """Shows the mark at a fixed size; follows theme changes (refresh_look)."""

    def __init__(self, size=40, parent=None):
        super().__init__(parent)
        self.setObjectName("brandMark")
        self.setFixedSize(size, size)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def refresh_look(self):
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(self.rect(), mark_pixmap(self.size(), ratio=max(2.0, self.devicePixelRatioF())))


class Wordmark(QWidget):
    """The mark with "Compago" next to it (row) or under it (column), like the Figma frame."""

    def __init__(self, mark_size=64, vertical=True, name="brandName", parent=None):
        super().__init__(parent)
        layout = (QVBoxLayout if vertical else QHBoxLayout)(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(round(mark_size * 0.12) if vertical else round(mark_size * 0.35))
        self.mark = MarkLabel(mark_size)
        self.text = QLabel(NAME)
        self.text.setObjectName(name)
        self.text.setAlignment(Qt.AlignCenter)
        align = Qt.AlignHCenter if vertical else Qt.AlignVCenter
        layout.addWidget(self.mark, alignment=align)
        layout.addWidget(self.text, alignment=align)
