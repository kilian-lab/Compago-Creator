"""Every chart of Compago in one style (v0.64.0).

Developer, 10.12.2026, with a reference picture: "nutze bitte für graphs die hier". The look:
small grey label, big figure, a change line in green or red; under it thin, softly curved lines,
each series in its own clear colour (the accent leads), almost no fill, very faint horizontal grid
lines, small quiet axis labels, no frame. A comparison series may hang mirrored in grey under the
zero line. Bars and ranked lists follow the same rules: the one that matters in the accent, the
rest in quiet steps.

New charts use the widgets of this module – nothing paints its own axes any more
(rule in CLAUDE.md).

    ChartHeader   label · figure · change ("↗ 4,2 % vs. letzter Monat")
    LineChart     smooth lines over dates or categories, optional ghost series, hover, draw-in
    BarChart      vertical bars, the highlighted one in the accent
    RankBars      horizontal thin bars: name · bar · value
    Sparkline     a tiny line without axes (tiles, system monitor)
    TaktTrack     v0.68 signature: the week as a timeline track of segments with a playhead
"""

import math
from datetime import date

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .. import motion, theme
from compago.i18n import language, tr

LINE_PX = 1.75             # stroke of a series
GHOST_SHARE = 0.32         # height under the zero line when a ghost series is shown
DRAW_MS = 900
# series colours after the accent: clear on black, calm enough to sit next to each other
_HUES = ["#E9C46A", "#7CCB8F", "#74A9F2", "#EE8FB4", "#B49CF0", "#5FC9C9"]
UP_HEX, DOWN_HEX = "#6FCF97", "#E5847E"


# ------------------------------------------------------------------ colours, numbers, scale
def series_colors(count=6):
    """Accent first, then hues that are not too close to it (light styles get darker shades)."""
    accent = QColor(theme.ACCENT_HEX)
    out = [accent]
    for hex_color in _HUES:
        c = QColor(hex_color)
        if accent.hsvSaturation() > 60:
            gap = abs(c.hsvHue() - accent.hsvHue())
            if min(gap, 360 - gap) < 28:
                continue
        out.append(c.darker(165) if theme.LIGHT else c)
    while len(out) < count:
        out += out[1:] or out
    return out[:count]


def ghost_color():
    return theme.ink(70)


def _sep():
    return "." if language() == "en" else ","


def short_number(value, step=None):
    """160k, 1,2M, 980 – axis labels stay short; `step` (distance between grid lines) decides the
    decimals, so 2.250 and 2.500 do not both read 2,2k / 2,5k wrongly."""
    v = max(abs(value), abs(step or 0))
    for size, unit in ((1_000_000_000, "B" if language() == "en" else "Mrd"), (1_000_000, "M"), (1_000, "k")):
        if v >= size:
            n = value / size
            if step:
                digits = next(d for d in (0, 1, 2) if abs(round(step / size * 10 ** d) - step / size * 10 ** d) < 1e-6 or d == 2)
                text = f"{n:.{digits}f}"
            else:
                text = f"{n:.0f}" if abs(n) >= 10 or float(n).is_integer() else f"{n:.1f}"
            return text.replace(".", _sep()) + unit
    if float(value).is_integer():
        return f"{value:.0f}"
    return f"{value:.1f}".replace(".", _sep())


def full_number(value):
    """124.860 (de) / 124,860 (en) – the big figure and tooltips."""
    if value is None:
        return "–"
    digits = 0 if float(value).is_integer() or abs(value) >= 100 else 1
    text = f"{value:,.{digits}f}"
    if _sep() == ",":
        text = text.replace(",", "§").replace(".", ",").replace("§", ".")
    return text


def nice_scale(low, high, ticks=4):
    """Round axis: (bottom, top, step) with steps of 1, 2, 2.5 or 5 × 10^n."""
    if high < low:
        low, high = high, low
    if high == low:
        high = low + (abs(low) * 0.2 or 1)
    raw = (high - low) / ticks
    power = 10 ** math.floor(math.log10(raw))
    step = next(m * power for m in (1, 2, 2.5, 5, 10) if m * power >= raw)
    bottom = math.floor(low / step + 1e-9) * step
    top = math.ceil(high / step - 1e-9) * step
    if top == bottom:
        top = bottom + step
    return bottom, top, step


def axis_font(widget, px=11):
    """Axis labels: caption (11) or subhead (12), regular, with tabular figures (P6)."""
    return theme.font(theme.style_for(max(theme.MIN_PX, px)), weight_=400, tabular=True, base=widget.font())


def axis_pen():
    return QColor(theme.ink(120)) if not theme.LIGHT else QColor(theme.MUTED_HEX)


