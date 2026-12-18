# Notes for Claude

- Every commit message in this repository ends with the trailer line
  `Co-Authored-By: Claude <noreply@anthropic.com>` (decided by the developer on 10.12.2026).
  Never rewrite or force-push existing history to add it.
- Each version bumps `compago/__init__.py`, adds a row on top of `docs/CHANGELOG.md` and the
  README status line, and gets the tag `vX.Y.Z-beta`.
- Update notes come in all seven app languages (decided by the developer on 13.12.2026): each
  version adds `docs/release-notes/vX.Y.Z.json` (de, en, es, fr, it, pt, tr). The update feeds
  carry them as `notes_i18n` (the app shows its own language); the GitHub release text is
  `python tools/release_notes.py body` (all seven, German first). `tests/test_release_notes.py`
  fails while the file of the current version is missing.
- Run the tests with a throwaway `APPDATA` (see README → Development).
- Charts: every chart, graph, sparkline or bar list uses `compago/ui/widgets/charts.py`
  (`LineChart`, `BarChart`, `RankBars`, `Sparkline`, `ChartHeader`, decided on 10.12.2026).
  Never paint chart axes, grids or series by hand in a page; extend charts.py instead.
  `tests/test_charts.py` checks that no page defines its own chart class.
- Release titles are always plain `Compago Creator vX.Y.Z Beta` (decided by the developer on
  18.12.2026). Release titles, update notes and the changelog never carry internal working names
  of a design pass (like "Ruhe", "Charakter", "Takt"); describe what changed for the user instead,
  e.g. "Verbesserte Optik" / "Improved visuals".
