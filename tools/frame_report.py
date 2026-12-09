"""Frames per second on the REAL screen (temporary database only).

    .venv/Scripts/python.exe tools/frame_report.py

Opens Compago for about half a minute and measures, at the monitor's refresh rate:
  - Home scrolling   (the scroll bar moves a little on every frame)
  - page switching   (rail pages one after another)
  - window dragging  (the window moves a few pixels on every frame)
  - Home idle        (nothing happens: how often is the window repainted anyway?)
For each: frames actually painted per second, the median and the worst frame time,
and how long one full window paint takes (the upper limit for smooth frames).
Do not touch mouse or keyboard while it runs.
"""

import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="compago-fps-"))
os.environ["COMPAGO_DB"] = str(TMP / "fps.db")

from PySide6.QtCore import QEvent, QEventLoop, QObject, Qt, QTimer        # noqa: E402
from PySide6.QtWidgets import QScrollArea                                 # noqa: E402

from compago.features import FEATURES                                     # noqa: E402
from compago.storage import profile_store                                 # noqa: E402
from compago.ui.main_window import MainWindow                             # noqa: E402
from compago.ui.qt import application                                     # noqa: E402
from tools.load_data import fill                                          # noqa: E402


class PaintClock(QObject):
    """Notes the time of every paint of the backdrop (it is under everything, so every
    visible change of the window repaints at least part of it)."""

    def __init__(self, widget):
        super().__init__()
        self.times = []
        self.paint_ms = []
        widget.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Paint:
            self.times.append(time.perf_counter())
        return False

    def take(self):
        out, self.times = self.times, []
        return out


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def drive(seconds, hz, step):
    """Call step(i) once per monitor frame for `seconds`."""
    loop = QEventLoop()
    timer = QTimer()
    timer.setTimerType(Qt.PreciseTimer)
    timer.setInterval(max(1, int(1000 / hz)))
    count = [0]
    end = time.perf_counter() + seconds

    def tick():
        if time.perf_counter() >= end:
            timer.stop()
            loop.quit()
            return
        step(count[0])
        count[0] += 1
    timer.timeout.connect(tick)
    timer.start()
    loop.exec()


def report(name, times, seconds):
    # several paints inside one frame interval count once (one presented frame)
    frames, last = [], None
    for t in times:
        if last is None or t - last > 0.004:
            frames.append(t)
            last = t
    gaps = [(b - a) * 1000 for a, b in zip(frames, frames[1:])]
    fps = len(frames) / seconds
    median = statistics.median(gaps) if gaps else 0
    worst = max(gaps) if gaps else 0
    print(f"{name:28} {fps:6.1f} fps   frame median {median:5.1f} ms   worst {worst:6.1f} ms", flush=True)
    return fps


def main():
    app = application()
    db = TMP / "fps.db"
    profile_store.save_profile("Fps-Test", "Test", "Test", db)
    fill(db, "small", file_dir=TMP / "files")
    window = MainWindow(db_path=db)
    window._greeting_handled = True
    window.resize(1600, 960)
    window.show()
    window.raise_()
    hz = window.screen().refreshRate() or 60
    print(f"Monitor: {hz:.0f} Hz  ({window.screen().name()}, scale {window.devicePixelRatioF():.2f})")
    wait(3000)
    clock = PaintClock(window.backdrop)

    # one full window paint, the cost of every frame where everything changes
    costs = []
    for _ in range(15):
        start = time.perf_counter()
        window.repaint()
        costs.append((time.perf_counter() - start) * 1000)
    print(f"full window paint: median {statistics.median(costs):.1f} ms, worst {max(costs):.1f} ms "
          f"(budget per frame at {hz:.0f} Hz: {1000 / hz:.1f} ms)")
    clock.take()

    wait(500)
    clock.take()
    wait(4000)
    report("Home idle (4 s)", clock.take(), 4)

    bar = window.home.findChild(QScrollArea).verticalScrollBar()
    span = max(1, bar.maximum())
    per_frame = max(4, span // int(hz * 1.5))

    def scroll(i):
        cycle = (i * per_frame) % (2 * span)
        bar.setValue(cycle if cycle <= span else 2 * span - cycle)
    clock.take()
    drive(4, hz, scroll)
    report("Home scrolling (4 s)", clock.take(), 4)
    bar.setValue(0)

    pages = [f.id for f in FEATURES[:10]]
    for key in pages:                     # build every page once (first build is not measured)
        window.shell.show_view(key)
        wait(150)
    window.shell.show_view("home")
    wait(500)
    clock.take()
    switches = []

    def switch(i):
        if i % max(1, int(hz / 4)) == 0:  # 4 page changes per second
            start = time.perf_counter()
            window.shell.show_view(pages[(i // max(1, int(hz / 4))) % len(pages)])
            switches.append((time.perf_counter() - start) * 1000)
    drive(4, hz, switch)
    report("page switching (4 s)", clock.take(), 4)
    print(f"    show_view call: median {statistics.median(switches):.1f} ms, worst {max(switches):.1f} ms")
    window.shell.show_view("home")
    wait(500)

    origin = window.pos()

    def drag(i):
        dx = (i * 6) % 400
        window.move(origin.x() + (dx if dx <= 200 else 400 - dx), origin.y())
    clock.take()
    drive(4, hz, drag)
    report("window dragging (4 s)", clock.take(), 4)
    window.move(origin)
    window.close()
    app.processEvents()


if __name__ == "__main__":
    main()
