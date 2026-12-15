"""Page changes under pressure: fast switching, and coming back to a page after a while.

    .venv/Scripts/python.exe tools/switch_report.py [small|full]

v0.67.16, written for "ekliger Motion-Delay, wenn man schnell Seiten wechselt oder lange nicht
auf der Seite war". Fills a temporary database (tools/load_data.py) and measures:
  sync   – the click itself: everything show_view does before the glide can draw (ms), split into
           refresh (rebuilding lists), cover (drawing the page into the glide picture) and rest
  frame1 – from the click until the glide's first frame is on screen (ms)
  gap    – the longest moment the window did not respond during the glide (ms)
Scenario "stale" pretends two minutes went by (the clock the pages compare with moves on).
Scenario "fast" clicks through the sidebar every 120 ms, like a user looking for something.
"""

import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="compago-switch-"))
os.environ["COMPAGO_DB"] = str(TMP / "switch.db")

from PySide6.QtCore import QEventLoop, Qt, QTimer                         # noqa: E402

from compago import __version__                                           # noqa: E402
from compago.storage import profile_store                                 # noqa: E402
from compago.ui import motion, shell as shell_module                      # noqa: E402
from compago.ui.main_window import MainWindow                             # noqa: E402
from compago.ui.qt import application                                     # noqa: E402
from tools.load_data import fill                                          # noqa: E402

PAGES = ["calendar", "projects", "tasks", "planner", "analytics", "ideas", "focus", "time",
         "notifications", "history", "files", "settings", "home"]


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Heartbeat:
    def __init__(self):
        self.beat, self.gaps = time.perf_counter(), []
        self.timer = QTimer()
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(4)
        self.timer.timeout.connect(self._beat)
        self.timer.start()

    def _beat(self):
        now = time.perf_counter()
        self.gaps.append(now - self.beat)
        self.beat = now

    def take(self):
        self._beat()
        gaps, self.gaps = self.gaps, []
        return max(gaps) * 1000 if gaps else 0.0


class Probe:
    """Times the parts of AppShell.show_view and the glide's first frame."""

    def __init__(self, shell):
        self.parts, self.first_frame, self.clicked = {}, None, None
        for name in ("refresh",):
            pass
        original_show = shell.show_view

        def show_view(key):
            self.parts, self.first_frame = {}, None
            self.clicked = time.perf_counter()
            original_show(key)
            self.parts["sync"] = (time.perf_counter() - self.clicked) * 1000
        shell.show_view = show_view
        cover = motion._Cover
        probe = self
        original_init, original_paint = cover.__init__, cover.paintEvent

        def init(self_, *a, **k):
            t = time.perf_counter()
            original_init(self_, *a, **k)
            probe.parts["cover"] = probe.parts.get("cover", 0) + (time.perf_counter() - t) * 1000

        def paint(self_, event):
            original_paint(self_, event)
            if probe.first_frame is None and probe.clicked is not None:
                probe.first_frame = (time.perf_counter() - probe.clicked) * 1000
        cover.__init__, cover.paintEvent = init, paint
        self._wrap_refresh(shell)

    def _wrap_refresh(self, shell):
        probe = self
        created = shell._create_page

        def wrap(page):
            if getattr(page, "_probe", False) or not hasattr(page, "refresh"):
                return
            page._probe = True
            original = page.refresh

            def refresh(*a, **k):
                t = time.perf_counter()
                result = original(*a, **k)
                probe.parts["refresh"] = probe.parts.get("refresh", 0) + (time.perf_counter() - t) * 1000
                return result
            page.refresh = refresh

        def create(key):
            page = created(key)
            wrap(page)
            return page
        shell._create_page = create
        for key in list(dict.keys(shell.pages)):
            wrap(dict.get(shell.pages, key))
        original_overview = shell.home.refresh_overview

        def overview(*a, **k):
            t = time.perf_counter()
            result = original_overview(*a, **k)
            probe.parts["refresh"] = probe.parts.get("refresh", 0) + (time.perf_counter() - t) * 1000
            return result
        shell.home.refresh_overview = overview


