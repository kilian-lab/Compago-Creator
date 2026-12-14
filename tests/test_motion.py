"""Phase 26: no lag (process scan, cached glass, graph) and the animations."""

import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import psutil                                                        # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt               # noqa: E402
from PySide6.QtGui import QEnterEvent, QPainter                      # noqa: E402
from PySide6.QtTest import QTest                                     # noqa: E402
from PySide6.QtWidgets import QWidget                                # noqa: E402

from compago.storage import content_store, profile_store, task_store   # noqa: E402
from compago.system import processes, winprocs                       # noqa: E402
from compago.ui import glass, motion, theme                          # noqa: E402
from compago.ui.home.ring import Ring                                # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402

app = application()


@unittest.skipUnless(winprocs.AVAILABLE, "64-bit Windows only")
class ProcessScanTest(unittest.TestCase):
    def test_same_processes_as_psutil_and_fast(self):
        winprocs.read()
        time.sleep(0.3)
        start = time.perf_counter()
        rows = winprocs.read()
        self.assertLess(time.perf_counter() - start, 0.3)             # psutil needed 0.8 s and blocked the window
        me = next(r for r in rows if r["pid"] == os.getpid())
        self.assertEqual(me["name"].lower(), psutil.Process().name().lower())
        self.assertEqual(me["exe"].lower(), psutil.Process().exe().lower())
        rss = psutil.Process().memory_info().rss
        self.assertLess(abs(me["rss"] - rss) / rss, 0.2)
        known = set(psutil.pids())
        self.assertGreater(len([r for r in rows if r["pid"] in known]), 0.9 * len(rows))

    def test_cpu_is_measured(self):
        winprocs.read()
        end = time.perf_counter() + 0.5
        while time.perf_counter() < end:
            sum(range(1000))
        me = next(r for r in winprocs.read() if r["pid"] == os.getpid())
        self.assertGreater(me["cpu"], 20)                             # percent of one core

    def test_falls_back_to_psutil(self):
        with mock.patch.object(winprocs, "read", side_effect=OSError):
            self.assertTrue(processes.scan()["all"])


