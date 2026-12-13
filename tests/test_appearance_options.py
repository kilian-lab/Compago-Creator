"""Phase 29: fine-tuning of the look (checklist part 26)."""

import os
import random
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QImage                             # noqa: E402

from compago.features import FEATURES                                # noqa: E402
from compago.storage import note_store, profile_store, project_store, task_store   # noqa: E402
from compago.ui import appearance, motion                            # noqa: E402
from compago.ui import appearance_options as options                 # noqa: E402
from compago.ui.main_window import MainWindow                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402

app = application()


def theme():
    from compago.ui import theme as t
    return t


class RulesTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_broken_values_become_defaults(self):
        for bad in (None, "x", [], {}, 10 ** 9, -5, float("nan"), "#12", "red; } QWidget { color: red", True):
            values = options.clean({o.key: bad for o in options.OPTIONS})
            for o in options.OPTIONS:
                value = values[o.key]
                if o.kind == "slider":
                    self.assertTrue(o.low <= value <= o.high, (o.key, bad))
                elif o.kind == "color":
                    self.assertTrue(value is None or options.is_hex(value))
                elif o.kind == "choice":
                    self.assertIn(value, [v for v, _ in o.choices])
                elif o.kind == "font":                                # must never break out of the stylesheet
                    self.assertNotIn('"', value)
                    self.assertNotIn("}", value)

    def test_defaults_do_not_change_the_look(self):
        before = theme().STYLESHEET
        t = appearance.apply({**appearance.DEFAULTS, **options.DEFAULTS})
        self.assertEqual(t.STYLESHEET, before)
        self.assertEqual((t.GLASS_RADIUS, t.GLASS_TINT.alpha(), t.GLASS_SHADOW.alpha(), t.DENSITY), (22, 15, 70, 1.0))   # v0.66.0: 16 × 135 % (P5)

    def test_every_option_changes_tokens_or_paint(self):
        for o in options.OPTIONS:
            value = {"color": "#336699", "bool": not o.default, "image": "C:/x.png", "font": "Arial"}.get(o.kind)
            if o.kind == "slider":
                value = o.high if o.default != o.high else o.low
            elif o.kind == "choice":
                value = next(v for v, _ in o.choices if v != o.default)
            t = appearance.apply({o.key: value})
            self.assertEqual(t.opt(o.key), value, o.key)

    def test_colours_reach_the_stylesheet(self):
        t = appearance.apply({"text": "#AABBCC", "button": "#112233", "border": "#445566", "selection": "#010203",
                              "focus": "#0A0B0C", "weight": 600, "letter": 5, "font": "Arial",
                              "button_radius": 0.5, "heading": 1.2})
        for part in ("#AABBCC", "17, 34, 51", "68, 85, 102", "rgba(1, 2, 3", "#0A0B0C", "font-weight: 600",
                     "letter-spacing: 0.5px", '"Arial"', "font-size: 36px"):      # 1.2 × large_title (30 px, v0.66.0)
            self.assertIn(part, t.STYLESHEET, part)
        self.assertIn("border-radius: 7px", t.STYLESHEET)             # 14 px buttons, half as round

    def test_custom_preset_rename_duplicate_and_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "x.db"
            appearance.save_custom("A", {"card": "#336699", "radius": 8}, db)
            custom, copy_name = appearance.duplicate_custom("A", db)
            self.assertEqual(custom[copy_name]["radius"], 8)
            custom = appearance.rename_custom("A", "B", db)
            self.assertEqual(set(custom), {"B", copy_name})
            for bad in (("B", copy_name), ("B", " "), ("weg", "C")):
                with self.assertRaises(ValueError):
                    appearance.rename_custom(*bad, db)
            again = appearance.import_json(appearance.export_json(custom["B"]))
            self.assertEqual((again["card"], again["radius"]), ("#336699", 8))


class PageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.db = self.dir / "a.db"
        profile_store.save_profile("Sam", "Kreativ", "Test", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window.resize(1440, 900)
        self.window.show()
        app.processEvents()
        self.page = self.window.pages["appearance"]

    def tearDown(self):
        self.window.close()
        app.processEvents()
        appearance.apply(appearance.DEFAULTS)
        self._tmp.cleanup()

    def picture(self):
        path = self.dir / "wall.png"
        image = QImage(400, 200, QImage.Format_RGB32)
        image.fill(QColor("#C04020"))
        image.save(str(path))
        return str(path)

    def test_rows_set_show_reset_and_persist(self):
        self.assertEqual(set(self.page.rows), set(options.DEFAULTS))
        self.page.set_value("radius", 10)
        self.page.set_value("card", "#336699")
        self.page.set_value("edge", 2.0)
        self.assertEqual(theme().GLASS_RADIUS, 10)
        self.assertEqual(self.window.home.today_card._radius, 10)     # cards that already exist, too
        self.page.reset_group("glas")
        self.assertEqual((theme().GLASS_RADIUS, theme().opt("edge")), (22, 1.0))           # v0.66.0: default cards 16 × 135 %
        self.assertEqual(theme().opt("card"), "#336699")              # another group stays
        self.window.close()
        app.processEvents()
        appearance.apply(appearance.DEFAULTS)
        self.window = MainWindow(db_path=self.db)
        self.assertEqual(theme().opt("card"), "#336699")
        self.page = self.window.pages["appearance"]

    def test_tweak_on_a_saved_style_takes_effect(self):
        self.page.choose_preset("neon")
        self.page.save_custom("Meins")
        self.page.set_value("radius", 8)                              # used to be ignored
        self.assertEqual(theme().GLASS_RADIUS, 8)
        self.assertEqual(theme().ACCENT_HEX, "#7CF5FF")
        self.page.rename_custom("Meins", "Neu")
        self.assertEqual(set(self.page.custom), {"Neu"})
        self.page.choose_preset("custom:Neu")
        self.assertEqual(theme().GLASS_RADIUS, 22)                    # the saved style itself did not change

    def test_wallpaper(self):
        self.page.pick_image("wallpaper", self.picture())
        self.page.set_value("dim", 0.0)
        self.page.set_value("dots_on", False)
        backdrop = self.window.backdrop
        shot = backdrop.scene().toImage()
        self.assertEqual(shot.pixelColor(700, 450).name(), "#c04020")
        self.page.set_value("dim", 0.5)
        darker = backdrop.scene().toImage().pixelColor(700, 450)
        self.assertLess(darker.red(), 110)
        for fit, _ in options.BY_KEY["fit"].choices:
            for align, _ in options.BY_KEY["align"].choices:
                self.page.settings.update(fit=fit, align=align)
                self.page._apply()
                self.assertEqual(backdrop.scene().size(), backdrop.size())
        soft = backdrop.blurred().toImage().pixelColor(700, 450)      # glass shows it, too – but darker
        self.assertTrue(10 < soft.red() < backdrop.scene().toImage().pixelColor(700, 450).red())
        self.assertIs(backdrop.blurred(), backdrop._soft)
        self.window.shell.show_view("home")
        self.assertFalse(backdrop.is_running())                       # a still picture costs nothing
        Path(self.picture()).unlink()
        backdrop._wall_path = None
        self.page._apply()
        self.assertIs(backdrop._wallpaper(), None)                    # file gone: normal background, a hint
        self.assertIn("nicht gefunden", self.page.check.text())

    def test_gradient_and_flat_mode(self):
        self.page.settings.update(grad_a="#FF0000", grad_b="#0000FF", grad_angle=90, grad_strength=1.0)
        self.page._apply()
        image = self.window.backdrop.blurred().toImage()
        left, right = image.pixelColor(20, 450), image.pixelColor(1420, 450)
        self.assertGreater(left.red(), right.red() + 80)
        self.assertGreater(right.blue(), left.blue() + 80)
        self.page.set_value("glass_on", False)
        board = self.window.home.dashboard                     # Phase 55: "Heute" is on the Standard view
        board.switch([b["name"] for b in board.state["boards"]].index("Standard"))
        card = self.window.home.today_card
        self.window.shell.show_view("home")
        app.processEvents()
        from PySide6.QtWidgets import QScrollArea
        for area in self.window.home.findChildren(QScrollArea):   # the card may sit below the fold
            if area.isAncestorOf(card):
                area.ensureWidgetVisible(card, 0, 40)
        app.processEvents()
        # switching views lets the board glide in (motion.reveal): a cover with the backdrop lies
        # on top until the animation ends, so wait for it instead of grabbing the first frame
        from PySide6.QtCore import QElapsedTimer, QEventLoop, QTimer
        clock = QElapsedTimer()
        clock.start()
        while motion.busy() and clock.elapsed() < 5000:
            loop = QEventLoop()
            QTimer.singleShot(30, loop.quit)
            loop.exec()
        app.processEvents()
        shot = self.window.grab().toImage()
        point = card.mapTo(self.window, card.rect().center())
        self.assertLess(abs(shot.pixelColor(point).red() - theme().PANEL.red()), 25)      # flat, not red

    def test_rail_and_density(self):
        rail = self.window.shell.rail
        self.page.settings.update(rail_width=100, rail_icon=26, rail_gap=4, density="compact", gap=8)
        self.page._apply()
        self.assertEqual(rail.width(), 100)
        self.assertEqual(rail.buttons["home"].iconSize().width(), 26)
        self.assertEqual(self.window.home.dashboard.grid.spacing(), 8)
        compact = self.window.pages["tasks"].layout().contentsMargins().left()
        self.page.set_value("density", "normal")
        self.assertEqual(self.window.pages["tasks"].layout().contentsMargins().left(), 56)
        self.assertLess(compact, 56)

    def test_system_card_keeps_its_own_margins(self):
        system = self.window.home.system
        before = system.body.contentsMargins()
        self.page.set_value("density", "comfortable")
        self.page.set_value("density", "normal")
        self.assertEqual(system.body.contentsMargins(), before)

    def test_motion_speed_and_amount(self):
        self.page.set_value("speed", 2.0)
        anim = motion.animate(self.window, "x", 0.0, 1.0, 200, lambda v: None)
        self.assertEqual(anim.duration(), 100)

    def test_every_page_survives_random_looks(self):
        p = project_store.add_project("P", self.db)
        task_store.add_task("A", self.db, project_id=p)
        note_store.add_note("N", "[[M]]", self.db)
        rnd = random.Random(7)
        picture = self.picture()
        for _ in range(4):
            look = {"preset": rnd.choice(list(appearance.PRESETS)), "font_scale": rnd.choice([0.85, 1.35])}
            for o in options.OPTIONS:
                if o.kind == "color":
                    look[o.key] = rnd.choice([None, f"#{rnd.randrange(16 ** 6):06X}"])
                elif o.kind == "slider":
                    look[o.key] = rnd.uniform(o.low, o.high)
                elif o.kind == "choice":
                    look[o.key] = rnd.choice(o.choices)[0]
                elif o.kind == "bool":
                    look[o.key] = rnd.random() < 0.5
                elif o.kind == "image":
                    look[o.key] = rnd.choice(["", picture])
            self.page.settings = look
            self.page._apply()
            for f in FEATURES:
                self.window.shell.show_view(f.id)
                app.processEvents()
            self.window.grab()


class PresetTest(unittest.TestCase):
    def tearDown(self):
        appearance.apply(appearance.DEFAULTS)

    def test_all_built_in_styles_are_readable(self):
        for key in appearance.PRESETS:
            t = appearance.apply({"preset": key})
            self.assertEqual([w for w in appearance.warnings(t) if "Text" in w], [], key)

    def test_bright_wallpaper_warns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "w.png"
            path.write_bytes(b"x")
            t = appearance.apply({"wallpaper": str(path), "dim": 0.0})
            self.assertTrue(any("helles Bild" in w for w in appearance.warnings(t)))


if __name__ == "__main__":
    unittest.main()