def row(label, probe, gap):
    p = probe.parts
    sync, refresh, cover = p.get("sync", 0), p.get("refresh", 0), p.get("cover", 0)
    frame1 = probe.first_frame if probe.first_frame is not None else float("nan")
    print(f"{label:14} {sync:6.0f} {refresh:8.0f} {cover:6.0f} {sync - refresh - cover:5.0f} {frame1:7.0f} {gap:5.0f}",
          flush=True)
    return sync, frame1, gap


def main():
    size = next((a for a in sys.argv[1:] if a in ("small", "full")), "full")
    application()
    db = TMP / "switch.db"
    profile_store.save_profile("Wechsel-Test", "Test", "Test", db)
    fill(db, size, file_dir=TMP / "files")
    window = MainWindow(db_path=db)
    window._greeting_handled = True
    window.resize(1600, 1000)
    window.show()
    wait(3000)
    shell = window.shell
    for _ in range(120):
        if not hasattr(shell, "prewarm_done") or shell.prewarm_done():
            break
        wait(250)
    pages = [k for k in PAGES if k in shell.pages or k == "home"]
    probe, beat = Probe(shell), Heartbeat()
    print(f"Compago v{__version__}, data '{size}', window 1600 x 1000", flush=True)
    head = f"{'page':14} {'sync':>6} {'refresh':>8} {'cover':>6} {'rest':>5} {'frame1':>7} {'gap':>5}"

    summary = {}
    for scenario in ("again", "stale"):
        print(f"\n-- {scenario}: open from Home " + ("(seen 1 s ago)" if scenario == "again"
                                                     else "(two minutes later)"))
        print(head)
        results = []
        for key in pages:
            origin = "tasks" if key == "home" else "home"
            shell.show_view(key)                       # seen once …
            wait(800)
            shell.show_view(origin)
            wait(900)
            if scenario == "stale":                    # … and two minutes go by
                real = shell_module.time.time
                shell_module.time.time = lambda real=real: real() + 120
            beat.take()
            shell.show_view(key)
            wait(700)
            if scenario == "stale":
                shell_module.time.time = real
            results.append(row(key, probe, beat.take()))
        summary[scenario] = results

    print("\n-- written: a task is added on Home, the user reads for 4 s, then opens a page")
    print(head)
    from compago.storage import task_store
    results = []
    for key in ("tasks", "projects", "history", "calendar"):
        shell.show_view("home")
        wait(900)
        task_store.add_task(f"Neu {key}", db)
        wait(4000)
        beat.take()
        shell.show_view(key)
        wait(700)
        results.append(row(key, probe, beat.take()))
    summary["written"] = results
    shell.show_view("home")
    wait(4000)                                         # quiet again before the fast round
    fresh = getattr(shell, "freshen_costs", None)
    if fresh:
        print("   rebuilt while idle (ms): " + ", ".join(f"{k} {v:.0f}" for k, v in fresh.items()))

    print("\n-- fast: through the sidebar every 120 ms (3 rounds)")
    print(head)
    results = []
    shell.show_view("home")
    wait(900)
    for _ in range(3):
        for key in pages:
            beat.take()
            shell.show_view(key)
            wait(120)
            results.append(row(key, probe, beat.take()))
    summary["fast"] = results

    print("\n-- summary (median / worst)")
    for name, results in summary.items():
        syncs = [r[0] for r in results]
        frames = [r[1] for r in results if r[1] == r[1]]
        gaps = [r[2] for r in results]
        print(f"{name:6} sync {statistics.median(syncs):5.0f} / {max(syncs):5.0f}   "
              f"frame1 {statistics.median(frames) if frames else float('nan'):5.0f} / {max(frames) if frames else float('nan'):5.0f}   "
              f"gap {statistics.median(gaps):5.0f} / {max(gaps):5.0f}")
    window.close()


if __name__ == "__main__":
    main()
