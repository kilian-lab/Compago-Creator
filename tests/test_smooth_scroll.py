"""Phase 37: smooth scrolling everywhere (ui/smooth_scroll.py, wired through ui/live.py)."""

import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt                      # noqa: E402
from PySide6.QtGui import QWheelEvent                               # noqa: E402
from PySide6.QtWidgets import (QGraphicsView, QListWidget, QPlainTextEdit, QScrollArea,  # noqa: E402
                               QVBoxLayout, QWidget)

from compago.ui import appearance, live, motion, smooth_scroll      # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


def wheel(widget, notches=-1, modifiers=Qt.NoModifier):
    vp = widget.viewport()
    ev = QWheelEvent(QPointF(20, 20), QPointF(vp.mapToGlobal(QPoint(20, 20))), QPoint(), QPoint(0, 120 * notches),
                     Qt.NoButton, modifiers, Qt.NoScrollPhase, False)
    app.sendEvent(vp, ev)


def run(seconds=0.6, limit=5.0):
    """Process events for at least `seconds`, then until every glide has finished.
    v0.54.3: a fixed 0.6 s was flaky – on a busy machine (first font/style load) only one
    frame got through and the bar stood at 8 px instead of 100. Wait on the result instead."""
    start = time.perf_counter()
    while True:
        app.processEvents()
        elapsed = time.perf_counter() - start
        if elapsed >= limit or (elapsed >= seconds and not motion.busy()):
            break
        time.sleep(0.004)


def tall_area():
    area = QScrollArea()
    inner = QWidget()
    inner.setFixedHeight(3000)
    area.setWidget(inner)
    area.resize(300, 300)
    area.show()
    live.attach_all(area)
    return area


class SmoothScrollTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_a_wheel_step_glides_instead_of_jumping(self):
        area = tall_area()
        bar = area.verticalScrollBar()
        values = []
        bar.valueChanged.connect(values.append)
        wheel(area)
        self.assertEqual(bar.value(), 0)                       # nothing jumped yet
        run()
        self.assertEqual(bar.value(), smooth_scroll.STEP_PX)
        self.assertGreater(len(set(values)), 5)                # many small steps on the way
        area.close()

    def test_quick_steps_add_up_and_stop_at_the_end(self):
        area = tall_area()
        bar = area.verticalScrollBar()
        for _ in range(3):
            wheel(area)
        run()
        self.assertEqual(bar.value(), 3 * smooth_scroll.STEP_PX)
        for _ in range(60):
            wheel(area)
        run(1.2)
        self.assertEqual(bar.value(), 3 * smooth_scroll.STEP_PX + smooth_scroll.MAX_AHEAD_PX)  # never runs away
        for _ in range(20):
            wheel(area)
        run(1.2)
        self.assertEqual(bar.value(), bar.maximum())
        wheel(area, notches=2)                                  # and back up
        run()
        self.assertEqual(bar.value(), bar.maximum() - 2 * smooth_scroll.STEP_PX)
        area.close()

    def test_dragging_the_bar_wins_over_a_glide(self):
        area = tall_area()
        bar = area.verticalScrollBar()
        wheel(area, notches=-5)
        app.processEvents()
        bar.setValue(1000)                                      # e.g. the user drags the bar
        run()
        self.assertEqual(bar.value(), 1000)
        area.close()

    def test_reduced_motion_and_ctrl_stay_native(self):
        appearance.apply({"reduced_motion": True})
        area = tall_area()
        wheel(area)
        self.assertGreater(area.verticalScrollBar().value(), 0)   # Qt jumped at once
        area.close()
        appearance.apply(appearance.DEFAULTS)
        area = tall_area()
        self.assertFalse(smooth_scroll.wheel(area, QWheelEvent(
            QPointF(1, 1), QPointF(1, 1), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.ControlModifier,
            Qt.NoScrollPhase, False)))
        area.close()

    def test_lists_scroll_by_pixel_and_special_views_stay_native(self):
        host = QWidget()
        lay = QVBoxLayout(host)
        items = QListWidget()
        items.addItems([f"Zeile {i}" for i in range(200)])
        lay.addWidget(items)
        lay.addWidget(QPlainTextEdit("x\n" * 300))
        lay.addWidget(QGraphicsView())
        host.resize(300, 600)
        host.show()
        live.attach_all(host)
        self.assertTrue(items.__dict__["_smooth"])
        self.assertEqual(items.verticalScrollMode(), QListWidget.ScrollPerPixel)
        self.assertFalse(host.findChild(QPlainTextEdit).__dict__["_smooth"])
        self.assertFalse(host.findChild(QGraphicsView).__dict__["_smooth"])
        wheel(items)
        run()
        self.assertEqual(items.verticalScrollBar().value(), smooth_scroll.STEP_PX)
        host.close()

    def test_nothing_to_scroll_leaves_the_wheel_to_qt(self):
        # False = Qt handles it, and a real (spontaneous) wheel event then goes on to the
        # page around the list. Synthetic test events are not passed on by Qt, so this checks
        # the decision only.
        inner = QListWidget()
        inner.addItems(["a", "b"])
        inner.resize(280, 200)
        inner.show()
        live.attach_all(inner)
        ev = QWheelEvent(QPointF(1, 1), QPointF(1, 1), QPoint(), QPoint(0, -120), Qt.NoButton, Qt.NoModifier,
                         Qt.NoScrollPhase, False)
        self.assertFalse(smooth_scroll.wheel(inner, ev))
        area = tall_area()
        area.verticalScrollBar().setValue(area.verticalScrollBar().maximum())
        self.assertFalse(smooth_scroll.wheel(area, ev))           # already at the end
        area.close()
        inner.close()

if __name__ == "__main__":
    unittest.main()
