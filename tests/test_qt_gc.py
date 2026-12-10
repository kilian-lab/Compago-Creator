"""v0.65: Python's cycle collector runs on the GUI thread only (a widget freed by a worker
thread's collection crashed the Linux test run in GitHub Actions)."""

import gc
import os
import unittest
import weakref

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.ui import qt                                           # noqa: E402

app = qt.application()


class Cycle:
    pass


class MainThreadCollectorTest(unittest.TestCase):
    def test_automatic_collection_is_off_and_the_timer_collects(self):
        self.assertFalse(gc.isenabled())
        self.assertTrue(qt._gc_timer.isActive())
        a, b = Cycle(), Cycle()
        a.other, b.other = b, a
        gone = weakref.ref(a)
        del a, b
        junk = [Cycle() for _ in range(gc.get_threshold()[0] + 10)]  # noqa: F841 – enough for a pass
        self.assertIsNotNone(gone())                                 # nothing collected by itself
        qt._collect_garbage()
        self.assertIsNone(gone())


if __name__ == "__main__":
    unittest.main()