class _Window(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "m.db"
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window.resize(1440, 900)
        self.window.show()
        app.processEvents()
        self.shell = self.window.shell

    def tearDown(self):
        theme.REDUCED_MOTION = False
        self.window.close()
        app.processEvents()
        self._tmp.cleanup()


class GlassCacheTest(_Window):
    def test_cached_surface_looks_like_direct_painting(self):
        card = self.window.home.today_card
        g = card.rect().adjusted(6, 6, -6, -6)
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QPainterPath, QPixmap
        g = QRectF(g)
        cached = glass._surface(card, g, 22, theme.GLASS_TINT, False, 6)
        self.assertIs(glass._surface(card, g, 22, theme.GLASS_TINT, False, 6), cached)
        direct = QPixmap(cached.size())
        direct.fill(Qt.transparent)
        p = QPainter(direct)
        p.setRenderHint(QPainter.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(g, 22, 22)
        glass._paint_shadow(p, g, 22, False, 6)
        glass._paint_surface(p, path, g, 22, theme.GLASS_TINT, False)
        p.end()
        self.assertEqual(cached.toImage(), direct.toImage())

    def test_memory_stays_limited_and_theme_change_clears(self):
        for w in range(300, 900, 10):
            widget = QWidget()
            widget.resize(w, 800)
            glass._surface(widget, widget.rect().toRectF(), 20, theme.GLASS_TINT, False, 0)
        self.assertLessEqual(glass._surface_bytes, glass.SURFACE_BUDGET)
        self.window.backdrop.refresh_theme()
        self.assertEqual((len(glass._surfaces), glass._surface_bytes), (0, 0))


class PageBuildTest(_Window):
    def test_new_page_loads_its_data_once(self):
        task_store.add_task("A", self.db)
        from compago.features.tasks.view import TasksCard
        calls = []
        original = TasksCard.refresh
        with mock.patch.object(TasksCard, "refresh", lambda self: (calls.append(1), original(self))[1]):
            self.shell.show_view("tasks")
            self.assertEqual(len(calls), 1)                           # was 3
            task_store.add_task("B", self.db)
            self.shell.show_view("home")
            self.shell.show_view("tasks")
            self.assertEqual(len(calls), 2)                           # coming back still reloads
        self.assertEqual(len(self.window.pages["tasks"].card.visible_ids()), 2)

    def test_every_page_still_shows_data_created_before(self):
        content_store.add_idea(self.db, title="I1")
        self.shell.show_view("ideas")
        self.shell.show_view("files")
        self.assertTrue(self.window.pages["files"].usage.text())


class MotionTest(_Window):
    def covers(self):
        return [c for c in self.shell.views.findChildren(QWidget, "motionCover") if c.isVisible()]

    def test_page_glides_in_and_the_cover_goes_away(self):
        self.shell.show_view("ideas")
        self.assertEqual(len(self.covers()), 1)
        self.assertEqual(self.covers()[0].geometry(), self.window.pages["ideas"].geometry())
        self.assertEqual(self.covers()[0].size(), self.shell.views.size())
        self.shell.show_view("tasks")                                 # fast clicking: never two
        self.assertEqual(len(self.covers()), 1)
        self.shell.show_view("tasks")                                 # same page: no animation
        for _ in range(60):
            QTest.qWait(30)
            if not self.covers():
                break
        self.assertEqual(self.covers(), [])
        self.assertEqual(self.shell.current_key(), "tasks")

    def test_reduced_motion_turns_movement_into_a_fade(self):
        """v0.66.0 (P3): "Weniger Bewegung" – a page only fades in, nothing moves or springs."""
        theme.REDUCED_MOTION = True
        self.shell.show_view("ideas")
        covers = self.covers()
        self.assertEqual(len(covers), 1)
        self.assertTrue(covers[0].fade)
        self.assertEqual([step for _, step in covers[0].parts], [0])
        self.assertLessEqual(covers[0].total, motion.FADE_MS)
        for _ in range(40):
            QTest.qWait(20)
            if not self.covers():
                break
        self.assertEqual(self.covers(), [])
        ring = Ring()
        ring.show()
        ring.set_value(70)
        self.assertEqual((ring.value(), ring._shown), (70, 70))
        seen = []
        self.assertIsNone(motion.animate(self.window, "x", 0.0, 5.0, 200, seen.append))
        self.assertEqual(seen, [5.0])

    def test_ring_glides_to_the_value(self):
        ring = Ring()
        ring.show()
        ring.set_value(80)
        self.assertEqual(ring.value(), 80)                            # the number is right at once
        self.assertLess(ring._shown, 80)
        for _ in range(60):
            QTest.qWait(30)
            if ring._shown == 80:
                break
        self.assertEqual(ring._shown, 80)
        ring.set_value(None)
        self.assertIsNone(ring.value())
        ring.close()

    def test_replaced_animation_does_not_finish_twice(self):
        done = []
        motion.animate(self.window, "x", 0.0, 1.0, 60, lambda v: None, on_done=lambda: done.append("a"))
        motion.animate(self.window, "x", 0.0, 1.0, 60, lambda v: None, on_done=lambda: done.append("b"))
        for _ in range(40):
            QTest.qWait(20)
            if done:
                break
        QTest.qWait(100)
        self.assertEqual(done, ["b"])

    def test_hover_and_rail_pill(self):
        card = next(iter(self.window.home.cards.values()))
        card.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        for _ in range(40):
            QTest.qWait(20)
            if card._hover == 1.0:
                break
        self.assertEqual(card._hover, 1.0)
        card.leaveEvent(QEvent(QEvent.Leave))
        rail = self.shell.rail
        self.shell.show_view("ideas")
        self.assertIs(rail.icons.current, rail.buttons["ideas"])
        self.assertNotEqual(rail.icons.offset, 0.0)
        for _ in range(60):
            QTest.qWait(20)
            if rail.icons.offset == 0.0:
                break
        self.assertEqual(rail.icons.offset, 0.0)

    def test_parts_start_one_after_another_and_cover_the_page(self):
        task_store.add_task("A", self.db)
        self.shell.show_view("time")
        for _ in range(60):
            QTest.qWait(30)
            if not self.covers():
                break
        self.shell.show_view("home")
        cover = self.covers()[0]
        self.assertGreater(len(cover.parts), 3)                       # heading + several cards
        from PySide6.QtGui import QRegion
        everything = QRegion()
        for region, _ in cover.parts:
            self.assertTrue(everything.intersected(region).isEmpty())  # nothing drawn twice
            everything += region
        self.assertEqual(everything, QRegion(cover.target.rect()))    # nothing missing
        cover.progress = 0.2
        values = [cover.part_progress(step) for step in range(motion.MAX_STAGGER + 1)]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertGreater(values[0], values[-1])
        cover.progress = 1.0
        self.assertTrue(all(cover.part_progress(step) == 1.0 for _, step in cover.parts))

    def test_floating_card_is_drawn_where_it_is(self):
        home = self.window.home
        home.show_greeting("Guten Tag.", "Zitat")
        for _ in range(60):
            QTest.qWait(20)
            if not home.greeting_overlay._anim_running():
                break
        card = home.greeting_overlay
        expected = card.grab().toImage().pixelColor(card.width() // 2, 4)
        self.shell.show_view("notes")
        self.shell.show_view("home")
        picture = self.covers()[0].picture.toImage()
        x, y = card.x() + card.width() // 2, card.y() + 4
        self.assertFalse(card.graphicsEffect().isEnabled())   # fully shown: no offscreen effect
        seen = picture.pixelColor(x, y)
        self.assertLess(abs(seen.lightness() - expected.lightness()), 40)
        # at twice the offset there must be no second greeting card
        self.window.home.dismiss_greeting()
        double = QPoint(card.x() * 2 + 40, card.y() * 2 + 50)
        if picture.rect().contains(double):
            self.assertLess(picture.pixelColor(double).lightness(), 120)

    def test_arrived_parts_are_live_at_once(self):
        """v0.65.4: a part that has arrived is handed back to the real page (no 1 s wait)."""
        task_store.add_task("A", self.db)
        self.shell.show_view("time")
        for _ in range(60):
            QTest.qWait(30)
            if not self.covers():
                break
        self.shell.show_view("home")
        cover = self.covers()[0]
        self.assertGreater(len(cover.parts), 3)
        cover._step(0.5)                           # the first parts are there, the last still glide
        self.assertIn(0, cover.handed)
        self.assertNotIn(max(step for _, step in cover.parts), cover.handed)
        first = next(region for region, step in cover.parts if step == 0)
        self.assertTrue(cover.mask().intersected(first).isEmpty())   # the real page shows there
        start = time.perf_counter()
        while self.covers() and time.perf_counter() - start < 3:
            QTest.qWait(10)
        self.assertLess(time.perf_counter() - start, 0.6 / theme.MOTION_SPEED)
        self.assertFalse(motion.busy())

    def test_pointer_on_a_card_hands_it_over_early(self):
        """v0.67.13: a card under the pointer shows its real (hovered) self as soon as it is nearly there."""
        task_store.add_task("A", self.db)
        self.shell.show_view("time")
        for _ in range(60):
            QTest.qWait(30)
            if not self.covers():
                break
        self.shell.show_view("home")
        cover = self.covers()[0]
        region, step = next((r, s) for r, s in cover.parts if s == max(s for _, s in cover.parts))
        target = (step * motion.STAGGER_MS + 0.5 * motion.PAGE_MS) / cover.total    # about 0.95 in
        cover._step(target)
        self.assertNotIn(step, cover.handed)
        cover._pointer_on(cover.mapToGlobal(region.boundingRect().center()))
        self.assertIn(step, cover.handed)

    def test_sidebar_pages_are_built_while_idle(self):
        """v0.67.13: the first opening of a page does not build it any more."""
        self.shell._last_input = 0.0
        for _ in range(40):
            self.shell._prewarm_next()
            if all(self.shell.pages.created(k) is not None for k in self.shell.rail.visible_keys()
                   if k in self.shell.pages and k not in self.shell.REFRESH_WHEN_NEW):
                break
            for _ in range(40):
                if not motion.busy():
                    break
                QTest.qWait(20)
        built = [k for k in self.shell.rail.visible_keys() if k in self.shell.pages
                 and k not in self.shell.REFRESH_WHEN_NEW]
        self.assertTrue(built)
        self.assertTrue(all(self.shell.pages.created(k) is not None for k in built))
        self.assertEqual(self.shell.current_key(), "home")             # nothing was shown

    def test_a_click_ends_the_glide(self):
        self.shell.show_view("tasks")
        self.assertEqual(len(self.covers()), 1)
        QTest.mousePress(self.window.pages["tasks"], Qt.LeftButton, pos=QPoint(5, 5))
        self.assertEqual(self.covers(), [])        # at once, not after the animation
        QTest.mouseRelease(self.window.pages["tasks"], Qt.LeftButton, pos=QPoint(5, 5))
        self.shell.show_view("ideas")
        self.assertEqual(len(self.covers()), 1)
        QTest.keyClick(self.window.pages["ideas"], Qt.Key_Shift)
        self.assertEqual(self.covers(), [])

    def test_whole_glide_stays_short(self):
        steps = motion.MAX_STAGGER * motion.STAGGER_MS
        self.assertLessEqual(steps, 200)           # the last card is not held back for long

    def test_rules_from_the_tutorials(self):
        self.assertLess(motion.travel_ms(50), motion.travel_ms(400))  # further = longer …
        self.assertLessEqual(motion.travel_ms(5000), 300)             # … but never long
        self.assertGreater(motion.ENTER.valueForProgress(0.3), 0.6)   # arriving: steep start
        self.assertLess(motion.EXIT.valueForProgress(0.3), 0.1)       # leaving: calm start
        peak = max(motion.NUDGE.valueForProgress(i / 100) for i in range(101))
        self.assertTrue(1.0 < peak < 1.06)                            # only a hair too far

    def test_press_gives_way(self):
        card = next(iter(self.window.home.cards.values()))
        card._set_hover(1.0)
        QTest.mousePress(card, Qt.LeftButton, pos=QPoint(8, 8))
        for _ in range(40):
            QTest.qWait(20)
            if abs(card._hover - 0.35) < 0.005:
                break
        self.assertAlmostEqual(card._hover, 0.35, places=2)
        QTest.mouseRelease(card, Qt.LeftButton, pos=QPoint(8, 8))

    def test_closing_during_an_animation_is_safe(self):
        self.shell.show_view("projects")
        self.window.close()
        app.processEvents()
        self.window = MainWindow(db_path=self.db)

    def test_toast_glides_in_and_out(self):
        self.shell._notification_created({"id": 1, "category": "aufgabe", "title": "T", "body": "B",
                                          "item_type": None, "item_id": None})
        toast = self.shell.toast
        self.assertTrue(toast.isVisible())
        end = toast.parentWidget().width() - toast.width() - 20          # v0.65.3: top right
        for _ in range(60):
            QTest.qWait(20)
            if toast.x() == end:
                break
        self.assertEqual(toast.x(), end)
        toast._leave()
        for _ in range(60):
            QTest.qWait(20)
            if not toast.isVisible():
                break
        self.assertFalse(toast.isVisible())
        self.assertIsInstance(toast.pos(), QPoint)

    def test_toast_x_closes_without_opening_and_hover_keeps_it(self):
        # v0.54.3: the card lies over the page, so it needs a way out that opens nothing
        self.shell._notification_created({"id": 2, "category": "aufgabe", "title": "T", "body": "B",
                                          "item_type": None, "item_id": None})
        toast = self.shell.toast
        opened = []
        toast.clicked.connect(opened.append)
        toast.enterEvent(QEnterEvent(QPointF(5, 5), QPointF(5, 5), QPointF(5, 5)))
        self.assertFalse(toast._hide.isActive())            # reading it: it stays
        toast.leaveEvent(QEvent(QEvent.Leave))
        self.assertTrue(toast._hide.isActive())
        toast.close_button.click()
        for _ in range(60):
            QTest.qWait(20)
            if not toast.isVisible():
                break
        self.assertFalse(toast.isVisible())
        self.assertEqual(opened, [])                        # × opened nothing


if __name__ == "__main__":
    unittest.main()
