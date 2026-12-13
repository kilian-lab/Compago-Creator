"""The right half of the first start: a preview of what Compago shows, as three widgets.

History: v0.64.2 drew the Compago mark as a dot field, v0.64.3 made it an emblem. v0.64.4 (Kilian,
12.12.2026: "es sieht so vibecoded aus", then "mehr Apple design choice und mehr motion") replaced
the logo with what the app really shows, laid out the way Apple's Health and Fitness summaries are:
widgets on elevated surfaces with continuous corners, a small coloured category label, one large
figure with a quiet unit, and colour that means something (sage = views, amber = the calendar).

Motion, all of it explaining something and none of it looping: the widgets rise in one after the
other, the view count tweens up, the dot columns fill from left to right like the days passing, and
the planned days pop in last. "Reduce motion" (appearance) shows the end state at once.

The numbers are an example (a new profile has none yet); they are fixed and plausible and rise
gently, which is also the tagline's idea: the app grows with you.
"""

import math

from PySide6.QtCore import QEasingCurve, QLocale, QPointF, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from compago import i18n
from compago.core.dates import WEEKDAYS_SHORT
from compago.i18n import tr

from . import theme

DAYS = 30
PLANNED = (0, 2, 5)            # Mo, Mi, Sa: three posts this week
SUBSCRIBERS = 2_840
NEW_SUBSCRIBERS = 126
POSITIVE = "#30D158"           # Apple's system green for a good change
CALENDAR = "#FF9F0A"           # Apple's system orange: the planning colour
AUDIENCE = "#64D2FF"           # Apple's system cyan: the people watching
DURATION = 2800                # ms for the whole entrance: slow and soft, like Apple
RADIUS = 22                    # widget corners
GAP = 12                       # between widgets
DISPLAY = ["Segoe UI Variable Display", "Segoe UI Variable", "Segoe UI", "Helvetica Neue", "Arial"]


def views():
    """30 days of views: a gentle rise with a weekly rhythm, always the same."""
    out = []
    for i in range(DAYS):
        wave = math.sin(i * 0.9) * 120 + math.sin(i * 2.3) * 60
        out.append(round(1150 + i * 26 + wave + (180 if i % 7 in (5, 6) else 0)))
    return out


def _alpha(color, a):
    c = QColor(color)
    c.setAlpha(max(0, min(255, round(a))))
    return c


def _mix(a, b, t):
    a, b = QColor(a), QColor(b)
    return QColor(round(a.red() + (b.red() - a.red()) * t), round(a.green() + (b.green() - a.green()) * t),
                  round(a.blue() + (b.blue() - a.blue()) * t))


def vivid(color):
    """A richer version of a pale colour for light washes (sage #D5E3BE -> a fuller green)."""
    c = QColor(color)
    h, sat, light, _ = c.getHsl()
    return QColor.fromHsl(max(h, 0), min(255, round(sat * 1.9 + 30)), round(light * 0.62))


def _phase(progress, start, length):
    """0..1 for the part of the entrance between start and start + length, eased."""
    t = max(0.0, min(1.0, (progress - start) / length))
    return 1 - (1 - t) ** 5                                 # ease-out quint: a long, gentle settle


