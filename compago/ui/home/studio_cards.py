"""Studio-Home (Phase 58, 07.12.2026: "i want the software to be animated like this and have this
kind of colors, with all the diagrams and stuff" – after a TikTok dashboard in wine red and cream).

Four widgets for the Creator view:
- HeroCard: the week as a big accent card with a progress ring (published of planned).
- KpiCard: four tiles with numbers that count up and their change in words (v0.68: no sparkline,
  no pill); a tile lifts under the mouse.
- GrowthChartCard: followers or views over 30 days as an area chart that draws itself in, with
  a crosshair and the value under the mouse.
- PostMixCard: posts per platform as a ranked bar list (v0.68: was a donut).

Everything is painted with QPainter and moves through motion.animate, so "Bewegung reduzieren"
switches it all off. Numbers come from the Content-Planer and Analytics.
"""

from datetime import date, timedelta

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ...core import platforms
from ...storage import post_store, stats_store
from .. import motion, theme
from ..glass import GlassFrame
from ..widgets import charts
from ..widgets.common import Card, button, label
from compago.i18n import tr

LIFT_PX = 6                       # how far a tile rises under the mouse
DRAW_MS = 900                     # charts drawing themselves in
COUNT_MS = 800                    # numbers counting up
UP_HEX, DOWN_HEX = "#3F8F5F", "#B0413E"


def _number(value):
    """One format for every figure on Home: the whole number with a thousands dot (160.420).
    v0.68 "Ruhe": 160k next to 51.160 read as two different apps; short forms stay on chart axes."""
    if value is None:
        return "–"
    return charts.full_number(int(round(value)))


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


class Sparkline(charts.Sparkline):
    """A tiny line in the KPI tiles – the shared sparkline (v0.64.0)."""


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
    """'+12 %' in green, '−3' in red, nothing without a change. v0.68 "Ruhe": quiet text next to what
    it compares to, no glowing pill."""
    if not change:
        return "", ""
    color = charts.UP_HEX if change > 0 else charts.DOWN_HEX
    text = f"{'+' if change > 0 else '−'}{_number(abs(change))}{unit}"
    return text, (f"color: {color}; background: transparent; font-size: {theme.font_px(theme.px('subhead'))}px;"
                  f" font-weight: 500;")


