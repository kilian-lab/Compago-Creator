"""Where does the window stall? Measures the real event loop (temporary database only).

    .venv/Scripts/python.exe tools/lag_report.py [profile]

A 4 ms heartbeat runs in the main thread; every gap above 33 ms (= two missed 60 Hz frames)
is a stall. With "profile" a profiler shows which functions take the time instead.
"""

import cProfile
import os
import pstats
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="compago-lag-"))
os.environ["COMPAGO_DB"] = str(TMP / "lag.db")

from PySide6.QtCore import QEventLoop, Qt, QTimer                         # noqa: E402
from PySide6.QtWidgets import QScrollArea                                 # noqa: E402

from compago.features import FEATURES                                     # noqa: E402
from compago.storage import profile_store                                 # noqa: E402
from compago.ui import glass                                              # noqa: E402
from compago.ui.main_window import MainWindow                             # noqa: E402
from compago.ui.qt import application                                     # noqa: E402
from tools.load_data import fill                                          # noqa: E402

LIMIT = 0.033


class Watcher:
    def __init__(self):
        self.beat, self.gaps, self.glass = time.perf_counter(), [], 0
        self.timer = QTimer()
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(4)
        self.timer.timeout.connect(self._beat)
        self.timer.start()

    def _beat(self):
        now = time.perf_counter()
        if now - self.beat > LIMIT:
            self.gaps.append(now - self.beat)
        self.beat = now

    def take(self):
        self._beat()
        out, self.gaps, self.glass = (self.gaps, self.glass), [], 0
        return out


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main():
    application()
    db = TMP / "lag.db"
    profile_store.save_profile("Lag-Test", "Test", "Test", db)
    fill(db, "small", file_dir=TMP / "files")
    window = MainWindow(db_path=db)
    window._greeting_handled = True
    window.resize(1920, 1080)
    window.show()
    watch = Watcher()
    original = glass.paint_glass

    def counted(*args, **kwargs):
        watch.glass += 1
        return original(*args, **kwargs)
    glass.paint_glass = counted
    wait(5000)
    watch.take()

    def step(name, seconds, action=None):
        cpu, start, first = time.process_time(), time.perf_counter(), 0
        if action:
            action()
            first = time.perf_counter() - start
        wait(int(seconds * 1000))
        wall = time.perf_counter() - start
        gaps, count = watch.take()
        print(f"{name:34} stalls {len(gaps):3}  worst {max(gaps or [0]) * 1000:5.0f} ms  "
              f"stalled {sum(gaps) / wall * 100:4.1f} %  cpu {(time.process_time() - cpu) / wall * 100:5.1f} %  "
              f"glass/s {count / wall:5.1f}" + (f"  call {first * 1000:4.0f} ms" if first else ""), flush=True)

    if "profile" in sys.argv:
        for title, run in (("HOME IDLE", lambda: wait(10000)),
                           ("OPEN ALL PAGES", lambda: [(window.shell.show_view(f.id), wait(400)) for f in FEATURES])):
            prof = cProfile.Profile()
            prof.enable()
            run()
            prof.disable()
            print("=====", title, flush=True)
            pstats.Stats(prof).strip_dirs().sort_stats("tottime").print_stats(26)
        window.close()
        return
    step("Home, nothing happening (12 s)", 12)
    for f in FEATURES:
        step(f"open {f.title}", 0.8, lambda k=f.id: window.shell.show_view(k))
    for f in FEATURES[:8]:
        step(f"again {f.title}", 0.4, lambda k=f.id: window.shell.show_view(k))
    step("Home again", 1.0, lambda: window.shell.show_view("home"))
    bar = window.home.findChild(QScrollArea).verticalScrollBar()
    start = time.perf_counter()
    for i in range(60):
        bar.setValue(int(bar.maximum() * (i % 20) / 19))
        wait(0)
        window.repaint()
    print(f"scrolling Home: {(time.perf_counter() - start) / 60 * 1000:.1f} ms per step (full repaint)")
    window.close()


if __name__ == "__main__":
    main()
