"""v0.64.0: every chart uses the shared widgets of ui/widgets/charts.py (one style)."""

import ast
import os
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QImage

from compago.i18n import set_language
from compago.ui import appearance
from compago.ui.qt import application
from compago.ui.widgets import charts

app = application()
ROOT = Path(charts.__file__).resolve().parents[2]


def render(widget, w=600, h=260):
    widget.resize(w, h)
    image = QImage(widget.size(), QImage.Format_ARGB32)
    image.fill(QColor(0, 0, 0, 255))
    widget.render(image)
    return image


class ChartRulesTest(unittest.TestCase):
    def tearDown(self):
        set_language("de")
        appearance.apply(dict(appearance.DEFAULTS))

    def test_nice_scale(self):
        self.assertEqual(charts.nice_scale(0, 157_000), (0, 200_000, 50_000))
        self.assertEqual(charts.nice_scale(1800, 2700), (1750, 2750, 250))
        bottom, top, step = charts.nice_scale(5, 5)
        self.assertLess(bottom, top)

    def test_short_numbers(self):
        self.assertEqual(charts.short_number(160_000, 40_000), "160k")
        self.assertEqual([charts.short_number(v, 250) for v in (2000, 2250)], ["2,00k", "2,25k"])
        set_language("en")
        self.assertEqual(charts.short_number(1_250_000), "1.2M")
        self.assertEqual(charts.full_number(124_860), "124,860")
        set_language("de")
        self.assertEqual(charts.full_number(124_860), "124.860")

    def test_smooth_path_never_overshoots(self):
        pts = [QPointF(0, 100), QPointF(10, 0), QPointF(20, 0), QPointF(30, 100)]
        rect = charts.smooth_path(pts).boundingRect()
        self.assertGreaterEqual(rect.top(), -0.01)              # flat part stays flat (monotone)
        self.assertLessEqual(rect.bottom(), 100.01)
        self.assertTrue(charts.smooth_path([]).isEmpty())

    def test_palette_starts_with_the_accent_and_is_distinct(self):
        theme = appearance.apply({**appearance.DEFAULTS, "accent": "#E9C46A"})
        colors = charts.series_colors(5)
        self.assertEqual(colors[0].name().upper(), theme.ACCENT_HEX.upper())
        self.assertNotIn("#e9c46a", [c.name() for c in colors[1:]])      # the yellow is not doubled
        self.assertEqual(len({c.name() for c in colors}), 5)

    def test_date_labels(self):
        self.assertEqual(charts.date_label("2026-12-10", 30), "10.12.")
        self.assertEqual(charts.date_label("2026-12-10", 200), "Dez")
        self.assertEqual(charts.date_label("Woche 3", 0), "Woche 3")


class ChartWidgetsTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(dict(appearance.DEFAULTS))

    def days(self, n=30):
        first = date.today() - timedelta(days=n - 1)
        return [((first + timedelta(days=i)).isoformat(), 1000 + i * 37 + (i % 5) * 20) for i in range(n)]

    def test_line_chart_paints_series_and_ghost(self):
        chart = charts.LineChart()
        chart.set_series([("A", self.days()), ("B", [(d, v / 2) for d, v in self.days()])],
                         ghost=self.days(), ghost_label="vorher")
        image = render(chart)
        lit = sum(1 for x in range(0, image.width(), 3) for y in range(0, image.height(), 3)
                  if QColor(image.pixel(x, y)).lightness() > 60)
        self.assertGreater(lit, 40)
        self.assertEqual(chart.progress, 1.0)                   # hidden: no animation pending

    def test_empty_and_single_point(self):
        chart = charts.LineChart(empty="leer")
        chart.set_series([])
        render(chart)
        chart.single_hint = "erst einer"
        chart.set_series([("A", [("2026-12-10", 5)])])
        render(chart)

    def test_bar_chart_highlights_today(self):
        bars = charts.BarChart()
        bars.set_bars(self.days(7))
        image = render(bars)
        accent = QColor(appearance.apply(dict(appearance.DEFAULTS)).ACCENT_HEX)
        found = any(QColor(image.pixel(x, y)) == accent for x in range(image.width() // 2, image.width())
                    for y in range(0, image.height(), 2))
        self.assertTrue(found)

    def test_rank_bars_and_sparkline(self):
        rank = charts.RankBars()
        rank.set_items([("YouTube", 2600), ("TikTok", 2200, "#74A9F2")])
        render(rank, 400, 80)
        spark = charts.Sparkline(maximum=100, window=120)
        spark.set_values([10, 50, 30, 80])
        render(spark, 200, 40)

    def test_header_change_line(self):
        head = charts.ChartHeader("Umsatz")
        head.set_value(124_860, 5_030, "vs. September")
        self.assertEqual(head.figure.text(), "124.860")
        self.assertTrue(head.change.text().startswith("↗ +5.030"))
        self.assertEqual(head.change.property("trend"), "up")
        head.set_value(100, -3)
        self.assertEqual(head.change.property("trend"), "down")
        head.set_value(None)
        self.assertTrue(head.change.isHidden())

    def test_monocraft_axis_font_on_the_grid(self):
        appearance.apply({**appearance.DEFAULTS, "font": "Monocraft"})
        chart = charts.LineChart()
        self.assertEqual(charts.axis_font(chart).pixelSize() % 9, 0)


class OneStyleEverywhereTest(unittest.TestCase):
    """No page paints its own chart axes any more: charts come from charts.py (rule in CLAUDE.md)."""

    def test_no_private_chart_painting(self):
        offenders = []
        for path in (ROOT / "compago").rglob("*.py"):
            if path.name == "charts.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef) and any(
                        k in node.name for k in ("Chart", "Sparkline", "Bars", "Graph")) and not node.name.endswith("Card"):
                    bases = {getattr(b, "id", getattr(b, "attr", "")) for b in node.bases}
                    if not bases & {"LineChart", "BarChart", "RankBars", "Sparkline", "QWidget"} - {"QWidget"} \
                            and node.name != "Chart":
                        offenders.append(f"{path.name}:{node.name}")
        self.assertEqual(offenders, [])

    def test_chart_router(self):
        from compago.ui.widgets.chart import Chart
        chart = Chart()
        chart.set_data([[("2026-12-01", 3), ("2026-12-02", 5)]], ["Einträge"], "bar")
        self.assertIs(chart.stack.currentWidget(), chart.bars)
        chart.set_data([[("2026-12-01", 3), ("2026-12-02", 5)]], ["Aufrufe"])
        self.assertIs(chart.stack.currentWidget(), chart.line)


if __name__ == "__main__":
    unittest.main()
