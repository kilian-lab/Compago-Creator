"""v0.66.0: the Apple design priorities 1-6 (docs: Compago - Apple-Design-Recherche, section 11)."""

import importlib
import os
import re
import time
import unittest
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFont                                        # noqa: E402
from PySide6.QtWidgets import QWidget                                  # noqa: E402

from compago.system import desktop                                     # noqa: E402
from compago.ui import appearance, motion, theme                       # noqa: E402
from compago.ui.qt import application                                  # noqa: E402

app = application()


def settle(ms):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()


def blocks(sheet):
    return re.findall(r"([^{}]+)\{([^}]*)\}", sheet)


class TypeScaleTest(unittest.TestCase):
    """P1: named sizes, nothing under 11 px, Unbounded only on the display level."""

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_every_size_in_the_stylesheet_is_on_the_scale(self):
        t = appearance.apply({"preset": "compago"})
        allowed = {size for size, *_ in t.TYPE.values()} | set(t.NUMERAL.values())
        for selector, body in blocks(t.STYLESHEET):
            for size in map(int, re.findall(r"font-size: (\d+)px", body)):
                self.assertGreaterEqual(size, t.MIN_PX, selector)
                if "IBM Plex Mono" not in body:                      # the wordmark is a logo
                    self.assertIn(size, allowed, selector.strip())

    def test_named_tokens(self):
        self.assertEqual((theme.px("body"), theme.line_px("body")), (14, 20))
        self.assertEqual(theme.px("caption"), theme.MIN_PX)
        # v0.68 (Senior-Designer-Handbuch Kap. 8): nothing heavier than 600, titles 500
        self.assertEqual(theme.weight("headline"), 500)
        self.assertEqual(theme.weight("body", emphasized=True), 500)
        self.assertLessEqual(max(max(v[2], v[3]) for v in theme.TYPE.values()), 600)
        self.assertEqual(theme.style_for(15), "body")
        self.assertEqual(theme.style_for(34), "large_title")

    def test_unbounded_only_on_the_display_level(self):
        t = appearance.apply({"preset": "compago"})
        users = {sel.strip().split("#")[-1] for sel, body in blocks(t.STYLESHEET) if "Unbounded" in body}
        self.assertEqual(users, {"wordmark", "startTitle"})
        own = appearance.apply({"preset": "compago", "heading_font": "Unbounded"})   # chosen by the user: all titles
        users = {sel.strip().split("#")[-1] for sel, body in blocks(own.STYLESHEET) if "Unbounded" in body}
        self.assertIn("pageTitle", users)

    def test_painted_text_uses_the_scale(self):
        f = theme.font("large_title", tabular=True)
        self.assertEqual(f.pixelSize(), theme.font_px(30))
        self.assertEqual(f.weight(), QFont.Weight(500))


class TrackingTest(unittest.TestCase):
    """P2: letter spacing by size for Geist."""

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_values_from_the_report(self):
        self.assertEqual(theme.tracking(11, "Geist"), 0.1)
        # v0.68: never negative up to 14 px (ClearType), tightening starts at 16 px
        for size in (11, 12, 13, 14):
            self.assertGreaterEqual(theme.tracking(size, "Geist"), 0.0)
        self.assertLess(theme.tracking(16, "Geist"), 0.0)
        self.assertTrue(-0.4 <= theme.tracking(19, "Geist") <= -0.2)
        self.assertLess(theme.tracking(40, "Geist"), -0.4)                # big titles stay slightly negative
        self.assertEqual(theme.tracking(14, "Segoe UI"), 0.0)              # optical sizes of its own

    def test_the_stylesheet_carries_it_and_the_user_value_wins(self):
        t = appearance.apply({"preset": "compago"})
        card = next(body for sel, body in blocks(t.STYLESHEET) if sel.strip().startswith("QLabel#cardTitle"))
        self.assertIn(f"letter-spacing: {t.tracking(16)}px", card)
        t = appearance.apply({"preset": "compago", "letter": 5})
        self.assertNotIn("letter-spacing: -0.3px", t.STYLESHEET)


