"""Studio-Home (Phase 58, 07.12.2026: "i want the software to be animated like this and have this
kind of colors, with all the diagrams and stuff" – after a TikTok dashboard in wine red and cream).

Four widgets for the Creator view:
- HeroCard: the week as a big accent card with a progress ring (published of planned).
- KpiCard: four tiles with numbers that count up, a change badge and a sparkline; a tile lifts
  under the mouse.
- GrowthChartCard: followers or views over 30 days as an area chart that draws itself in, with
  a crosshair and the value under the mouse.
- PostMixCard: posts per platform as a donut that sweeps round.

Everything is painted with QPainter and moves through motion.animate, so "Bewegung reduzieren"
switches it all off. Numbers come from the Content-Planer and Analytics.
"""

from datetime import date, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...core import platforms
from ...storage import post_store, stats_store
from .. import motion, theme
from ..glass import GlassFrame
from ..widgets.common import Card, button, label
from compago.i18n import tr

LIFT_PX = 6                       # how far a tile rises under the mouse
DRAW_MS = 900                     # charts drawing themselves in
COUNT_MS = 800                    # numbers counting up
UP_HEX, DOWN_HEX = "#3F8F5F", "#B0413E"


def _number(value):
    if value is None:
        return "–"
    value = int(round(value))
    if abs(value) >= 100_000:
        return f"{value / 1000:.0f}k".replace(".", ",")
    return f"{value:,}".replace(",", ".")


def _luminance(color):
    return 0.2126 * color.redF() + 0.7152 * color.greenF() + 0.0722 * color.blueF()


# --- data -----------------------------------------------------------------------------------
def daily_total(name, db_path=None, days=30, today=None):
    """[(iso day, total)] over the last `days` days: the sum over all platforms, each platform's
    last known value carried forward (numbers are entered now and then, not every day)."""
    today = today or date.today()
    start = today - timedelta(days=days - 1)
    rows = {pid: [(r["day"], r[name]) for r in stats_store.history(pid, db_path) if r[name] is not None]
            for pid in stats_store.platforms_with_numbers(db_path)}
    rows = {pid: known for pid, known in rows.items() if known}
    if not rows:
        return []
    out = []
    for i in range(days):
        day = (start + timedelta(days=i)).isoformat()
        values = [next((v for d, v in reversed(known) if d <= day), None) for known in rows.values()]
        values = [v for v in values if v is not None]
        if values:
            out.append((day, sum(values)))
    return out


def weekly_posts(db_path=None, weeks=8, published_only=False, today=None):
    """Posts per week (oldest first, this week last), by publish date."""
    today = today or date.today()
    monday = today - timedelta(days=today.weekday())
    counts = [0] * weeks
    for p in post_store.list_posts(db_path):
        if not p.get("publish_date") or (published_only and p["status"] != "published"):
            continue
        d = date.fromisoformat(p["publish_date"])
        back = (monday - (d - timedelta(days=d.weekday()))).days // 7
        if 0 <= back < weeks:
            counts[weeks - 1 - back] += 1
    return counts


def platform_mix(db_path=None):
    """[(platform, count)] of all planned and published posts, biggest first."""
    counts = {}
    for p in post_store.list_posts(db_path):
        counts[p["platform"]] = counts.get(p["platform"], 0) + 1
    return sorted(((platforms.get(pid), n) for pid, n in counts.items()), key=lambda x: -x[1])


# --- moving parts ---------------------------------------------------------------------------
class _PlayOnShow:
    """Data that arrives while the widget is hidden plays its animation when it first shows."""

    def _play_later_or_now(self, play):
        if self.isVisible():
            play()
        else:
            self._pending = play

    def showEvent(self, event):
        super().showEvent(event)
        play = getattr(self, "_pending", None)
        self._pending = None
        if play:
            play()


