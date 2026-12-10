# Notes for Claude

- Every commit message in this repository ends with the trailer line
  `Co-Authored-By: Claude <noreply@anthropic.com>` (decided by the developer on 10.12.2026).
  Never rewrite or force-push existing history to add it.
- Each version bumps `compago/__init__.py`, adds a row on top of `docs/CHANGELOG.md` and the
  README status line, and gets the tag `vX.Y.Z-beta`.
- Run the tests with a throwaway `APPDATA` (see README → Development).
- Charts: every chart, graph, sparkline or bar list uses `compago/ui/widgets/charts.py`
  (`LineChart`, `BarChart`, `RankBars`, `Sparkline`, `ChartHeader`, decided on 10.12.2026).
  Never paint chart axes, grids or series by hand in a page; extend charts.py instead.
  `tests/test_charts.py` checks that no page defines its own chart class.
