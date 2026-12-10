"""The general chart of the pages Zeit, Projekte, Verlauf, YouTube-Studio and the Home activity
widget: one or two series as lines or bars.

Since v0.64.0 it only routes to the shared chart widgets in charts.py, so every chart of Compago
looks the same (thin smooth lines, quiet grid, the accent on what matters).
"""

from PySide6.QtWidgets import QStackedLayout, QWidget

from .charts import BarChart, LineChart, series_colors
from compago.i18n import tr

SERIES_COLORS = series_colors(2)          # kept for older callers


class Chart(QWidget):
    """set_data(series, names, kind): series = [[(x, y), …], …], kind 'line' or 'bar'."""

    def __init__(self):
        super().__init__()
        self.series, self.kind, self.names = [], "line", []
        empty = tr("Keine Zahlen für das Diagramm")
        self.line = LineChart(empty=empty, min_height=0)
        self.bars = BarChart(empty=empty, min_height=0)
        self.stack = QStackedLayout(self)
        self.stack.setContentsMargins(0, 0, 0, 0)
        self.stack.addWidget(self.line)
        self.stack.addWidget(self.bars)
        self.setMinimumHeight(240)

    def set_data(self, series, names, kind="line"):
        self.series, self.names, self.kind = series, names, kind
        named = [(names[i] if i < len(names) else "", s) for i, s in enumerate(series)]
        if kind == "bar":
            self.bars.set_groups([s for _, s in named], [n for n, _ in named])
            self.stack.setCurrentWidget(self.bars)
        else:
            self.line.set_series(named)
            self.stack.setCurrentWidget(self.line)


__all__ = ["Chart", "SERIES_COLORS"]