class KpiTile(GlassFrame):
    clicked = Signal()

    def __init__(self, title):
        super().__init__()
        self.set_hoverable()
        self.setCursor(Qt.PointingHandCursor)
        # v0.68 "Ruhe": a figure card is a label, a number and its change with what it compares to.
        # The sparkline is gone – under "5 published" it was a wave, not data.
        box = QVBoxLayout(self)
        box.setContentsMargins(20, 18, 20, 18)
        box.setSpacing(4)
        box.addWidget(label(title, "rowMeta"))
        self.value = CountLabel()
        box.addWidget(self.value)
        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        self.badge = QLabel("")
        bottom.addWidget(self.badge)
        self.note = label("", "dim")
        bottom.addWidget(self.note)
        bottom.addStretch()
        box.addLayout(bottom)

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
            self.tiles[key].set(values[-1], change, note=tr("in 30 Tagen") if change else tr("letzte 30 Tage"))
        published = weekly_posts(db_path, published_only=True)
        change = published[-1] - published[-2]
        self.tiles["published"].set(week["published"], change,
                                    note=tr("ggü. letzter Woche") if change else tr("diese Woche"))
        overdue = week["overdue"]
        self.tiles["planned"].set(week["planned"], None,
                                  note=tr("{n} überfällig").format(n=overdue) if overdue else tr("diese Woche"))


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
        font = theme.font("large_title", tabular=True, base=self.font())     # a number that counts: tnum
        p.setFont(font)
        p.setPen(self.ink)
        p.drawText(self.rect().adjusted(0, -10, 0, -10), Qt.AlignCenter, f"{self.shown * 100:.0f}%")
        font = theme.font("caption", weight_=400, base=self.font())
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
                                f" border-radius: 12px; padding: 4px 12px; font-size: {theme.font_px(theme.px('subhead'))}px;")
        pill_row = QHBoxLayout()
        pill_row.addWidget(self.pill)
        pill_row.addStretch()
        left.addLayout(pill_row)
        self.headline = QLabel("")
        self.headline.setWordWrap(True)
        # v0.66.0: a title1 in the text font – Unbounded is kept for the display level (P1)
        size = theme.px("title1")
        self.headline.setStyleSheet(f"color: {ink}; background: transparent; font-size: {theme.font_px(size)}px;"
                                    f" font-weight: {theme.weight('title1')}; letter-spacing: {theme.tracking(size)}px;")
        left.addWidget(self.headline)
        self.line = QLabel("")
        self.line.setWordWrap(True)
        self.line.setStyleSheet(f"color: {soft}; background: transparent; font-size: {theme.font_px(theme.px('body'))}px;")
        left.addWidget(self.line)
        left.addStretch()
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        back = theme.ACCENT_HEX
        self.plan_button = QPushButton(tr("Beitrag planen"))
        self.plan_button.setStyleSheet(
            f"QPushButton {{ background: {ink}; color: {back}; border: none; border-radius: 16px;"
            f" padding: 0 20px; min-width: 0; font-size: {theme.font_px(theme.px('body'))}px; font-weight: 600; }}"
            f" QPushButton:hover {{ background: {theme.with_alpha(self.ink, 225).name(QColor.HexArgb)}; }}")
        self.idea_button = QPushButton(tr("Neue Idee"))
        self.idea_button.setStyleSheet(
            f"QPushButton {{ background: transparent; color: {ink}; border-radius: 16px;"
            f" border: 1px solid {theme.with_alpha(self.ink, 120).name(QColor.HexArgb)};"
            f" padding: 0 20px; font-size: {theme.font_px(theme.px('body'))}px; font-weight: 600; }}"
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


class AreaChart(charts.LineChart):
    """Values over days – the shared LineChart (v0.64.0): thin smooth line, hover shows day and value."""

    def __init__(self):
        super().__init__(empty=tr("Noch keine Zahlen. Trag sie unter Analytics ein oder verbinde YouTube."))
        self.points = []

    def set_points(self, points, before=None):
        """`before`: the same number for the period before – grey, mirrored under the line."""
        self.points = list(points)
        self.set_series([("", self.points)], ghost=before or None, ghost_label=tr("Die 30 Tage davor") if before else "")


class GrowthChartCard(Card):
    """Followers or views of all platforms over 30 days."""

    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Wachstum (30 Tage)"))
        self.kind = "followers"
        self.chips = {}
        for key, text in (("followers", tr("Follower")), ("views", tr("Aufrufe"))):
            chip = button(text, "chip")
            chip.setMinimumWidth(chip.fontMetrics().horizontalAdvance(text) + 32)   # v0.68: text no longer clipped
            chip.setCheckable(True)
            chip.clicked.connect(lambda _=False, k=key: self.show_kind(k))
            self.header.addWidget(chip)
            self.chips[key] = chip
        self.head = charts.ChartHeader()                   # label · big figure · change (v0.64.0)
        self.body.addWidget(self.head)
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
        earlier = [(d, v) for d, v in daily_total(self.kind, db_path, days=60) if d < points[0][0]] if points else []
        known = [v for _, v in earlier if v]
        self.chart.set_points(points, earlier if len(set(known)) > 1 else None)
        self.head.set_label(tr("Follower, alle Plattformen") if self.kind == "followers"
                            else tr("Aufrufe, alle Plattformen"))
        if points:
            change = points[-1][1] - points[0][1] if len(points) > 1 else None
            self.head.set_value(points[-1][1], change, tr("seit {day}").format(day=charts.date_label(points[0][0], 0)))
        else:
            self.head.set_value(None)


class PostMixCard(Card):
    """Which platforms the posts go to."""

    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Beitrags-Mix"))
        go = button("→", "iconButton", tr("Content-Planer öffnen"))
        go.setFixedSize(24, 24)
        go.clicked.connect(lambda: self.feature_requested.emit("planner"))
        self.header.addWidget(go)
        # v0.68 "Ruhe": a ranked list instead of a three-colour ring – the order reads at once, the
        # biggest platform leads in the accent, the rest stay grey (YouTube and Instagram were both red)
        self.total = label("", "rowMeta")
        self.body.addWidget(self.total)
        self.bars = charts.RankBars(empty=tr("Noch keine Beiträge. Plane den ersten im Content-Planer."))
        self.body.addWidget(self.bars)
        self.body.addStretch()

    def load(self, db_path=None):
        mix = platform_mix(db_path)
        total = sum(n for _, n in mix)
        self.total.setText(tr("{n} Beiträge geplant und veröffentlicht").format(n=total) if total else "")
        self.bars.set_items([(pl.name, n) for pl, n in mix[:6]],
                            fmt=lambda n: f"{round(n)} · {round(100 * n / total)} %" if total else str(n))

TYPES = {"hero": HeroCard, "kpis": KpiCard, "growth_chart": GrowthChartCard, "post_mix": PostMixCard}