def grid_pen():
    return QPen(theme.ink(14), 1)


# ------------------------------------------------------------------ drawing helpers
def smooth_path(points):
    """A soft curve through every point that never overshoots (monotone cubic, Fritsch–Carlson)."""
    path = QPainterPath()
    if not points:
        return path
    path.moveTo(points[0])
    n = len(points)
    if n == 1:
        return path
    if n == 2:
        path.lineTo(points[1])
        return path
    xs, ys = [p.x() for p in points], [p.y() for p in points]
    d = [(ys[i + 1] - ys[i]) / ((xs[i + 1] - xs[i]) or 1e-9) for i in range(n - 1)]
    m = [d[0]] + [0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0.0
            continue
        a, b = m[i] / d[i], m[i + 1] / d[i]
        s = a * a + b * b
        if s > 9:
            t = 3 / math.sqrt(s)
            m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    for i in range(n - 1):
        h = xs[i + 1] - xs[i]
        path.cubicTo(QPointF(xs[i] + h / 3, ys[i] + m[i] * h / 3),
                     QPointF(xs[i + 1] - h / 3, ys[i + 1] - m[i + 1] * h / 3), points[i + 1])
    return path


def draw_tip(p, widget, anchor, text):
    """The small pill above a point (hover)."""
    font = axis_font(widget, 12)
    font.setWeight(QFont.DemiBold)
    p.setFont(font)
    w = p.fontMetrics().horizontalAdvance(text) + 20
    box = QRectF(min(max(anchor.x() - w / 2, 0), widget.width() - w), max(anchor.y() - 36, 0), w, 24)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(theme.TEXT_HEX))
    p.drawRoundedRect(box, 12, 12)
    p.setPen(QColor(theme.PANEL_HEX))
    p.drawText(box, Qt.AlignCenter, text)


def date_label(value, span_days):
    """'2026-12-10' -> '10.12.' (short spans) or 'Dez' (long spans); other values unchanged."""
    if isinstance(value, date):
        d = value
    elif isinstance(value, str) and len(value) == 10 and value[4] == "-":
        try:
            d = date.fromisoformat(value)
        except ValueError:
            return value
    else:
        return str(value)
    if span_days > 75:
        from ...core.calendar import MONTHS
        return MONTHS[d.month - 1][:3]
    return f"{d.day:02d}.{d.month:02d}."


def _as_date(value):
    if isinstance(value, date):
        return value
    if isinstance(value, str) and len(value) == 10 and value[4] == "-":
        try:
            return date.fromisoformat(value)
        except ValueError:
            return None
    return None


# ------------------------------------------------------------------ draw-in
class _DrawIn:
    """New data draws itself in – also data that arrived while the chart was hidden (it plays
    when the chart first shows). "Weniger Bewegung": no animation (motion.animate jumps to the end)."""

    def _start_draw(self, name, setter):
        if self.isVisible():
            motion.animate(self, name, 0.0, 1.0, DRAW_MS, setter)
        else:
            setter(1.0)
            self._replay = (name, setter)

    def showEvent(self, event):
        super().showEvent(event)
        replay, self._replay = getattr(self, "_replay", None), None
        if replay:
            motion.animate(self, replay[0], 0.0, 1.0, DRAW_MS, replay[1])


# ------------------------------------------------------------------ header
class ChartHeader(QWidget):
    """Small grey label, big figure, change line (green up, red down, grey even)."""

    def __init__(self, label="", parent=None):
        super().__init__(parent)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        self.label = QLabel(label)
        self.label.setObjectName("chartLabel")
        self.figure = QLabel("–")
        self.figure.setObjectName("chartFigure")
        theme.tabular(self.figure)                       # P6: the big number does not jitter
        self.change = QLabel("")
        self.change.setObjectName("chartChange")
        for w in (self.label, self.figure, self.change):
            w.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            box.addWidget(w)
        self.label.setVisible(bool(label))

    def set_label(self, text):
        self.label.setText(text)
        self.label.setVisible(bool(text))

    def set_value(self, value, change=None, versus="", unit=""):
        """`change` absolute; `versus` e.g. 'vs. 30 Tagen davor'. Shown as '↗ +1.204 (4,2 %) vs …'."""
        self.figure.setText(full_number(value) + unit if value is not None else "–")
        if change is None or value is None:
            self.change.setText("")
            self.change.hide()
            return
        before = value - change
        share = f" ({full_number(round(abs(change) / before * 100, 1))} %)" if before else ""
        arrow = "↗" if change > 0 else "↘" if change < 0 else "→"
        sign = "+" if change > 0 else "−" if change < 0 else "±"
        self.change.setText(f"{arrow} {sign}{full_number(abs(change))}{unit}{share}" + (f"  {versus}" if versus else ""))
        self.change.setProperty("trend", "up" if change > 0 else "down" if change < 0 else "flat")
        self.change.style().unpolish(self.change)
        self.change.style().polish(self.change)
        self.change.show()


