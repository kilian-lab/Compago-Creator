"""Phase 32b: smooth frames – animation clock, cached pages, backdrop work (temporary database)."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, Qt, QTimer                      # noqa: E402

from compago.storage import database, profile_store, task_store      # noqa: E402
from compago.ui import motion                                         # noqa: E402
from compago.ui.main_window import MainWindow                         # noqa: E402
from compago.ui.qt import application                                 # noqa: E402

app = application()


def spin(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class PerformanceTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "perf.db"
        profile_store.save_profile("Test", "Schule", "Lernen", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window._greeting_handled = True
        self.window.show()
        self.shell = self.window.shell

    def tearDown(self):
        self.window.close()
        spin(50)
        self._tmp.cleanup()

    def test_animations_follow_the_monitor_not_qt_60_hz(self):
        values = []
        anim = motion.Tween(self.window, 0.0, 1.0, 200)
        anim.valueChanged.connect(values.append)
        anim.start()
        self.assertTrue(motion.busy())
        self.assertEqual(motion._clock.timer.interval(), max(1, round(1000 / motion.refresh_hz())))
        while anim.is_running():
            spin(10)
        self.assertEqual(values[-1], 1.0)
        self.assertNotIn(anim, motion._clock.tweens)          # done: off the clock

    def test_unchanged_page_is_not_rebuilt(self):
        calls = []
        self.shell.show_view("tasks")
        page = self.shell.pages["tasks"]
        original = page.refresh
        page.refresh = lambda: (calls.append(1), original())
        self.shell.show_view("home")
        self.shell.show_view("tasks")
        self.assertEqual(calls, [])                           # nothing written: kept
        self.shell.show_view("home")
        spin(20)
        task_store.add_task("Neu", self.db)                   # written elsewhere …
        self.shell.show_view("tasks")
        self.assertEqual(calls, [1])                          # … so it is filled again

    def test_a_page_is_not_rebuilt_because_minutes_went_by(self):
        """v0.67.16: lists without a time of day stay until the day changes (Home still by the minute)."""
        from compago.ui import shell as shell_module
        calls = []
        self.shell.show_view("projects")
        page = self.shell.pages["projects"]
        original = page.refresh
        page.refresh = lambda: (calls.append(1), original())
        self.shell.show_view("home")
        real = shell_module.time.time
        shell_module.time.time = lambda: real() + 600                 # ten minutes later
        try:
            self.shell.show_view("projects")
            self.assertEqual(calls, [])
            self.assertTrue(self.shell._outdated("home"))                # Home shows "in 20 Min"
        finally:
            shell_module.time.time = real
        self.shell.show_view("home")
        self.shell._shown_stamp["projects"] = (database.change_stamp(self.db), "2000-01-01")    # a new day
        self.shell.show_view("projects")
        self.assertEqual(calls, [1])

    def test_pages_showing_stored_data_are_kept(self):
        for key in ("history", "notifications", "time"):
            self.assertIn(key, self.shell.CACHED_PAGES)

    def test_stale_pages_are_filled_again_while_idle(self):
        """v0.67.16: after a write, a built page is filled while nobody acts – not on the click."""
        self.shell.show_view("tasks")
        self.shell.show_view("home")
        spin(20)
        task_store.add_task("Neu", self.db)
        self.assertIn("tasks", self.shell.stale_pages())
        calls = []
        page = self.shell.pages["tasks"]
        original = page.refresh
        page.refresh = lambda: (calls.append(1), original())
        self.shell._listen(True)
        self.shell._last_input = 0.0                                  # quiet for a long time
        for _ in range(40):
            if not self.shell.stale_pages():
                break
            for _ in range(40):
                if not motion.busy():
                    break
                spin(20)
            self.shell._prewarm_next()
        self.assertEqual(calls, [1])                                  # filled once, while idle
        self.assertNotIn("tasks", self.shell.stale_pages())
        self.shell.show_view("tasks")
        self.assertEqual(calls, [1])                                  # the click only shows it
        self.assertEqual(self.shell.current_key(), "tasks")

    def test_input_filter_only_while_there_is_work(self):
        self.shell._listen(True)
        self.assertTrue(self.shell._listening)
        self.shell._listen(False)
        self.assertFalse(self.shell._listening)

    def test_project_grid_keeps_unchanged_cards(self):
        from compago.storage import project_store
        a = project_store.add_project("A", db_path=self.db)
        project_store.add_project("B", db_path=self.db)
        self.shell.show_view("projects")
        page = self.shell.pages["projects"]
        page.refresh()
        before = dict(page.cards)
        task_store.add_task("Für A", self.db, project_id=a)
        page.refresh()
        changed = [pid for pid, card in page.cards.items() if card is not before[pid]]
        self.assertEqual(len(page.cards), 2)
        self.assertLessEqual(len(changed), 1)                         # only A's card (its progress)
        self.assertNotIn(next(pid for pid in before if pid != a), changed)

    def test_change_stamp_moves_with_writes(self):
        before = database.change_stamp(self.db)
        spin(20)
        task_store.add_task("X", self.db)
        self.assertNotEqual(database.change_stamp(self.db), before)

    def test_backdrop_rests_while_another_program_is_in_front(self):
        backdrop = self.window.backdrop
        self.assertTrue(backdrop.is_running())
        backdrop._app_state_changed(Qt.ApplicationInactive)
        self.assertFalse(backdrop.is_running())
        backdrop._app_state_changed(Qt.ApplicationActive)
        self.assertTrue(backdrop.is_running())

    def test_still_picture_is_made_once_per_frame(self):
        backdrop = self.window.backdrop
        first = backdrop.still()
        self.assertIs(backdrop.still(), first)
        while motion.busy():
            spin(20)
        backdrop._tick()
        self.assertIsNot(backdrop.still(), first)

    def test_onboarding_effects_only_during_fades(self):
        flow = self.window.onboarding
        for page in (flow.name_page, flow.greeting_page):
            self.assertFalse(page.graphicsEffect().isEnabled())


if __name__ == "__main__":
    unittest.main()
