# Bugs

Open bugs first. Each entry: what happens, where, and the status.

## Open

_None known (audit 2026-11-29: 85/85 tests pass, the app starts)._

## Notes for tests

- 2026-11-29: once, a full test run stopped halfway without an error message while a
  stopped earlier run might still have been using the CPU. Five later runs were all
  green. Watch for it.

- `QTest.keyClicks` with umlauts (e.g. "löten") ends the offscreen test process without
  an error. Tests type ASCII; the app itself handles umlauts fine (tested by hand via
  the store functions).

## Fixed

- **Rail icons overlapped** in small windows once there were ~20 features. The rail now
  scrolls (Phase 20).

- **Graph: nodes stuck together and flew to the edge** (found while taking the Phase 11
  screenshot). Nodes added in a later rebuild got the same random start position as
  earlier ones, and identical positions pushed both nodes the same way. Fixed in
  `core/graph.py` (a start position per node, plus opposite pushes).

- **Crash at the end of the full test run** (Qt objects destroyed in random order at
  Python exit). Fixed earlier with `compago/ui/qt.py`, which closes all windows first.
