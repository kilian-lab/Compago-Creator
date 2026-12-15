"""Analytics (Phase 55): the creator's numbers per platform, written down and shown as a history.

Compago does not read numbers from any platform by itself until an integration is connected:
the creator looks them up (followers, views, likes, comments) and enters them, one row per day.
The page shows the latest value and the change, a chart of the history and the goal set under
Integrationen. Missing numbers stay empty; nothing is estimated.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

from PySide6.QtCore import QRectF, QRegularExpression, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QGridLayout, QHBoxLayout, QLineEdit, QMenu, QMessageBox,
                               QVBoxLayout, QWidget)

from ...core import best_time, platforms
from ...integrations import youtube, youtube_public
from ...storage import stats_store
from ...ui import motion, theme
from ...ui.glass import GlassFrame
from ...ui.widgets.charts import LineChart, RankBars
from ...ui.widgets.common import Card, FeaturePage, button, clear_list, label, scroll_list
from ...ui.widgets.forms import DateField, FormDialog
from compago.i18n import tr
from .best_time_card import BestTimeCard

NAMES = {"followers": tr("Follower"), "views": tr("Aufrufe"), "likes": tr("Likes"), "comments": tr("Kommentare")}
RANGES = ((30, tr("30 Tage")), (90, tr("90 Tage")), (365, tr("1 Jahr")), (0, tr("Alles")))


def number(value):
    """12345 -> '12.345', 1234567 -> '1,2 Mio.' (German style)."""
    if value is None:
        return "–"
    if abs(value) >= 1_000_000_000:
        return f"{value / 1_000_000_000:.1f}".replace(".", ",") + " " + tr("Mrd.")
    if abs(value) >= 1_000_000:
        return f"{value / 1_000_000:.1f}".replace(".", ",") + " " + tr("Mio.")
    return f"{value:,}".replace(",", ".")


def axis_number(value, step):
    """Axis label: as many decimals as the step between the lines needs (5,74 M / 5,78 M, not 5,8 M twice)."""
    for size, unit in ((1_000_000_000, "Mrd."), (1_000_000, "Mio.")):
        if abs(value) >= size:
            digits = 1 if step >= size / 10 else 2 if step >= size / 100 else 3
            return f"{value / size:.{digits}f}".replace(".", ",") + " " + tr(unit)
    return number(round(value))


def change_text(change):
    if change is None:
        return ""
    return ("+" if change > 0 else "±" if change == 0 else "−") + number(abs(change))


class HistoryChart(LineChart):
    """One number over the days (v0.59: one entry is a point, two and more a line).

    Since v0.64.0 the shared LineChart: thin smooth line, quiet grid, goal as a dashed line."""

    def __init__(self, parent=None):
        super().__init__(parent, empty=tr("Noch keine Zahlen für diese Auswahl."), min_height=200)
        self.points = []                       # [(date, value)]
        self.single_hint = tr("Erst ein Eintrag – ab dem nächsten wird daraus eine Linie. Mit YouTube verbunden "
                              "kommt jeden Tag einer von selbst dazu.")

    def set_data(self, points, color=None, goal=None):
        self.points = [(date.fromisoformat(d), v) for d, v in points if v is not None]
        self.set_series([("", self.points)], goal=goal, colors=[color] if color else None)


class PlatformBars(RankBars):
    """Latest number per platform, largest first – works from the first entry."""

    def __init__(self, parent=None):
        super().__init__(parent, empty=tr("Noch keine Zahlen."))
        self.rows = []                         # [(name, color, value)]

    def set_rows(self, rows):
        self.rows = rows
        self.set_items([(name, value, color) for name, color, value in rows])


class GoalRing(QWidget):
    """Followers towards the goal set under Integrationen, as a ring that fills."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.share, self.shown, self.text = None, 0.0, ""
        self.color = QColor(theme.ACCENT_HEX)
        self.setFixedSize(156, 156)

    def set_goal(self, latest, goal, color=None):
        self.color = QColor(color or theme.ACCENT_HEX)
        if not goal or latest is None:
            self.share, self.text = None, ""
            self.update()
            return
        self.share = min(1.0, latest / goal)
        self.text = tr("von {goal}").format(goal=number(goal))
        motion.animate(self, "ring", 0.0, self.share, 1100, self._show)

    def _show(self, value):
        self.shown = value
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(14, 14, self.width() - 28, self.height() - 28)
        p.setPen(QPen(QColor(theme.ink(22)), 12, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(box)
        font = QFont(self.font())
        if self.share is None:
            p.setPen(QColor(theme.ink(150)))
            p.drawText(self.rect().adjusted(20, 0, -20, 0), Qt.AlignCenter | Qt.TextWordWrap,
                       tr("Ziel unter Integrationen setzen"))
            p.end()
            return
        if self.shown > 0.003:
            p.setPen(QPen(self.color, 12, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, 90 * 16, int(-self.shown * 360 * 16))
        font = theme.font("large_title", tabular=True, base=font)          # a number that counts: tnum
        p.setFont(font)
        p.setPen(QColor(theme.TEXT_HEX))
        p.drawText(self.rect().adjusted(0, -12, 0, -12), Qt.AlignCenter, f"{self.shown * 100:.0f}%")
        font = theme.font("caption", weight_=400, base=font)
        p.setFont(font)
        p.setPen(QColor(theme.MUTED_HEX))
        p.drawText(self.rect().adjusted(0, 30, 0, 30), Qt.AlignCenter, self.text)
        p.end()


class MetricTile(GlassFrame):
    """One number: label, latest value, change in the chosen range. Click to show it in the chart."""

    def __init__(self, key, on_click):
        super().__init__()
        self.setObjectName("card")
        self.key = key
        self.setCursor(Qt.PointingHandCursor)
        self._on_click = on_click
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 14, 18, 14)
        box.setSpacing(2)
        self.title = label(NAMES[key], "cardTitle")
        self.value = label("–", "bigName")
        self.change = label("", "rowMeta")
        for w in (self.title, self.value, self.change):
            box.addWidget(w)

    def set_numbers(self, latest, change, days):
        motion.count_to(self.value, number(latest))
        if change is None:
            self.change.setText(tr("noch kein Vergleich") if latest is not None else tr("nicht eingetragen"))
        else:
            span = tr("seit Beginn") if not days else tr("in {n} Tagen").format(n=days)
            self.change.setText(f"{change_text(change)} {span}")

    def set_selected(self, on):
        self.setProperty("selected", on)
        self.title.setObjectName("sectionLabel" if on else "cardTitle")
        self.title.style().unpolish(self.title)
        self.title.style().polish(self.title)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._on_click(self.key)
        super().mousePressEvent(event)


class NumbersDialog(FormDialog):
    """Enter (or correct) the numbers of one platform for one day."""

    def __init__(self, platform, row=None, parent=None):
        super().__init__(tr("Zahlen eintragen"), parent, width=420)
        self.platform_box = QComboBox()
        for p in platforms.PLATFORMS:
            self.platform_box.addItem(p.name, p.id)
        self.platform_box.setCurrentIndex(max(0, self.platform_box.findData(platform)))
        self.add_row(tr("PLATTFORM"), self.platform_box)
        self.day = DateField(tr("Tag"), (row or {}).get("day") or date.today().isoformat())
        self.day.enabled.hide()                              # a day is always needed here
        self.add_row(tr("TAG"), self.day)
        grid_host = QWidget()
        grid = QGridLayout(grid_host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        self.fields = {}
        for i, key in enumerate(stats_store.VALUES):
            # v0.59.1: a text field, not a QSpinBox – a spin box holds at most 2.1 billion and
            # "Bearbeiten" crashed on a channel with 6.1 billion views (OverflowError, 07.12.2026)
            box = QLineEdit()
            box.setPlaceholderText(tr("leer"))
            box.setValidator(QRegularExpressionValidator(QRegularExpression(r"[\d.  ]{0,20}")))
            value = (row or {}).get(key)
            box.setText("" if value is None else f"{value:,}".replace(",", "."))
            grid.addWidget(label(NAMES[key], "sectionLabel"), (i // 2) * 2, i % 2)
            grid.addWidget(box, (i // 2) * 2 + 1, i % 2)
            self.fields[key] = box
        self.add_row("", grid_host)
        self.note = QLineEdit((row or {}).get("note") or "")
        self.note.setPlaceholderText(tr("z. B. Video ging viral, Kollab, Pause …"))
        self.add_row(tr("NOTIZ"), self.note)
        self.add_row("", label(tr("Leere Felder bleiben leer – Compago schätzt nichts."), "dim", wrap=True))
        self.finish()

    def values(self):
        digits = {k: "".join(ch for ch in b.text() if ch.isdigit()) for k, b in self.fields.items()}
        nums = {k: (int(d) if d else None) for k, d in digits.items()}
        return self.platform_box.currentData(), self.day.value(), self.note.text().strip(), nums


class AnalyticsView(FeaturePage):
    feature_requested = Signal(str)

    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("Analytics"), tr("Deine Zahlen je Plattform – eingetragen, nicht geschätzt."), parent)
        self._db = db_path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-yt-public")
        self._job = None
        self._poll = QTimer(self)
        self._poll.setInterval(150)
        self._poll.timeout.connect(self._check_job)
        self.shown = "followers"
        self.days = 90

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.platform_box = QComboBox()
        self.platform_box.activated.connect(lambda i: self.refresh())
        bar.addWidget(self.platform_box)
        bar.addSpacing(12)
        self.range_buttons = QButtonGroup(self)
        for days, text in RANGES:
            b = button(text, "chip")
            b.setCheckable(True)
            b.setChecked(days == self.days)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(text) + 34)
            b.clicked.connect(lambda checked=False, d=days: self.set_range(d))
            self.range_buttons.addButton(b)
            bar.addWidget(b)
        bar.addStretch()
        self.add_button = button(tr("+ Zahlen eintragen"), "", opens_window=True)
        self.add_button.setMinimumWidth(self.add_button.fontMetrics().horizontalAdvance(self.add_button.text()) + 44)
        self.add_button.clicked.connect(lambda: self.edit_row(None))
        bar.addWidget(self.add_button)
        self.body.addLayout(bar)

        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        self.tiles = {}
        for key in stats_store.VALUES:
            tile = MetricTile(key, self.set_metric)
            tiles.addWidget(tile, 1)
            self.tiles[key] = tile
        self.body.addLayout(tiles)

        # v0.59: history and goal side by side, the platform comparison next to the entries
        top_row, bottom_row = QHBoxLayout(), QHBoxLayout()
        top_row.setSpacing(10)
        bottom_row.setSpacing(10)
        self.chart_card = Card(tr("Verlauf"))
        self.goal_label = label("", "dim")
        self.chart_card.header.addWidget(self.goal_label)
        self.chart = HistoryChart()
        self.chart_card.body.addWidget(self.chart)
        top_row.addWidget(self.chart_card, 3)
        self.goal_card = Card(tr("Ziel"))
        self.goal_ring = GoalRing()
        self.goal_card.body.addStretch()
        self.goal_card.body.addWidget(self.goal_ring, 0, Qt.AlignHCenter)
        self.goal_card.body.addStretch()
        top_row.addWidget(self.goal_card, 1)
        self.body.addLayout(top_row, 3)

        self.compare_card = Card(tr("Plattformen im Vergleich"))
        self.bars = PlatformBars()
        self.compare_card.body.addWidget(self.bars)
        self.compare_card.body.addStretch()
        bottom_row.addWidget(self.compare_card, 1)
        self.rows_card = Card(tr("Einträge"))
        area, self.rows = scroll_list()
        area.setMinimumHeight(110)
        self.rows_card.body.addWidget(area)
        bottom_row.addWidget(self.rows_card, 1)
        self.best_card = BestTimeCard()                         # Phase 60
        bottom_row.addWidget(self.best_card, 1)
        self.body.addLayout(bottom_row, 2)
        self.refresh()

    # --- state ---------------------------------------------------------------------------
    def platform(self):
        return self.platform_box.currentData()

    def set_platform(self, platform_id):
        self._fill_platforms(platform_id)
        self.refresh()

    def set_range(self, days):
        self.days = days
        self.refresh()

    def set_metric(self, key):
        self.shown = key
        self.refresh()

    def _fill_platforms(self, keep=None):
        keep = keep or self.platform()
        with_numbers = stats_store.platforms_with_numbers(self._db)
        ids = with_numbers + [p for p in stats_store.profiles(self._db) if p not in with_numbers]
        if keep and keep not in ids:
            ids.append(keep)
        if not ids:
            ids = ["youtube"]
        order = [p.id for p in platforms.PLATFORMS]
        ids.sort(key=lambda i: order.index(i) if i in order else len(order))
        self.platform_box.blockSignals(True)
        self.platform_box.clear()
        for pid in ids:
            self.platform_box.addItem(platforms.get(pid).name, pid)
        self.platform_box.setCurrentIndex(max(0, self.platform_box.findData(keep or ids[0])))
        self.platform_box.blockSignals(False)

    # --- data ----------------------------------------------------------------------------
    def refresh(self):
        self._fill_platforms()
        pid = self.platform()
        plat = platforms.get(pid)
        summary = stats_store.summary(pid, self._db, days=self.days or 100_000)
        for key, tile in self.tiles.items():
            tile.set_numbers(*summary[key], self.days)
            tile.set_selected(key == self.shown)
        rows = stats_store.history(pid, self._db, days=self.days or None)
        goal = None
        if self.shown == "followers":
            goal = (stats_store.profiles(self._db).get(pid) or {}).get("goal")
        self.chart.set_data([(r["day"], r[self.shown]) for r in rows], plat.color, goal)
        self.chart_card.title_label.setText(tr("Verlauf") + " · " + NAMES[self.shown])
        latest = summary["followers"][0]
        if goal and latest is not None:
            self.goal_label.setText(tr("Ziel {goal}: {pct} % erreicht").format(
                goal=number(goal), pct=min(100, round(latest * 100 / goal))))
        else:
            self.goal_label.setText("")
        goal_of = (stats_store.profiles(self._db).get(pid) or {}).get("goal")
        # v0.68 "Charakter": the chart is the one moment of this page, so the ring is drawn in quiet
        # ink – a second colour field next to the curve split the eye in two
        self.goal_ring.set_goal(latest, goal_of, theme.MUTED_HEX)
        bars = []
        for other in stats_store.platforms_with_numbers(self._db):
            value = stats_store.summary(other, self._db)[self.shown][0]
            if value is not None:
                bars.append((platforms.get(other).name, platforms.get(other).color, value))
        self.bars.set_rows(sorted(bars, key=lambda b: -b[2]))
        self.compare_card.title_label.setText(tr("Plattformen im Vergleich") + " · " + NAMES[self.shown])
        clear_list(self.rows)
        all_rows = stats_store.history(pid, self._db)
        for row in reversed(all_rows):
            self.rows.insertWidget(self.rows.count() - 1, self._row(row))
        if not all_rows:
            self.rows.insertWidget(0, label(tr("Noch keine Zahlen für {name}. Trage sie ein, wenn du sie in der "
                                               "App nachschaust – einmal pro Woche reicht.").format(name=plat.name),
                                            "dim", wrap=True))
            if pid == "youtube":                       # YouTube can fill itself (Integrationen)
                go = button(tr("YouTube-Zahlen automatisch holen …"), "ghostButton")
                go.clicked.connect(lambda: self.feature_requested.emit("integrations"))
                self.rows.insertWidget(1, go, alignment=Qt.AlignLeft)
        self.info_label.setText(tr("{n} Einträge").format(n=len(all_rows)))
        self.best_card.set_result(best_time.for_platform(self._db, pid))
        self.best_card.title_label.setText(tr("Beste Zeit zum Posten") + " · " + plat.name)
        if pid == "youtube" and youtube_public.due(self._db) and not youtube.active_channel(self._db)                 and self._job is None:
            handle = stats_store.profiles(self._db)["youtube"]["handle"]
            self._job = self._pool.submit(youtube_public.sync, handle, self._db)     # once a day, quietly
            self._poll.start()

    def _check_job(self):
        if self._job is None or not self._job.done():
            return
        self._poll.stop()
        job, self._job = self._job, None
        if job.exception() is None:
            self.refresh()

    def _row(self, row):
        w = QWidget()
        line = QHBoxLayout(w)
        line.setContentsMargins(4, 2, 4, 2)
        line.addWidget(label(f"{date.fromisoformat(row['day']):%d.%m.%Y}", "rowTitle"))
        line.addSpacing(10)
        bits = [f"{NAMES[k]} {number(row[k])}" for k in stats_store.VALUES if row[k] is not None]
        if row.get("note"):
            bits.append(row["note"])
        line.addWidget(label(" · ".join(bits), "rowMeta", wrap=True), 1)
        # v0.68: a quiet text button – one outlined pill per row made the list a column of buttons
        edit = button(tr("Bearbeiten"), "textButton", opens_window=True)
        edit.clicked.connect(lambda checked=False, r=row: self.edit_row(r))
        line.addWidget(edit)
        w.setContextMenuPolicy(Qt.CustomContextMenu)
        w.customContextMenuRequested.connect(lambda pos, r=row, ww=w: self.row_menu(r, ww.mapToGlobal(pos)))
        return w

    def edit_row(self, row):
        dialog = NumbersDialog(self.platform(), row, self)
        if dialog.exec() != FormDialog.Accepted:
            return
        pid, day, note, nums = dialog.values()
        if row and (row["platform"], row["day"]) != (pid, day):
            stats_store.delete(row["platform"], row["day"], self._db)   # moved to another day/platform
        stats_store.record(pid, day, note, self._db, **nums)
        self.set_platform(pid)

    def row_menu(self, row, pos):
        menu = QMenu(self)
        menu.addAction(tr("Bearbeiten"), lambda: self.edit_row(row))
        menu.addAction(tr("Löschen"), lambda: self.delete_row(row))
        menu.exec(pos)

    def delete_row(self, row, confirm=True):
        if confirm and QMessageBox.question(self, tr("Eintrag löschen"),
                                            tr("Die Zahlen vom {day} löschen?").format(
                                                day=f"{date.fromisoformat(row['day']):%d.%m.%Y}")) != QMessageBox.Yes:
            return
        stats_store.delete(row["platform"], row["day"], self._db)
        self.refresh()