class CountLabel(_PlayOnShow, QLabel):
    """A number that counts up to its new value."""

    def __init__(self, name="bigName"):
        super().__init__("–")
        self.setObjectName(name)
        self._shown, self.target = 0.0, None

    def set_number(self, value):
        self.target = value
        if value is None:
            self.setText("–")
            return
        start = self._shown if self._shown != value else 0.0
        self._play_later_or_now(lambda: motion.animate(self, "count", start, float(value), COUNT_MS, self._show))
        if not self.isVisible():
            self._show(float(value))

    def _show(self, value):
        self._shown = value
        self.setText(_number(value))


class Sparkline(_PlayOnShow, QWidget):
    """A tiny line with a soft fill, drawn from left to right."""

    def __init__(self, color=None):
        super().__init__()
        self.values, self.progress, self._color = [], 1.0, color
        self.setFixedHeight(36)
        self.setMinimumWidth(60)

    def set_values(self, values):
        if values == self.values:
            return
        self.values = list(values)
        self._play_later_or_now(lambda: motion.animate(self, "draw", 0.0, 1.0, DRAW_MS, self._draw))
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
        r = QRectF(self.rect()).adjusted(2, 4, -2, -3)
        low, high = min(self.values), max(self.values)
        span = (high - low) or 1
        step = r.width() / (len(self.values) - 1)
        pts = [QPointF(r.left() + i * step, r.bottom() - (v - low) / span * r.height())
               for i, v in enumerate(self.values)]
        line = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):                     # smooth: curves through the midpoints
            mid = (a.x() + b.x()) / 2
            line.cubicTo(QPointF(mid, a.y()), QPointF(mid, b.y()), b)
        p.setClipRect(QRectF(0, 0, self.width() * self.progress, self.height()))
        fill = QPainterPath(line)
        fill.lineTo(pts[-1].x(), r.bottom())
        fill.lineTo(pts[0].x(), r.bottom())
        grad = QLinearGradient(0, r.top(), 0, r.bottom())
        grad.setColorAt(0, theme.with_alpha(color, 70))
        grad.setColorAt(1, theme.with_alpha(color, 0))
        p.fillPath(fill, grad)
        p.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)
        p.end()


class Lift(QWidget):
    """Holds one tile and lets it rise a few pixels under the mouse (like a card on a desk)."""

    def __init__(self, tile):
        super().__init__()
        self.tile = tile
        self._lift = 0.0
        self.box = QVBoxLayout(self)
        self.box.setSpacing(0)
        self.box.addWidget(tile)
        self._set_lift(0.0)

    def _set_lift(self, value):
        self._lift = value
        up = round(LIFT_PX * value)
        self.box.setContentsMargins(0, LIFT_PX - up, 0, up)

    def enterEvent(self, event):
        super().enterEvent(event)
        motion.animate(self, "lift", self._lift, 1.0, motion.HOVER_MS * 2, self._set_lift)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        motion.animate(self, "lift", self._lift, 0.0, motion.LEAVE_MS * 2, self._set_lift)


def _badge(change, unit=""):
    """'+12 %' in green, '−3' in red, nothing without a change."""
    if not change:
        return "", ""
    color = UP_HEX if change > 0 else DOWN_HEX
    text = f"{'+' if change > 0 else '−'}{_number(abs(change))}{unit}"
    return text, (f"color: {color}; background: {theme.with_alpha(color, 30).name(QColor.HexArgb)};"
                  f" border-radius: 10px; padding: 0 8px; font-size: {theme.font_px(11)}px; font-weight: 600;")


