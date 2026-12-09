"""Phase 60: "Beste Zeit zum Posten" – weekday × time slot as a heatmap, learned from the
creator's own posts (core/best_time.py). Darker = more views than a normal post."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from ...core import best_time
from ...core.calendar import WEEKDAYS
from ...core.dates import WEEKDAYS_SHORT
from ...i18n import tr
from ...ui import motion, theme
from ...ui.widgets.common import Card, label

SLOT_NAMES = [f"{a}–{b}" for a, b in best_time.SLOTS]


def percent(lift):
    return f"{'+' if lift >= 0 else '–'}{abs(round(lift * 100))} %"


def headline(result):
    """One sentence for the card (and the planner)."""
    best = result.get("best")
    if not best:
        return tr("Noch zu wenig Zahlen: {n} von {min} Beiträgen. Mit dem YouTube-API-Schlüssel kommen deine "
                  "Videos von selbst; für andere Plattformen bei veröffentlichten Beiträgen im Planer die "
                  "Aufrufe eintragen.", n=result.get("samples", 0), min=best_time.MIN_SAMPLES)
    day = WEEKDAYS[best["day"]]
    if best["hour"] is not None:
        when = tr("{day}, gegen {hour}:00 Uhr", day=day, hour=best["hour"])
    else:
        when = day
    return tr("{when} – {lift} Aufrufe gegenüber deinem Durchschnitt (aus {n} Beiträgen).",
              when=when, lift=percent(best["lift"]), n=best["count"])


class Heatmap(QWidget):
    LEFT, TOP = 52, 22

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result, self.progress = None, 1.0
        self.setMinimumHeight(190)
        self.setMouseTracking(True)

    def set_result(self, result):
        changed = result != self.result
        self.result = result
        if changed:
            motion.animate(self, "fade", 0.0, 1.0, 700, self._step)
        self.update()

    def _step(self, value):
        self.progress = value
        self.update()

    def _cell(self, day, slot):
        w = (self.width() - self.LEFT - 4) / 7
        h = (self.height() - self.TOP - 4) / len(best_time.SLOTS)
        return QRectF(self.LEFT + day * w + 2, self.TOP + slot * h + 2, w - 4, h - 4)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        cells = (self.result or {}).get("cells") or [[(None, 0)] * len(best_time.SLOTS) for _ in range(7)]
        means = [m for row in cells for m, c in row if m is not None]
        low, high = (min(means), max(means)) if means else (0, 1)
        accent = QColor(theme.ACCENT_HEX)
        best = (self.result or {}).get("best")
        p.setPen(QColor(theme.MUTED_HEX))
        for d in range(7):
            r = self._cell(d, 0)
            p.drawText(QRectF(r.left(), 0, r.width(), self.TOP - 4), Qt.AlignCenter, WEEKDAYS_SHORT[d])
        for k, name in enumerate(SLOT_NAMES):
            r = self._cell(0, k)
            p.drawText(QRectF(0, r.top(), self.LEFT - 8, r.height()), Qt.AlignVCenter | Qt.AlignRight, name)
        for d in range(7):
            late = d / 14                                       # the columns light up one after the other
            show = min(1.0, max(0.0, (self.progress - late) / 0.5))
            for k in range(len(best_time.SLOTS)):
                m, c = cells[d][k]
                r = self._cell(d, k)
                p.setPen(Qt.NoPen)
                if m is None:
                    p.setBrush(QColor(theme.ink(12)))
                else:
                    share = (m - low) / (high - low) if high > low else 0.6
                    color = QColor(accent)
                    color.setAlpha(int((50 + 200 * share) * show))
                    p.setBrush(color)
                p.drawRoundedRect(r, 6, 6)
                if best and not best["combined"] and (d, k) == (best["day"], best["slot"]):
                    p.setPen(QPen(QColor(theme.TEXT_HEX), 2))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 6, 6)
        p.end()

    def mouseMoveEvent(self, event):
        if not self.result:
            return
        pos = QPointF(event.position())
        for d in range(7):
            for k in range(len(best_time.SLOTS)):
                if self._cell(d, k).contains(pos):
                    m, c = self.result["cells"][d][k]
                    text = f"{WEEKDAYS[d]} {SLOT_NAMES[k]}: " + (
                        tr("{n} Beiträge · {score}× so viele Aufrufe wie ein normaler Beitrag", n=c, score=f"{m:.2f}".replace(".", ","))
                        if m is not None else tr("noch nichts gepostet"))
                    QToolTip.showText(event.globalPosition().toPoint(), text, self)
                    return
        QToolTip.hideText()


class BestTimeCard(Card):
    def __init__(self, parent=None):
        super().__init__(tr("Beste Zeit zum Posten"), parent)
        self.text = label("", "bodyText", wrap=True)
        self.heatmap = Heatmap()
        self.hint = label(tr("Dunkler = mehr Aufrufe als ein normaler Beitrag. Jeder Beitrag wird mit seinen Nachbarn "
                             "verglichen, so zählen alte und neue Videos fair."), "dim", wrap=True)
        self.hint.hide()                                        # the card is short: the hint is the tooltip
        self.text.setToolTip(self.hint.text())
        self.title_label.setToolTip(self.hint.text())
        self.body.addWidget(self.text)
        self.body.addWidget(self.heatmap, 1)
        self.result = None

    def set_result(self, result):
        self.result = result
        self.text.setText(headline(result))
        self.heatmap.set_result(result)