# ------------------------------------------------------------------ line chart
class LineChart(_DrawIn, QWidget):
    """Smooth lines over dates or categories – the main chart of Compago.

    set_series([(name, [(x, y), …]), …], ghost=[(x, y), …] or None, goal=None)
    x: 'YYYY-MM-DD' / date (placed by the day) or any label (evenly spaced).
    """

    def __init__(self, parent=None, empty=None, min_height=200):
        super().__init__(parent)
        self.series, self.ghost, self.goal, self.colors = [], None, None, None
        self.progress, self.hover = 1.0, None
        self.empty = empty or tr("Keine Zahlen für das Diagramm")
        self.single_hint = ""                               # text under a lone first point
        self.ghost_label = ""
        self.unit = ""
        self.setMinimumHeight(min_height)
        self.setMouseTracking(True)

    # data -------------------------------------------------------------------------------
    def set_series(self, series, ghost=None, goal=None, colors=None, unit="", ghost_label=""):
        clean = [(name, [(x, y) for x, y in pts if y is not None]) for name, pts in series]
        clean = [(n, pts) for n, pts in clean if pts]
        changed = clean != self.series or ghost != self.ghost
        self.series, self.ghost, self.goal, self.unit = clean, ghost or None, goal, unit
        self.ghost_label = ghost_label
        self.colors = [QColor(c) for c in colors] if colors else None
        self.hover = None
        if changed:
            self._start_draw("draw", self._draw)
        self.update()

    def _draw(self, value):
        self.progress = value
        self.update()

    def color_of(self, n):
        if self.colors and n < len(self.colors):
            return self.colors[n]
        return series_colors(max(len(self.series), 1))[n % max(len(self.series), 1)]

    # geometry ---------------------------------------------------------------------------
    def _xs(self):
        keys = []
        for _, pts in self.series:
            for x, _ in pts:
                if x not in keys:
                    keys.append(x)
        days = [_as_date(x) for x in keys]
        if keys and all(days):
            order = sorted(range(len(keys)), key=lambda i: days[i])
            keys = [keys[i] for i in order]
            days = [days[i] for i in order]
        else:
            days = None
        return keys, days

    def _layout(self):
        keys, days = self._xs()
        values = [y for _, pts in self.series for _, y in pts]
        if self.ghost:                                      # v0.68: the comparison shares the scale
            values = values + [v for _, v in self.ghost if v is not None]
        if self.goal is not None and values and min(values) <= self.goal <= max(values) * 1.6:
            values = values + [self.goal]
        low, high = min(values), max(values)
        if 0 <= low < high * 0.4:                           # close to zero anyway: start at zero
            low = 0.0
        bottom, top, step = nice_scale(low, high)
        fm = QFontMetrics(axis_font(self))                  # room for the widest y label
        left = max(fm.horizontalAdvance(short_number(v, step)) for v in (bottom, top, top - step)) + 12
        ghost_h = 0     # v0.68 "Ruhe": no mirrored band under the axis any more (it ran into the dates)
        area = QRectF(left, 14, self.width() - left - 10, self.height() - 14 - 26 - ghost_h)
        return keys, days, bottom, top, step, area, ghost_h

    def _x(self, area, keys, days, key):
        i = keys.index(key)
        if days:
            span = max((days[-1] - days[0]).days, 1)
            return area.left() + (days[i] - days[0]).days / span * area.width() if len(keys) > 1 else area.center().x()
        if len(keys) == 1:
            return area.center().x()
        return area.left() + i / (len(keys) - 1) * area.width()

    # mouse ------------------------------------------------------------------------------
    def mouseMoveEvent(self, event):
        if self.series:
            keys, days, *_rest, area, _g = self._layout()
            x = event.position().x()
            near = min(keys, key=lambda k: abs(self._x(area, keys, days, k) - x))
            if near != self.hover:
                self.hover = near
                self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hover = None
        self.update()
        super().leaveEvent(event)

    # paint ------------------------------------------------------------------------------
    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(axis_font(self))
        if not self.series:
            p.setPen(axis_pen())
            p.drawText(self.rect().adjusted(12, 0, -12, 0), Qt.AlignCenter | Qt.TextWordWrap, self.empty)
            p.end()
            return
        keys, days, bottom, top, step, area, ghost_h = self._layout()

        def y_of(v):
            return area.bottom() - (v - bottom) / (top - bottom) * area.height()

        value = bottom                                       # grid + y labels
        while value <= top + step / 2:
            y = round(y_of(value)) + 0.5
            p.setPen(grid_pen())
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(axis_pen())
            p.drawText(QRectF(0, y - 8, area.left() - 10, 16), Qt.AlignRight | Qt.AlignVCenter, short_number(value, step))
            value += step
        span = (days[-1] - days[0]).days if days else 0
        every = max(1, math.ceil(len(keys) * 64 / max(area.width(), 1)))   # ~64 px per x label
        shown = set(range(0, len(keys), every)) | ({len(keys) - 1} if len(keys) - 1 - (len(keys) - 1) // every * every > every / 2 else set())
        if days and span > 75:                               # long spans: one label per month, at its start
            shown = {i for i in range(len(keys)) if i == 0 or days[i].month != days[i - 1].month}
        last_text, last_x = None, -1e9
        for i in sorted(shown):
            x = self._x(area, keys, days, keys[i])
            text = date_label(keys[i], span)
            if text == last_text or x - last_x < 56:             # no repeats, no labels on top of each other
                continue
            last_text, last_x = text, x
            align = Qt.AlignLeft if i == 0 and len(keys) > 1 else Qt.AlignRight if i == len(keys) - 1 and len(keys) > 1 else Qt.AlignHCenter
            box = QRectF(x - (0 if align == Qt.AlignLeft else 80 if align == Qt.AlignRight else 40), area.bottom() + 8, 80, 16)
            p.drawText(box, align, text)
        if self.goal is not None and bottom <= self.goal <= top:
            y = y_of(self.goal)
            p.setPen(QPen(theme.ink(70), 1, Qt.DashLine))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(axis_pen())
            p.drawText(QRectF(area.left() + 6, y - 18, 220, 16), Qt.AlignLeft, tr("Ziel") + " " + full_number(self.goal))

        p.save()
        p.setClipRect(QRectF(0, 0, area.left() + area.width() * self.progress + 3, self.height()))
        if self.ghost:            # v0.68 "Ruhe": the period before as a dashed grey line on the same scale
            g_keys = [k for k, _ in self.ghost]
            pts = []
            for i, (k, v) in enumerate(self.ghost):
                if v is None:
                    continue
                x = area.left() + (i / (len(g_keys) - 1) if len(g_keys) > 1 else 0.5) * area.width()
                pts.append(QPointF(x, y_of(v)))
            if pts:
                pen = QPen(ghost_color(), LINE_PX, Qt.CustomDashLine, Qt.FlatCap, Qt.RoundJoin)
                pen.setDashPattern([3, 3])
                p.setPen(pen)
                p.setBrush(Qt.NoBrush)
                p.drawPath(smooth_path(pts))
                if self.ghost_label:
                    p.setPen(axis_pen())
                    p.drawText(QRectF(area.right() - 266, pts[-1].y() + 14, 260, 16), Qt.AlignRight, self.ghost_label)
        for n, (name, pts) in enumerate(self.series):
            color = self.color_of(n)
            pos = [QPointF(self._x(area, keys, days, x), y_of(y)) for x, y in pts]
            if len(pos) == 1:
                p.setPen(Qt.NoPen)
                p.setBrush(theme.with_alpha(color, 50))
                p.drawEllipse(pos[0], 10, 10)
                p.setBrush(color)
                p.drawEllipse(pos[0], 4, 4)
                if self.single_hint and len(self.series) == 1:
                    p.setPen(axis_pen())
                    p.drawText(QRectF(area.left(), pos[0].y() + 18, area.width(), 40),
                               Qt.AlignHCenter | Qt.TextWordWrap, self.single_hint)
                continue
            line = smooth_path(pos)
            if n == 0 and len(self.series) == 1:            # only a whisper of fill under a single line
                fill = QPainterPath(line)
                fill.lineTo(pos[-1].x(), area.bottom())
                fill.lineTo(pos[0].x(), area.bottom())
                grad = QLinearGradient(0, area.top(), 0, area.bottom())
                grad.setColorAt(0, theme.with_alpha(color, 34))
                grad.setColorAt(1, theme.with_alpha(color, 0))
                p.fillPath(fill, grad)
            p.setPen(QPen(color, LINE_PX if n else LINE_PX + 0.25, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.NoBrush)
            p.drawPath(line)
        p.restore()

        if self.hover is not None and self.progress >= 1 and self.hover in keys:
            x = self._x(area, keys, days, self.hover)
            p.setPen(QPen(theme.ink(50), 1))
            p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            parts, anchor = [], None
            for n, (name, pts) in enumerate(self.series):
                for k, y in pts:
                    if k == self.hover:
                        pt = QPointF(x, y_of(y))
                        anchor = pt if anchor is None or pt.y() < anchor.y() else anchor
                        p.setPen(QPen(QColor(theme.PANEL_HEX), 2))
                        p.setBrush(self.color_of(n))
                        p.drawEllipse(pt, 4.5, 4.5)
                        parts.append(full_number(y) + self.unit)
            label = date_label(self.hover, 0) if _as_date(self.hover) else str(self.hover)
            if anchor is not None:
                draw_tip(p, self, anchor, f"{label}  ·  " + "  /  ".join(parts))
        p.end()


# ------------------------------------------------------------------ bars
class BarChart(_DrawIn, QWidget):
    """Vertical bars: the highlighted bar (default: today, else the last one) in the accent, the rest quiet.

    set_bars([(x, value), …], highlight="today" | index | None, fmt); several series: set_groups().
    """

    def __init__(self, parent=None, empty=None, min_height=160):
        super().__init__(parent)
        self.groups, self.names, self.highlight, self.fmt = [], [], "today", short_number
        self.grow, self.hover = 1.0, None
        self.empty = empty or tr("Keine Zahlen für das Diagramm")
        self.setMinimumHeight(min_height)
        self.setMouseTracking(True)

    def set_bars(self, bars, highlight="today", fmt=None):
        self.set_groups([bars] if bars else [], [], highlight, fmt)

    def set_groups(self, groups, names=(), highlight="today", fmt=None):
        groups = [list(g) for g in groups if g]
        changed = groups != self.groups
        self.groups, self.names, self.highlight = groups, list(names), highlight
        self.fmt = fmt or short_number
        if changed:
            self._start_draw("grow", self._grow_to)
        self.update()

    def _grow_to(self, value):
        self.grow = value
        self.update()

    def _keys(self):
        keys = []
        for g in self.groups:
            for x, _ in g:
                if x not in keys:
                    keys.append(x)
        return keys

    def _geometry(self):
        keys = self._keys()
        values = [v for g in self.groups for _, v in g] or [0]
        bottom, top, step = nice_scale(min(0.0, min(values)), max(values) or 1)
        fm = QFontMetrics(axis_font(self))
        left = max(fm.horizontalAdvance(self.fmt(v)) for v in (bottom, top)) + 12
        area = QRectF(left, 12, self.width() - left - 8, self.height() - 12 - 26)
        return keys, bottom, top, step, area

    def mouseMoveEvent(self, event):
        keys = self._keys()
        if keys:
            area = self._geometry()[-1]
            i = int((event.position().x() - area.left()) / (area.width() / len(keys)))
            i = i if 0 <= i < len(keys) else None
            if i != self.hover:
                self.hover = i
                self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.hover = None
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(axis_font(self))
        if not self.groups:
            p.setPen(axis_pen())
            p.drawText(self.rect().adjusted(12, 0, -12, 0), Qt.AlignCenter | Qt.TextWordWrap, self.empty)
            p.end()
            return
        keys, bottom, top, step, area = self._geometry()

        def y_of(v):
            return area.bottom() - (v - bottom) / (top - bottom) * area.height()

        value = bottom
        while value <= top + step / 2:
            y = round(y_of(value)) + 0.5
            p.setPen(grid_pen())
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(axis_pen())
            p.drawText(QRectF(0, y - 8, area.left() - 10, 16), Qt.AlignRight | Qt.AlignVCenter, self.fmt(value))
            value += step
        slot = area.width() / len(keys)
        span = 0
        dates = [_as_date(k) for k in keys]
        if all(dates) and len(dates) > 1:
            span = (dates[-1] - dates[0]).days
        every = max(1, math.ceil(len(keys) * 56 / max(area.width(), 1)))
        for i, k in enumerate(keys):
            if i % every == 0 or i == len(keys) - 1 and (len(keys) - 1) % every > every / 2:
                p.drawText(QRectF(area.left() + i * slot + slot / 2 - 40, area.bottom() + 8, 80, 16), Qt.AlignHCenter,
                           date_label(k, span))
        colors = series_colors(max(len(self.groups), 1))
        if self.highlight == "today":                       # today's bar, else the last one with a value
            today = date.today().isoformat()
            filled = [i for i, k in enumerate(keys) if any(dict(g).get(k) for g in self.groups)]
            lead = keys.index(today) if today in keys else (filled[-1] if filled else None)
        else:
            lead = self.highlight % len(keys) if self.highlight is not None else None
        count = len(self.groups)
        width = min(slot * 0.62 / count, 22)
        zero = y_of(max(bottom, 0))
        for n, g in enumerate(self.groups):
            values = dict(g)
            for i, k in enumerate(keys):
                v = values.get(k)
                if not v:
                    continue
                late = 0.4 * i / max(len(keys) - 1, 1)
                grow = min(1.0, max(0.0, (self.grow - late) / 0.6)) if self.grow < 1 else 1.0
                x = area.left() + i * slot + (slot - width * count) / 2 + n * width
                y = zero - (zero - y_of(v)) * grow
                if count > 1:
                    color = colors[n]
                elif i == lead or i == self.hover:
                    color = QColor(theme.ACCENT_HEX)
                else:
                    color = theme.ink(60) if not theme.LIGHT else theme.ink(90)
                p.setPen(Qt.NoPen)
                p.setBrush(color)
                bar = QRectF(x + 1, min(y, zero), width - 2, max(abs(zero - y), 2))
                p.drawRoundedRect(bar, min(4, (width - 2) / 2), min(4, (width - 2) / 2))
        if self.hover is not None and self.grow >= 1:
            k = keys[self.hover]
            parts = [self.fmt(dict(g).get(k, 0)) for g in self.groups]
            top_v = max(dict(g).get(k, 0) for g in self.groups)
            draw_tip(p, self, QPointF(area.left() + (self.hover + 0.5) * slot, y_of(top_v)),
                     f"{date_label(k, 0)}  ·  " + "  /  ".join(parts))
        p.end()


# ------------------------------------------------------------------ ranked list
class RankBars(_DrawIn, QWidget):
    """Name · thin bar · value. set_items([(name, value, color or None), …], fmt) – the first row leads."""

    ROW = 28

    def __init__(self, parent=None, empty=""):
        super().__init__(parent)
        self.items, self.fmt, self.grow = [], full_number, 1.0
        self.empty = empty
        self.setMinimumHeight(self.ROW)

    def set_items(self, items, fmt=None):
        items = [(r[0], r[1], r[2] if len(r) > 2 else None) for r in items]
        changed = items != self.items
        self.items, self.fmt = items, fmt or full_number
        self.setMinimumHeight(max(self.ROW, self.ROW * len(items)))
        if changed:
            self._start_draw("grow", self._grow_to)
        self.update()

    def _grow_to(self, value):
        self.grow = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        font = axis_font(self, 12)
        p.setFont(font)
        if not self.items:
            if self.empty:
                p.setPen(axis_pen())
                p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.empty)
            p.end()
            return
        fm = p.fontMetrics()
        top = max(v for _, v, _ in self.items) or 1
        name_w = min(max(fm.horizontalAdvance(n) for n, _, _ in self.items) + 14, self.width() * 0.38)
        value_w = max(fm.horizontalAdvance(self.fmt(v)) for _, v, _ in self.items) + 12
        bar_w = max(20.0, self.width() - name_w - value_w)
        for i, (name, value, color) in enumerate(self.items):
            late = 0.25 * i / max(len(self.items) - 1, 1)
            grow = min(1.0, max(0.0, (self.grow - late) / 0.75)) if self.grow < 1 else 1.0
            y = i * self.ROW
            p.setPen(QColor(theme.TEXT_HEX))
            p.drawText(QRectF(0, y, name_w - 10, self.ROW), Qt.AlignVCenter | Qt.AlignLeft,
                       fm.elidedText(name, Qt.ElideRight, int(name_w - 10)))
            mid = y + self.ROW / 2
            p.setPen(Qt.NoPen)
            p.setBrush(theme.ink(12))
            p.drawRoundedRect(QRectF(name_w, mid - 2, bar_w, 4), 2, 2)
            lead = QColor(color) if color else (QColor(theme.ACCENT_HEX) if i == 0 else theme.ink(110))
            p.setBrush(lead)
            p.drawRoundedRect(QRectF(name_w, mid - 2, max(4.0, bar_w * value / top * grow), 4), 2, 2)
            p.setPen(axis_pen())
            p.drawText(QRectF(name_w + bar_w, y, value_w, self.ROW), Qt.AlignVCenter | Qt.AlignRight,
                       self.fmt(value * grow if isinstance(value, (int, float)) and grow < 1 else value))
        p.end()


# ------------------------------------------------------------------ sparkline
class Sparkline(_DrawIn, QWidget):
    """A tiny smooth line without axes. `maximum` fixes the top (e.g. 100 %), `window` the number
    of samples the width stands for (new values come in from the right)."""

    def __init__(self, color=None, maximum=None, window=None, height=36, parent=None):
        super().__init__(parent)
        self.values, self.progress, self._color = [], 1.0, color
        self.maximum, self.window = maximum, window
        self.setFixedHeight(height) if height else None
        self.setMinimumWidth(60)

    def set_values(self, values, animate=True):
        values = list(values)
        if values == self.values:
            return
        first = not self.values
        self.values = values
        if animate and first and self.window is None:
            self._start_draw("draw", self._draw)
        self.update()

    def _draw(self, value):
        self.progress = value
        self.update()

    def paintEvent(self, event):
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(self._color or theme.ACCENT_HEX)
        r = QRectF(self.rect()).adjusted(2, 4, -2, -4)
        low = 0.0 if self.maximum else min(self.values)
        high = self.maximum or max(self.values)
        span = (high - low) or 1
        count = self.window or len(self.values)
        step = r.width() / max(count - 1, 1)
        start = r.right() - step * (len(self.values) - 1)
        pts = [QPointF(start + i * step, r.bottom() - min(max((v - low) / span, 0), 1) * r.height())
               for i, v in enumerate(self.values)]
        p.setClipRect(QRectF(0, 0, self.width() * self.progress, self.height()))
        line = smooth_path(pts)
        fill = QPainterPath(line)
        fill.lineTo(pts[-1].x(), r.bottom())
        fill.lineTo(pts[0].x(), r.bottom())
        grad = QLinearGradient(0, r.top(), 0, r.bottom())
        grad.setColorAt(0, theme.with_alpha(color, 30))
        grad.setColorAt(1, theme.with_alpha(color, 0))
        p.fillPath(fill, grad)
        p.setPen(QPen(color, 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)
        p.end()


# ------------------------------------------------------------------ Takt (v0.68 signature)
class TaktTrack(_DrawIn, QWidget):
    """Compago's signature ("Takt", Senior-Designer-Handbuch Kap. 4): one week as a track in an
    editing timeline. Seven lanes, Monday to Sunday; every post of a day is a clip on its lane –
    filled = published, outlined = planned, dashed grey = planned but the day has passed. An empty
    lane is a free day. A thin red playhead (the tally light of a camera) stands at "now".

    The same form is used on Home and in the Content-Planer, so the week always looks the same.
    set_week(days, today, now_minutes): days = 7 lists of (status, title, time or None)."""

    MAX_CLIPS = 4                   # more than that on one day: the last clip says "+n"

    def __init__(self, parent=None, compact=False):
        super().__init__(parent)
        self.compact = compact
        self.lane_h = 18 if compact else 34
        self.days, self.today_index, self.now = [[] for _ in range(7)], None, 0.0
        self.labels = [""] * 7
        self.grow = 1.0
        self.setMouseTracking(True)
        self.setMinimumHeight(self.lane_h + (24 if not compact else 20) + 8)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(420, self.minimumHeight())

    def set_week(self, days, today_index=None, now_minutes=0, labels=None):
        days = [list(d) for d in days][:7] + [[] for _ in range(7 - len(days))]
        changed = days != self.days
        self.days, self.today_index = days, today_index
        self.now = max(0.0, min(1.0, now_minutes / 1440))
        if labels:
            self.labels = list(labels)
        if changed:
            self._start_draw("grow", self._grow_to)
        self.update()

    def _grow_to(self, value):
        self.grow = value
        self.update()

    def _lanes(self):
        gap = 4 if self.compact else 6
        top = 8
        w = (self.width() - gap * 6) / 7
        return [QRectF(i * (w + gap), top, w, self.lane_h) for i in range(7)], gap

    def mouseMoveEvent(self, event):
        from PySide6.QtWidgets import QToolTip
        lanes, _ = self._lanes()
        for i, lane in enumerate(lanes):
            if lane.left() <= event.position().x() <= lane.right():
                posts = self.days[i]
                lines = [f"{t or '  –  '}  {title}  ·  "
                         + (tr("veröffentlicht") if status == "published" else tr("geplant"))
                         for status, title, t in posts] or [tr("Frei")]
                QToolTip.showText(event.globalPosition().toPoint(), "\n".join([self.labels[i]] + lines), self)
                break
        super().mouseMoveEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        lanes, gap = self._lanes()
        accent = QColor(theme.ACCENT_HEX)
        radius = 4 if self.compact else 6
        for i, lane in enumerate(lanes):
            past = self.today_index is not None and i < self.today_index
            p.setPen(Qt.NoPen)
            p.setBrush(theme.ink(6 if past else 10))
            p.drawRoundedRect(lane, radius, radius)
            posts = self.days[i]
            if not posts:
                continue
            shown = posts[:self.MAX_CLIPS]
            inner = lane.adjusted(3, 3, -3, -3)
            clip_gap = 3
            cw = (inner.width() - clip_gap * (len(shown) - 1)) / len(shown)
            for k, (status, _title, _time) in enumerate(shown):
                late = (i * 0.6 + k * 0.4) / 7
                grow = 1.0 if self.grow >= 1 else min(1.0, max(0.0, (self.grow - late) / 0.45))
                if grow <= 0:
                    continue
                clip = QRectF(inner.left() + k * (cw + clip_gap), inner.top(), cw * grow, inner.height())
                r = max(2.0, radius - 2)
                if status == "published":
                    p.setPen(Qt.NoPen)
                    p.setBrush(accent)
                elif past:                                       # planned, the day is gone: overdue
                    pen = QPen(theme.ink(110), 1.2, Qt.DashLine)
                    pen.setDashPattern([3, 2])
                    p.setPen(pen)
                    p.setBrush(Qt.NoBrush)
                else:
                    p.setPen(QPen(accent, 1.3))
                    p.setBrush(theme.with_alpha(accent, 26))
                p.drawRoundedRect(clip.adjusted(.65, .65, -.65, -.65), r, r)
            if len(posts) > self.MAX_CLIPS and not self.compact:
                p.setPen(QColor(theme.BG_HEX))
                p.setFont(axis_font(self, 11))
                p.drawText(QRectF(inner.right() - cw, inner.top(), cw, inner.height()), Qt.AlignCenter,
                           f"+{len(posts) - self.MAX_CLIPS + 1}")
        # day labels: timecode voice (Geist Mono), today in full text colour
        font = theme.font("caption", weight_=400, family=theme.MONO)
        p.setFont(font)
        for i, lane in enumerate(lanes):
            today = i == self.today_index
            p.setPen(QColor(theme.TEXT_HEX) if today else axis_pen())
            p.drawText(QRectF(lane.left(), lane.bottom() + 4, lane.width(), 16),
                       Qt.AlignLeft | Qt.AlignVCenter, self.labels[i])
        # the playhead
        if self.today_index is not None:
            lane = lanes[self.today_index]
            x = lane.left() + lane.width() * self.now
            tally = QColor(theme.TALLY_HEX)
            p.setPen(QPen(tally, 1.5))
            p.drawLine(QPointF(x, 2), QPointF(x, lane.bottom() + 2))
            head = QPainterPath()
            head.moveTo(x - 4.5, 0)
            head.lineTo(x + 4.5, 0)
            head.lineTo(x, 5.5)
            head.closeSubpath()
            p.setPen(Qt.NoPen)
            p.setBrush(tally)
            p.drawPath(head)
        p.end()


class TaktLegend(QWidget):
    """The key under a TaktTrack: a filled clip, an outlined clip, the playhead – painted, so it looks
    the same in every font (pixel fonts lack such box glyphs)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(16)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        font = theme.font("caption", weight_=400, family=theme.MONO)
        p.setFont(font)
        fm = p.fontMetrics()
        accent, tally = QColor(theme.ACCENT_HEX), QColor(theme.TALLY_HEX)
        x, mid = 0.0, self.height() / 2
        for kind, text in (("published", tr("veröffentlicht")), ("planned", tr("geplant")), ("now", tr("jetzt"))):
            if kind == "now":
                p.setPen(QPen(tally, 1.5))
                p.drawLine(QPointF(x + 4, mid - 5), QPointF(x + 4, mid + 6))
                p.setPen(Qt.NoPen)
                p.setBrush(tally)
                head = QPainterPath()
                head.moveTo(x, mid - 6)
                head.lineTo(x + 8, mid - 6)
                head.lineTo(x + 4, mid - 2)
                head.closeSubpath()
                p.drawPath(head)
            else:
                box = QRectF(x + .65, mid - 5, 14, 10)
                if kind == "published":
                    p.setPen(Qt.NoPen)
                    p.setBrush(accent)
                else:
                    p.setPen(QPen(accent, 1.3))
                    p.setBrush(theme.with_alpha(accent, 26))
                p.drawRoundedRect(box, 2.5, 2.5)
            x += 22 if kind != "now" else 14
            p.setPen(axis_pen())
            p.drawText(QRectF(x, 0, fm.horizontalAdvance(text) + 2, self.height()), Qt.AlignVCenter, text)
            x += fm.horizontalAdvance(text) + 22
        p.end()


def card_header_row(header, *extra):
    """A header with widgets on its right (chips, a legend)."""
    row = QHBoxLayout()
    row.addWidget(header, 1)
    for w in extra:
        row.addWidget(w, 0, Qt.AlignTop)
    return row


__all__ = ["ChartHeader", "LineChart", "BarChart", "RankBars", "Sparkline", "series_colors", "smooth_path",
           "nice_scale", "short_number", "full_number", "date_label", "UP_HEX", "DOWN_HEX", "TaktTrack", "TaktLegend"]