class DotField(QWidget):
    """Named for its first version; paints the three preview widgets and plays their entrance."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("dotField")
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.progress = 1.0
        self._played = False
        self._anim = QVariantAnimation(self)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setDuration(DURATION)
        self._anim.setEasingCurve(QEasingCurve.Linear)       # each element eases on its own
        self._anim.valueChanged.connect(self._step)

    def minimumSizeHint(self):
        return QSize(0, 0)

    def refresh_look(self):
        self.update()

    def play(self):
        """Run the entrance (again)."""
        if theme.REDUCED_MOTION:
            self.progress = 1.0
            self.update()
            return
        self._anim.stop()
        self.progress = 0.0
        self._anim.start()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._played:
            self._played = True
            self.play()

    def _step(self, value):
        self.progress = float(value)
        self.update()

    # ------------------------------------------------------------------------------ painting
    def _font(self, px, weight=400, display=False):
        font = QFont(self.font())
        if display:                                         # the chosen heading font first, if any
            font.setFamilies([f for f in (theme.opt("heading_font"), theme.opt("font")) if f] + DISPLAY)
        size = theme.px(theme.style_for(px))           # v0.66.0: only sizes of the type scale
        font.setPixelSize(size)
        font.setWeight(QFont.Weight(weight))
        if display:
            theme.tabular_figures(font)                 # the big figure counts up: tnum
        else:
            spacing = theme.tracking(size)
            if spacing:
                font.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
        return font

    def _card(self, p, rect, index, tint):
        """An elevated surface in its own colour, rising 16 px into place; returns where it is now.

        Kilian (12.12.2026): "mehr Farbverlauf". Like Apple's Weather and Fitness widgets each card
        carries its category colour as light: a soft glow from the top left that fades into the
        surface, a second, fainter one from the bottom right, and an edge that is brightest on top."""
        appear = _phase(self.progress, 0.1 * index, 0.55)
        rect = rect.translated(0, 28 * (1 - appear))
        p.setOpacity(appear)
        path = QPainterPath()
        path.addRoundedRect(rect, RADIUS, RADIUS)
        tint = QColor(tint)
        wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
        wash.setColorAt(0.0, _mix(self.surface, tint, 0.26))
        wash.setColorAt(0.55, _mix(self.surface, tint, 0.06))
        wash.setColorAt(1.0, self.surface)
        p.fillPath(path, wash)
        glow = QRadialGradient(QPointF(rect.right(), rect.bottom()), max(rect.width(), rect.height()) * 0.7)
        glow.setColorAt(0.0, _alpha(tint, 34))
        glow.setColorAt(1.0, _alpha(tint, 0))
        p.fillPath(path, glow)
        edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        edge.setColorAt(0.0, _alpha(_mix(self.text, tint, 0.4), 60))
        edge.setColorAt(1.0, _alpha(self.text, 8))
        p.setPen(QPen(edge, 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        return rect

    def _label(self, p, rect, color, text, meta):
        """Health-style header: a coloured dot and label, the period on the right."""
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawEllipse(QPointF(rect.left() + 24, rect.top() + 29), 4, 4)
        p.setPen(QColor(color))
        p.setFont(self._font(13, 600))
        p.drawText(QPointF(rect.left() + 36, rect.top() + 34), text)
        p.setPen(self.muted)
        p.setFont(self._font(13))
        p.drawText(QRectF(rect.left(), rect.top() + 20, rect.width() - 20, 18), Qt.AlignRight | Qt.AlignVCenter, meta)

    def _figure(self, p, x, y, number, unit):
        p.setPen(self.text)
        p.setFont(self._font(40, 600, display=True))
        p.drawText(QPointF(x, y), number)
        if unit:
            width = p.fontMetrics().horizontalAdvance(number)
            p.setPen(self.muted)
            p.setFont(self._font(15, 500))                  # the unit in the text font: quieter
            p.drawText(QPointF(x + width + 6, y), unit)

    def paintEvent(self, event):
        w, h = self.width(), self.height()
        bg = QColor(theme.BG_HEX)
        self.text, self.muted = QColor(theme.TEXT_HEX), QColor(theme.MUTED_HEX)
        self.surface = _mix(bg, self.text, 0.06)
        accent = QColor(theme.ACCENT_HEX)
        locale = QLocale(i18n.language())
        p = QPainter(self)
        p.fillRect(self.rect(), bg)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)

        area = QRectF(0.5, 16.5, w - 17, h - 33)
        small_h = min(184, (area.height() - GAP) * 0.42)
        big = QRectF(area.left(), area.top(), area.width(), area.height() - small_h - GAP)
        half = (area.width() - GAP) / 2
        week = QRectF(area.left(), big.bottom() + GAP, half, small_h)
        subs = QRectF(week.right() + GAP, week.top(), half, small_h)

        # 1 · views, the large widget with the dot chart
        data = views()
        r = self._card(p, big, 0, vivid(accent))
        self._label(p, r, accent, tr("Aufrufe"), tr("Letzte 30 Tage"))
        count = round(sum(data) * _phase(self.progress, 0.05, 0.75))
        self._figure(p, r.left() + 20, r.top() + 92, locale.toString(count), tr("Aufrufe"))
        p.setPen(QColor(POSITIVE))
        p.setFont(self._font(13, 500))
        p.drawText(QPointF(r.left() + 20, r.top() + 118), tr("+{n} % ggü. den 30 Tagen davor", n=12))
        left, right = r.left() + 20, r.right() - 20
        top, bottom = r.top() + 148, r.bottom() - 24
        if bottom - top > 48:
            p.setPen(QPen(_alpha(self.text, 12), 1))
            for k in range(3):
                y = top + (bottom - top) * k / 2
                p.drawLine(QPointF(left, y), QPointF(right, y))
            low, high = min(data) * 0.8, max(data)
            step = 8
            rows = int((bottom - top) // step)
            gap = (right - left) / DAYS
            p.setPen(Qt.NoPen)
            for i, value in enumerate(data):
                grow = _phase(self.progress, 0.2 + i * 0.014, 0.4)
                if grow <= 0:
                    continue
                x = left + gap * i + gap / 2
                filled = max(1, round((value - low) / (high - low) * rows * grow))
                recent = i >= DAYS - 7
                hue = _mix(self.muted, accent, (i / (DAYS - 1)) ** 1.6)     # the month warms into the accent
                for k in range(filled):
                    y = bottom - k * step - step / 2
                    head = k == filled - 1
                    rise = (k + 1) / filled                                 # brighter towards the top
                    if head:
                        p.setBrush(accent if recent else hue)
                    else:
                        p.setBrush(_alpha(hue, (60 if recent else 26) + rise * (120 if recent else 60)))
                    p.drawEllipse(QPointF(x, y), 2.3, 2.3)
        p.setOpacity(1)

        # 2 · this week, planned posts
        r = self._card(p, week, 1, CALENDAR)
        self._label(p, r, CALENDAR, tr("Kalender"), tr("Diese Woche"))
        self._figure(p, r.left() + 20, r.top() + 88, str(len(PLANNED)), tr("Beiträge geplant"))
        cell = (r.width() - 40) / 7
        base = r.bottom() - 28
        p.setFont(self._font(12))
        for d in range(7):
            cx = r.left() + 20 + cell * d + cell / 2
            p.setPen(self.muted)
            p.drawText(QRectF(cx - cell / 2, base - 30, cell, 16), Qt.AlignCenter, WEEKDAYS_SHORT[d])
            if d in PLANNED:
                pop = _phase(self.progress, 0.5 + 0.07 * PLANNED.index(d), 0.3)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(CALENDAR))
                p.drawEllipse(QPointF(cx, base), 4.5 * pop, 4.5 * pop)
            else:
                p.setPen(QPen(_alpha(self.text, 40), 1))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(cx, base), 3.5, 3.5)
        p.setOpacity(1)

        # 3 · subscribers
        r = self._card(p, subs, 2, AUDIENCE)
        self._label(p, r, AUDIENCE, tr("Abonnenten"), tr("Gesamt"))
        grow = _phase(self.progress, 0.3, 0.7)
        self._figure(p, r.left() + 20, r.top() + 88, locale.toString(round(SUBSCRIBERS * grow)), "")
        p.setPen(QColor(POSITIVE))
        p.setFont(self._font(13, 500))
        p.drawText(QPointF(r.left() + 20, r.top() + 114), tr("+{n} in den letzten 30 Tagen", n=NEW_SUBSCRIBERS))
        p.setOpacity(1)
        p.end()


__all__ = ["DotField", "views"]
