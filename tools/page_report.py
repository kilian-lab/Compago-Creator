"""How fast do the pages open, and does the window stall afterwards? (temporary database only)

    .venv/Scripts/python.exe tools/page_report.py [small|full] [page,page,…]

v0.67.11: written for "die App ruckelt beim Öffnen vom Kalender". Fills a temporary database
with realistic test data (tools/load_data.py), then opens every page from Home:
  idle       – v0.67.15: building the page ahead while nobody touches the app (ms; a short
               hitch at a moment without input, "-" for pages that are not built ahead)
  first      – the first open: showing the page and its first picture (ms)
  stalled    – how long the window did not respond in the 0.7 s after that (ms, incl. first)
  again      – opening it again later (median of 3, ms)
  worst      – the longest stall after opening it again (ms)
  repaint    – one full repaint of the page (ms)
  drift      – one drift step of the backdrop on this page (ms) and what the backdrop
               decided: drifts / slower / still
A 4 ms heartbeat in the main thread notices every gap above 33 ms (two missed 60 Hz frames).
"""

import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="compago-pages-"))
os.environ["COMPAGO_DB"] = str(TMP / "pages.db")

from PySide6.QtCore import QEventLoop, Qt, QTimer                         # noqa: E402

from compago import __version__                                           # noqa: E402
from compago.storage import profile_store                                 # noqa: E402
from compago.ui.main_window import MainWindow                             # noqa: E402
from compago.ui.qt import application                                     # noqa: E402
from tools.load_data import fill                                          # noqa: E402

PAGES = ["calendar", "projects", "tasks", "planner", "analytics", "ideas", "focus", "time", "home"]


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
        if now - self.beat > 0.033:
            self.gaps.append(now - self.beat)
        self.beat = now

    def take(self):
        self._beat()
        gaps, self.gaps = self.gaps, []
        return gaps


def main():
    size = next((a for a in sys.argv[1:] if a in ("small", "full")), "full")
    pages = next((a.split(",") for a in sys.argv[1:] if a not in ("small", "full")), PAGES)
    application()
    db = TMP / "pages.db"
    profile_store.save_profile("Seiten-Test", "Test", "Test", db)
    fill(db, size, file_dir=TMP / "files")
    window = MainWindow(db_path=db)
    window._greeting_handled = True
    window.resize(1600, 1000)
    window.show()
    wait(3000)
    shell, backdrop, beat = window.shell, window.backdrop, Heartbeat()
    # v0.67.15: the sidebar pages are built ahead while idle – wait for that, as a user would
    # (otherwise a page built ahead in the middle of a measurement counts as its stall)
    for _ in range(120):
        if not hasattr(shell, "prewarm_done") or shell.prewarm_done():
            break
        wait(250)
    idle = getattr(shell, "prewarm_costs", {})
    print(f"Compago v{__version__}, data '{size}', window 1600 x 1000, "
          f"scale {window.devicePixelRatioF():g}", flush=True)
    print(f"{'page':12} {'idle':>6} {'first':>6} {'stalled':>8} {'again':>6} {'worst':>6} {'repaint':>8} {'drift':>6}  verdict")
    for key in pages:
        shell.show_view("home")
        wait(900)
        beat.take()
        start = time.perf_counter()
        shell.show_view(key)
        window.repaint()
        first = (time.perf_counter() - start) * 1000
        wait(700)
        stalled = sum(beat.take()) * 1000
        wait(1500)                                     # the backdrop measures a few drift steps
        costs = list(getattr(backdrop, "_costs", []))
        verdict = backdrop.drift_verdict() if hasattr(backdrop, "drift_verdict") else "-"
        verdict = {None: "drifts", "still": "still"}.get(verdict, verdict if verdict == "-" else "slower")
        page = shell.views.currentWidget()
        paints = []
        for _ in range(5):
            t = time.perf_counter()
            page.repaint()
            paints.append(time.perf_counter() - t)
        steps = []
        for _ in range(3):                             # a drift step by hand: new scene, full repaint
            backdrop._frame += 1
            t = time.perf_counter()
            backdrop.repaint()
            steps.append(time.perf_counter() - t)
        again, worst = [], 0.0
        for _ in range(3):
            shell.show_view("home")
            wait(900)
            beat.take()
            t = time.perf_counter()
            shell.show_view(key)
            window.repaint()
            again.append(time.perf_counter() - t)
            wait(700)
            worst = max([worst] + beat.take())
        drift = statistics.median(steps) * 1000 if not costs else statistics.median(costs)
        built_ahead = f"{idle[key]:6.0f}" if key in idle else f"{'-':>6}"
        print(f"{key:12} {built_ahead} {first:6.0f} {stalled:8.0f} {statistics.median(again) * 1000:6.0f} {worst * 1000:6.0f} "
              f"{statistics.median(paints) * 1000:8.1f} {drift:6.1f}  {verdict}", flush=True)
    window.close()


if __name__ == "__main__":
    main()
