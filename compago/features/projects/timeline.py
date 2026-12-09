"""The plan of one project: bars for tasks, diamonds for milestones, a line for today,
thin connectors for dependencies. Painted with QPainter; double-click opens a task."""

from datetime import timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ...ui import theme
from compago.i18n import tr

ROW_H, HEAD_H, NAME_W = 34, 34, 210
MIN_DAY_PX = 4


class Timeline(QWidget):
    open_task = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plan, self.edges = None, []
        self.setToolTip(tr("Doppelklick auf eine Aufgabe: bearbeiten"))

    def set_plan(self, plan, edges=()):
        self.plan, self.edges = plan, list(edges)
        days = (plan["last"] - plan["first"]).days + 1
        self.setMinimumHeight(HEAD_H + ROW_H * max(len(plan["rows"]), 3) + 16)
        self.setMinimumWidth(NAME_W + int(days * MIN_DAY_PX) + 20)
        self.update()

    def _day_px(self):
        days = (self.plan["last"] - self.plan["first"]).days + 1
        return max(MIN_DAY_PX, (self.width() - NAME_W - 20) / days)

    def _x(self, day):
        return NAME_W + (day - self.plan["first"]).days * self._day_px()

    def bar_rect(self, index):
        r = self.plan["rows"][index]
        px = self._day_px()
        return QRectF(self._x(r["start"]), HEAD_H + index * ROW_H + 8,
                      max(px, (r["end"] - r["start"]).days * px + px), ROW_H - 16)

    def mouseDoubleClickEvent(self, event):
        if not self.plan:
            return
        index = int((event.position().y() - HEAD_H) // ROW_H)
        if 0 <= index < len(self.plan["rows"]) and self.plan["rows"][index]["kind"] == "task":
            self.open_task.emit(self.plan["rows"][index]["id"])

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if not self.plan or not self.plan["rows"]:
            p.setPen(QColor(theme.DIM_HEX))
            p.drawText(self.rect(), Qt.AlignCenter, tr("Noch nichts mit Datum. Gib Aufgaben ein Start- oder "
                                                    "Fälligkeitsdatum oder leg Meilensteine an."))
            return
        rows, px = self.plan["rows"], self._day_px()
        bottom = HEAD_H + ROW_H * len(rows)
        days = (self.plan["last"] - self.plan["first"]).days + 1
        every = 1 if px >= 44 else 7 if px >= 9 else 14 if px >= 5 else 28
        for i in range(0, days, every):
            x = NAME_W + i * px
            p.setPen(QPen(theme.ink(18), 1))
            p.drawLine(QPointF(x, HEAD_H - 4), QPointF(x, bottom))
            p.setPen(QColor(theme.MUTED_HEX))
            p.drawText(QPointF(x + 3, HEAD_H - 12), f"{self.plan['first'] + timedelta(days=i):%d.%m.}")
        metrics = QFontMetrics(p.font())
        accent, warn = QColor(theme.ACCENT_HEX), QColor("#E58A8A")
        for i, r in enumerate(rows):
            box = self.bar_rect(i)
            color = warn if r["late"] else accent
            color = QColor(color)
            if r["done"]:
                color.setAlpha(90)
            p.setPen(QColor(theme.MUTED_HEX if r["done"] else theme.TEXT_HEX))
            p.drawText(QRectF(4, HEAD_H + i * ROW_H, NAME_W - 16, ROW_H), Qt.AlignVCenter,
                       metrics.elidedText(("✓ " if r["done"] else "") + r["title"], Qt.ElideRight, NAME_W - 20))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            if r["kind"] == "task":
                p.drawRoundedRect(box, 7, 7)
            else:
                c = QPointF(box.left() + px / 2, box.center().y())
                s = 8
                if r["kind"] == "milestone":
                    p.drawPolygon(QPolygonF([c + QPointF(0, -s), c + QPointF(s, 0), c + QPointF(0, s), c + QPointF(-s, 0)]))
                else:
                    p.drawRect(QRectF(c.x() - 1.5, box.top() - 4, 3, box.height() + 8))
        index = {r["id"]: i for i, r in enumerate(rows) if r["kind"] == "task"}
        p.setPen(QPen(theme.ink(110), 1.2))
        p.setBrush(Qt.NoBrush)
        for item, needs in self.edges:
            if item in index and needs in index:
                a, b = self.bar_rect(index[needs]), self.bar_rect(index[item])
                start, end = QPointF(a.right(), a.center().y()), QPointF(b.left(), b.center().y())
                mid = start.x() + 8
                p.drawPolyline(QPolygonF([start, QPointF(mid, start.y()), QPointF(mid, end.y()), end]))
        x = self._x(self.plan["today"]) + px / 2
        p.setPen(QPen(theme.ink(150), 1, Qt.DashLine))
        p.drawLine(QPointF(x, HEAD_H - 6), QPointF(x, bottom))
        p.end()