class SpringTest(unittest.TestCase):
    """P3: springs, default without bounce, interruptible with their speed."""

    def test_no_bounce_never_overshoots_and_settles(self):
        values = [motion.spring_step(t / 100, 0.35) for t in range(0, 101)]
        self.assertTrue(all(b >= a - 1e-9 for a, b in zip(values, values[1:])))
        self.assertLessEqual(max(values), 1.0)
        self.assertGreater(motion.spring_step(0.35, 0.35), 0.98)           # feels 0.35 s long
        self.assertGreater(max(motion.spring_step(t / 100, 0.3, 0.15) for t in range(100)), 1.0)

    def test_report_durations(self):
        self.assertTrue(150 <= motion.feel_ms(motion.HOVER_MS) <= 200)
        self.assertTrue(300 <= motion.feel_ms(motion.PAGE_MS) <= 350)
        self.assertTrue(350 <= motion.feel_ms(motion.DIALOG_MS) <= 450)

    def test_retarget_keeps_the_speed(self):
        owner = QWidget()
        owner.show()
        seen = []
        first = motion.animate(owner, "x", 0.0, 100.0, 400, seen.append)
        settle(120)
        speed = first.velocity()
        self.assertGreater(speed, 0)
        shown = seen[-1]
        second = motion.animate(owner, "x", shown, 0.0, 400, seen.append)
        self.assertIs(second, first)                                       # the same spring, sent back
        self.assertEqual(second.velocity(), speed)                         # no jerk
        settle(700)
        self.assertEqual(seen[-1], 0.0)
        self.assertFalse(second.is_running())
        owner.close()

    def test_a_count_keeps_tabular_figures(self):
        from PySide6.QtWidgets import QLabel
        label = QLabel()
        label.show()
        motion.count_to(label, "120 Aufrufe")
        self.assertIn("tnum", [bytes(t.toString()).decode() for t in label.font().featureTags()])
        settle(motion.DATA_MS + 200)        # let it finish: a parentless label collected mid-count crashes PySide
        self.assertEqual(label.text(), "120 Aufrufe")
        label.close()


class SurfaceTest(unittest.TestCase):
    """P4: glass only on the navigation layer, one accent per view, readable text."""

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_cards_are_matte_popovers_glass(self):
        from compago.ui.glass import GlassFrame
        from compago.ui.widgets.common import Card
        self.assertFalse(Card("x").glass)
        self.assertTrue(GlassFrame(glass=True).glass)

    def test_transparency_off_makes_glass_milky(self):
        with mock.patch.object(desktop, "transparency_enabled", return_value=False):
            t = appearance.apply({**appearance.DEFAULTS, "preset": "matt_glass"})
            self.assertTrue(t.GLASS_FLAT)
            self.assertFalse(t.SEE_THROUGH)
        t = appearance.apply(appearance.DEFAULTS)
        self.assertFalse(t.GLASS_FLAT)

    def test_only_the_default_answer_is_the_accent(self):
        self.assertIn("QMessageBox QPushButton:!default", theme.STYLESHEET)

    def test_text_colours_are_readable_on_cards(self):
        for preset in ("compago", "liquid_glass", "grey_white"):
            t = appearance.apply({"preset": preset})
            card = "#F4F4F6" if t.LIGHT else "#262628"
            for name in ("TEXT_HEX", "MUTED_HEX", "LABEL_HEX", "TINY_HEX"):
                self.assertGreaterEqual(appearance.contrast(getattr(t, name), card), 4.5, (preset, name))


class CornerTest(unittest.TestCase):
    """P5: concentric corners, a medium window radius, square when maximized (test_round_matt)."""

    def test_inner_corners_follow_the_outer_ones(self):
        self.assertEqual(theme.concentric(22, 10), 12)
        self.assertEqual(theme.concentric(10, 20), 4)                      # never sharper than 4 px
        for selector, (outer, gap) in theme.CONCENTRIC.items():
            self.assertIn(f"{selector} {{ border-radius: {outer - gap}px; }}", theme.STYLESHEET)

    def test_window_is_medium_and_cards_are_not_rounder(self):
        self.assertLessEqual(theme.WINDOW_RADIUS, 20)
        self.assertLessEqual(theme.GLASS_RADIUS, 24)


class DetailsTest(unittest.TestCase):
    """P6: tabular figures, "…" for another window, "System" as the default look."""

    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_kpi_labels_have_tabular_figures(self):
        from compago.ui.widgets.common import label
        number = label("1.234", "statValue")
        self.assertIn("tnum", [bytes(t.toString()).decode() for t in number.font().featureTags()])

    def test_buttons_that_open_a_window_say_so(self):
        from compago.ui.widgets.common import button, more
        self.assertEqual(button("Exportieren", "ghostButton", opens_window=True).text(), "Exportieren …")
        self.assertEqual(more("Vorlagen …"), "Vorlagen …")

    def test_system_is_the_default_and_follows_the_system(self):
        self.assertEqual(appearance.clean({})["preset"], "system")
        with mock.patch.object(desktop, "prefers_light", return_value=False):
            t = appearance.apply({})
            self.assertEqual(t.ACCENT_HEX, "#D5E3BE")                      # Compago Salbei
        with mock.patch.object(desktop, "prefers_light", return_value=True):
            t = appearance.apply({})
            self.assertTrue(t.LIGHT)                                       # Grau-Weiß
        importlib.reload(theme)


if __name__ == "__main__":
    unittest.main()