class KpiTile(GlassFrame):
    clicked = Signal()

    def __init__(self, title):
        super().__init__()
        self.set_hoverable()
        self.setCursor(Qt.PointingHandCursor)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 16, 18, 12)
        box.setSpacing(4)
        top = QHBoxLayout()
        top.addWidget(label(title, "rowMeta"))
        top.addStretch()
        self.badge = QLabel("")
        self.badge.setFixedHeight(20)
        top.addWidget(self.badge, 0, Qt.AlignVCenter)
        box.addLayout(top)
        self.value = CountLabel()
        box.addWidget(self.value)
        self.note = label("", "dim")
        box.addWidget(self.note)
        self.spark = Sparkline()
        box.addWidget(self.spark)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def set(self, value, change=None, unit="", note="", series=()):
        self.value.set_number(value)
        text, style = _badge(change, unit)
        self.badge.setText(text)
        self.badge.setStyleSheet(style)
        self.badge.setVisible(bool(text))
        self.note.setText(note)
        self.spark.set_values(series)


class KpiCard(Card):
    """Four separate glass tiles (no card behind them): followers, views, published, planned."""

    feature_requested = Signal(str)
    PARTS = (("followers", tr("Follower")), ("views", tr("Aufrufe")),
             ("published", tr("Veröffentlicht")), ("planned", tr("Geplant")))

    def __init__(self):
        super().__init__(tr("Kennzahlen"))
        self.title_label.hide()
        self.body.setContentsMargins(0, 0, 0, 0)
        self._base = (0, 0, 0, 0, 0)
        self.grid = QGridLayout()
        self.grid.setSpacing(12)
        self.tiles, self.lifts = {}, []
        for key, title in self.PARTS:
            tile = KpiTile(title)
            tile.clicked.connect(lambda k=key: self._open(k))
            self.tiles[key] = tile
            self.lifts.append(Lift(tile))
        self._columns = None
        self.body.addLayout(self.grid)
        self._place(4)

    def _open(self, key):
        self.feature_requested.emit("analytics" if key in ("followers", "views") else "planner")

    def _place(self, columns):
        if columns == self._columns:
            return
        self._columns = columns
        for i, lift in enumerate(self.lifts):
            self.grid.addWidget(lift, i // columns, i % columns)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place(4 if self.width() >= 760 else 2)

    def paintEvent(self, event):
        pass                                             # the tiles are the glass

    def load(self, db_path=None):
        week = post_store.week_stats(db_path)
        for key in ("followers", "views"):
            series = daily_total(key, db_path)
            if not series:
                self.tiles[key].set(None, note=tr("Noch keine Zahlen"))
                continue
            values = [v for _, v in series]
            change = values[-1] - values[0] if len(values) > 1 else None
            self.tiles[key].set(values[-1], change, note=tr("letzte 30 Tage"), series=values)
        published = weekly_posts(db_path, published_only=True)
        planned = weekly_posts(db_path)
        self.tiles["published"].set(week["published"], published[-1] - published[-2],
                                    note=tr("diese Woche"), series=published)
        overdue = week["overdue"]
        self.tiles["planned"].set(week["planned"], None,
                                  note=tr("{n} überfällig").format(n=overdue) if overdue else tr("diese Woche"),
                                  series=planned)


class HeroRing(_PlayOnShow, QWidget):
    """The big ring in the hero card: share of this week's posts already out."""

    def __init__(self):
        super().__init__()
        self.value, self.shown, self.ink = 0.0, 0.0, QColor("#FFFFFF")
        self.setFixedSize(132, 132)

    def set_value(self, value):
        self.value = value
        self._play_later_or_now(lambda: motion.animate(self, "ring", 0.0, value, DRAW_MS + 300, self._show))
        if not self.isVisible():
            self._show(value)

    def _show(self, value):
        self.shown = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(10, 10, self.width() - 20, self.height() - 20)
        p.setPen(QPen(theme.with_alpha(self.ink, 50), 11, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(box)
        if self.shown > 0.005:
            p.setPen(QPen(theme.with_alpha(self.ink, 40), 19, Qt.SolidLine, Qt.RoundCap))   # soft glow
            p.drawArc(box, 90 * 16, int(-self.shown * 360 * 16))
            p.setPen(QPen(self.ink, 11, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, 90 * 16, int(-self.shown * 360 * 16))
        font = QFont(self.font())
        font.setPixelSize(theme.font_px(28))
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(self.ink)
        p.drawText(self.rect().adjusted(0, -10, 0, -10), Qt.AlignCenter, f"{self.shown * 100:.0f}%")
        font.setPixelSize(theme.font_px(11))
        font.setWeight(QFont.Normal)
        p.setFont(font)
        p.setPen(theme.with_alpha(self.ink, 190))
        p.drawText(self.rect().adjusted(0, 30, 0, 30), Qt.AlignCenter, tr("veröffentlicht"))
        p.end()


class HeroCard(Card):
    """The week at a glance on a big card in the accent colour."""

    feature_requested = Signal(str)
    create_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Deine Woche"))
        self.body.setContentsMargins(30, 26, 30, 26)
        self.setMinimumHeight(230)
        color = QColor(theme.ACCENT_HEX)
        self.ink = QColor("#FFFFFF") if _luminance(color) < 0.55 else QColor("#1C1E22")
        ink, soft = self.ink.name(), theme.with_alpha(self.ink, 200).name(QColor.HexArgb)
        self.title_label.setStyleSheet(f"color: {soft}; background: transparent;")
        row = QHBoxLayout()
        row.setSpacing(24)
        left = QVBoxLayout()
        left.setSpacing(10)
        self.pill = QLabel("")
        self.pill.setStyleSheet(f"color: {ink}; background: {theme.with_alpha(self.ink, 34).name(QColor.HexArgb)};"
                                f" border-radius: 12px; padding: 4px 12px; font-size: {theme.font_px(12)}px;")
        pill_row = QHBoxLayout()
        pill_row.addWidget(self.pill)
        pill_row.addStretch()
        left.addLayout(pill_row)
        self.headline = QLabel("")
        self.headline.setWordWrap(True)
        self.headline.setStyleSheet(f"color: {ink}; background: transparent; font-size: {theme.font_px(28)}px; font-weight: 600;")
        left.addWidget(self.headline)
        self.line = QLabel("")
        self.line.setWordWrap(True)
        self.line.setStyleSheet(f"color: {soft}; background: transparent; font-size: {theme.font_px(14)}px;")
        left.addWidget(self.line)
        left.addStretch()
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        back = theme.ACCENT_HEX
        self.plan_button = QPushButton(tr("Beitrag planen"))
        self.plan_button.setStyleSheet(
            f"QPushButton {{ background: {ink}; color: {back}; border: none; border-radius: 16px;"
            f" padding: 0 20px; min-width: 0; font-size: {theme.font_px(13)}px; font-weight: 600; }}"
            f" QPushButton:hover {{ background: {theme.with_alpha(self.ink, 225).name(QColor.HexArgb)}; }}")
        self.idea_button = QPushButton(tr("Neue Idee"))
        self.idea_button.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {ink}; border-radius: 16px;"
            f" border: 1px solid {theme.with_alpha(self.ink, 120).name(QColor.HexArgb)};"
            f" padding: 0 20px; font-size: {theme.font_px(13)}px; font-weight: 600; }}"
            f" QPushButton:hover {{ background: {theme.with_alpha(self.ink, 30).name(QColor.HexArgb)}; }}")
        for b in (self.plan_button, self.idea_button):
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(38)
            buttons.addWidget(b)
        buttons.addStretch()
        self.plan_button.clicked.connect(lambda: self.feature_requested.emit("planner"))
        self.idea_button.clicked.connect(lambda: self.create_requested.emit("idea"))
        left.addLayout(buttons)
        row.addLayout(left, 1)
        self.ring = HeroRing()
        self.ring.ink = self.ink
        row.addWidget(self.ring, 0, Qt.AlignVCenter)
        self.body.addLayout(row)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = theme.GLASS_SHADOW_PX
        r = QRectF(self.rect()).adjusted(m, m, -m, -m)
        radius = theme.GLASS_RADIUS
        for grow, alpha in ((4, 18), (2, 26)):                   # soft shadow
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(r.adjusted(-grow + 1, -grow + 3, grow - 1, grow + 1), radius + grow, radius + grow)
        base = QColor(theme.ACCENT_HEX)
        grad = QLinearGradient(r.topLeft(), r.bottomRight())
        grad.setColorAt(0, base.lighter(118))
        grad.setColorAt(0.55, base)
        grad.setColorAt(1, base.darker(135))
        p.setBrush(grad)
        p.drawRoundedRect(r, radius, radius)
        shine = QLinearGradient(r.topLeft(), r.bottomLeft())    # glass sheen on the upper half
        shine.setColorAt(0, QColor(255, 255, 255, 46))
        shine.setColorAt(0.5, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawRoundedRect(r, radius, radius)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 60), 1))
        p.drawRoundedRect(r.adjusted(.5, .5, -.5, -.5), radius, radius)
        p.end()

    def load(self, db_path=None):
        week = post_store.week_stats(db_path)
        total = week["published"] + week["planned"]
        kw = date.today().isocalendar()[1]
        self.pill.setText(tr("KW {kw} · {n} Beiträge diese Woche").format(kw=kw, n=total))
        if total == 0:
            self.headline.setText(tr("Diese Woche ist noch leer"))
            self.line.setText(tr("Plane den ersten Beitrag – der Ring füllt sich mit jedem veröffentlichten."))
        elif week["published"] >= total:
            self.headline.setText(tr("Alles draußen – starke Woche"))
            self.line.setText(tr("{p} von {t} Beiträgen veröffentlicht.").format(p=week["published"], t=total))
        else:
            self.headline.setText(tr("Eine volle Woche liegt vor dir"))
            self.line.setText(tr("{p} von {t} Beiträgen veröffentlicht.").format(p=week["published"], t=total))
        self.ring.set_value(week["published"] / total if total else 0.0)


class AreaChart(_PlayOnShow, QWidget):
    """Values over days as a filled curve. Draws itself in; the mouse shows day and value."""

    def __init__(self):
        super().__init__()
        self.points, self.progress, self.hover = [], 1.0, None
        self.empty = tr("Noch keine Zahlen. Trag sie unter Analytics ein oder verbinde YouTube.")
        self.setMinimumHeight(200)
        self.setMouseTracking(True)

    def set_points(self, points):
        if points == self.points:
            return
        self.points = list(points)
        self.hover = None
        self._play_later_or_now(lambda: motion.animate(self, "draw", 0.0, 1.0, DRAW_MS, self._draw))
        self.update()

    def _draw(self, value):
        self.progress = value
        self.update()

    def _area(self):
        return QRectF(self.rect()).adjusted(44, 12, -12, -26)

    def _xy(self):
        r = self._area()
        values = [v for _, v in self.points]
        low, high = min(values), max(values)
        pad = (high - low) * 0.15 or max(high * 0.1, 1)
        low, high = max(0, low - pad), high + pad
        step = r.width() / max(len(values) - 1, 1)
        return low, high, [QPointF(r.left() + i * step, r.bottom() - (v - low) / (high - low) * r.height())
                           for i, v in enumerate(values)]

    def mouseMoveEvent(self, event):
        if len(self.points) > 1:
            r = self._area()
            i = round((event.position().x() - r.left()) / (r.width() / (len(self.points) - 1)))
            i = max(0, min(i, len(self.points) - 1))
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
        if len(self.points) < 2:
            p.setPen(QColor(theme.DIM_HEX))
            p.drawText(self.rect(), Qt.AlignCenter | Qt.TextWordWrap, self.empty)
            return
        r = self._area()
        low, high, pts = self._xy()
        font = QFont(self.font())
        font.setPixelSize(theme.font_px(10))
        p.setFont(font)
        for i in range(4):                                        # faint grid with values
            y = r.bottom() - r.height() * i / 3
            p.setPen(QPen(theme.ink(16), 1, Qt.DashLine))
            p.drawLine(QPointF(r.left(), y), QPointF(r.right(), y))
            p.setPen(QColor(theme.MUTED_HEX))
            p.drawText(QRectF(0, y - 8, 38, 16), Qt.AlignRight | Qt.AlignVCenter, _number(low + (high - low) * i / 3))
        for i in (0, len(self.points) // 2, len(self.points) - 1):  # three dates under it
            d = date.fromisoformat(self.points[i][0])
            align = Qt.AlignLeft if i == 0 else Qt.AlignRight if i == len(self.points) - 1 else Qt.AlignHCenter
            x = pts[i].x() - (0 if i == 0 else 60 if i == len(self.points) - 1 else 30)
            p.drawText(QRectF(x, r.bottom() + 8, 60, 14), align, f"{d:%d.%m.}")
        color = QColor(theme.ACCENT_HEX)
        line = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):
            mid = (a.x() + b.x()) / 2
            line.cubicTo(QPointF(mid, a.y()), QPointF(mid, b.y()), b)
        p.save()
        p.setClipRect(QRectF(0, 0, r.left() + r.width() * self.progress + 2, self.height()))
        fill = QPainterPath(line)
        fill.lineTo(pts[-1].x(), r.bottom())
        fill.lineTo(pts[0].x(), r.bottom())
        grad = QLinearGradient(0, r.top(), 0, r.bottom())
        grad.setColorAt(0, theme.with_alpha(color, 90))
        grad.setColorAt(1, theme.with_alpha(color, 0))
        p.fillPath(fill, grad)
        p.setPen(QPen(color, 2.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(line)
        p.restore()
        if self.progress < 1:                                    # the pen tip while drawing
            x = r.left() + r.width() * self.progress
            tip = min(range(len(pts)), key=lambda i: abs(pts[i].x() - x))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(pts[tip], 4, 4)
        if self.hover is not None and self.progress >= 1:
            pt = pts[self.hover]
            p.setPen(QPen(theme.ink(60), 1))
            p.drawLine(QPointF(pt.x(), r.top()), QPointF(pt.x(), r.bottom()))
            p.setPen(QPen(QColor(theme.PANEL_HEX), 2))
            p.setBrush(color)
            p.drawEllipse(pt, 5, 5)
            day, value = self.points[self.hover]
            text = f"{date.fromisoformat(day):%d.%m.}  ·  {_number(value)}"
            font.setPixelSize(theme.font_px(12))
            font.setWeight(QFont.DemiBold)
            p.setFont(font)
            w = p.fontMetrics().horizontalAdvance(text) + 20
            box = QRectF(min(max(pt.x() - w / 2, 0), self.width() - w), max(pt.y() - 38, 0), w, 26)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.TEXT_HEX))
            p.drawRoundedRect(box, 13, 13)
            p.setPen(QColor(theme.PANEL_HEX))
            p.drawText(box, Qt.AlignCenter, text)
        p.end()


class GrowthChartCard(Card):
    """Followers or views of all platforms over 30 days."""

    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Wachstum (30 Tage)"))
        self.kind = "followers"
        self.chips = {}
        for key, text in (("followers", tr("Follower")), ("views", tr("Aufrufe"))):
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.clicked.connect(lambda _=False, k=key: self.show_kind(k))
            self.header.addWidget(chip)
            self.chips[key] = chip
        top = QHBoxLayout()
        self.total = CountLabel("bigName")
        top.addWidget(self.total)
        self.badge = QLabel("")
        self.badge.setFixedHeight(20)
        top.addSpacing(6)
        top.addWidget(self.badge, 0, Qt.AlignVCenter)
        top.addStretch()
        self.body.addLayout(top)
        self.chart = AreaChart()
        self.body.addWidget(self.chart, 1)
        self._db = None

    def show_kind(self, kind):
        self.kind = kind
        self.load(self._db)

    def load(self, db_path=None):
        self._db = db_path
        for key, chip in self.chips.items():
            chip.setChecked(key == self.kind)
        points = daily_total(self.kind, db_path)
        self.chart.set_points(points)
        if points:
            self.total.set_number(points[-1][1])
            text, style = _badge(points[-1][1] - points[0][1])
        else:
            self.total.set_number(None)
            text, style = "", ""
        self.badge.setText(text)
        self.badge.setStyleSheet(style)
        self.badge.setVisible(bool(text))


class Donut(_PlayOnShow, QWidget):
    """Parts of a whole as a ring; sweeps round when new data arrives."""

    def __init__(self):
        super().__init__()
        self.parts, self.sweep = [], 1.0
        self.setFixedSize(150, 150)

    def set_parts(self, parts):
        if parts == self.parts:
            return
        self.parts = list(parts)
        self._play_later_or_now(lambda: motion.animate(self, "sweep", 0.0, 1.0, DRAW_MS + 200, self._go))
        self.update()

    def _go(self, value):
        self.sweep = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(12, 12, self.width() - 24, self.height() - 24)
        p.setPen(QPen(theme.ink(18), 16))
        p.drawEllipse(box)
        total = sum(n for _, n in self.parts)
        if total:
            angle, gap = 90.0, 3.0 if len(self.parts) > 1 else 0.0
            end = 90.0 - 360.0 * self.sweep
            for color, n in self.parts:
                span = 360.0 * n / total
                draw = min(span - gap, angle - end - gap)
                if draw > 0:
                    p.setPen(QPen(QColor(color), 16, Qt.SolidLine, Qt.FlatCap))
                    p.drawArc(box, int((angle - gap / 2) * 16), int(-draw * 16))
                angle -= span
        font = QFont(self.font())
        font.setPixelSize(theme.font_px(26))
        font.setWeight(QFont.DemiBold)
        p.setFont(font)
        p.setPen(QColor(theme.TEXT_HEX))
        p.drawText(self.rect().adjusted(0, -8, 0, -8), Qt.AlignCenter, str(round(total * self.sweep)))
        font.setPixelSize(theme.font_px(11))
        font.setWeight(QFont.Normal)
        p.setFont(font)
        p.setPen(QColor(theme.MUTED_HEX))
        p.drawText(self.rect().adjusted(0, 26, 0, 26), Qt.AlignCenter, tr("Beiträge"))
        p.end()


class PostMixCard(Card):
    """Which platforms the posts go to."""

    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Beitrags-Mix"))
        go = button("→", "iconButton", tr("Content-Planer öffnen"))
        go.setFixedSize(24, 24)
        go.clicked.connect(lambda: self.feature_requested.emit("planner"))
        self.header.addWidget(go)
        row = QHBoxLayout()
        row.setSpacing(18)
        self.donut = Donut()
        row.addWidget(self.donut, 0, Qt.AlignVCenter)
        self.legend = QVBoxLayout()
        self.legend.setSpacing(6)
        row.addLayout(self.legend, 1)
        self.body.addLayout(row)
        self.body.addStretch()

    def load(self, db_path=None):
        mix = platform_mix(db_path)
        self.donut.set_parts([(pl.color, n) for pl, n in mix])
        while self.legend.count():
            item = self.legend.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        total = sum(n for _, n in mix)
        if not mix:
            self.legend.addWidget(label(tr("Noch keine Beiträge. Plane den ersten im Content-Planer."), "dim", wrap=True))
        for pl, n in mix[:6]:
            line = QWidget()
            box = QHBoxLayout(line)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(8)
            dot = QLabel()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet(f"background: {pl.color}; border-radius: 5px;")
            box.addWidget(dot)
            box.addWidget(label(pl.name, "rowTitle"), 1)
            box.addWidget(label(f"{n} · {round(100 * n / total)} %", "rowMeta"))
            self.legend.addWidget(line)
        self.legend.addStretch()


TYPES = {"hero": HeroCard, "kpis": KpiCard, "growth_chart": GrowthChartCard, "post_mix": PostMixCard}
