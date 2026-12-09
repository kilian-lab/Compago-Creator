"""Phase 15: customizable rail (order, hide, pin) – pure rules and the shell."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from compago.core import navigation                                 # noqa: E402
from compago.features import FEATURES, RAIL_FEATURES                               # noqa: E402
from compago.storage import profile_store                           # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402
from compago.ui.rail_dialog import RailDialog                       # noqa: E402

app = application()
IDS = ["a", "b", "c", "d"]


class NavigationRulesTest(unittest.TestCase):
    def test_arrange(self):
        self.assertEqual(navigation.arrange(IDS, {}), ([], IDS))
        prefs = {"order": ["d", "zzz", "b"], "hidden": ["c"], "pinned": ["b", "c"], "layout": navigation.LAYOUT}
        self.assertEqual(navigation.clean(prefs, IDS)["order"], ["d", "b", "a", "c"])   # unknown dropped, new appended
        self.assertEqual(navigation.arrange(IDS, prefs), (["b"], ["d", "a"]))        # hidden can't be pinned
        self.assertEqual(navigation.arrange(IDS, "garbage"), ([], IDS))
        old = {"order": ["d", "b"], "hidden": ["c"], "pinned": ["b"]}            # saved before Phase 55
        self.assertEqual(navigation.arrange(IDS, old), ([], ["a", "b", "d"]))     # new order, still hidden


class RailShellTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "nav.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def open(self):
        w = MainWindow(db_path=self.db)
        w.show()
        self.addCleanup(w.close)
        return w

    def visible_order(self, rail):
        layout = rail._layout
        keys = {btn: key for key, btn in rail.buttons.items()}
        return [keys[layout.itemAt(i).widget()] for i in range(layout.count())
                if layout.itemAt(i).widget() in keys and layout.itemAt(i).widget().isVisibleTo(rail)]

    def test_hide_pin_persist_and_reach_hidden(self):
        w = self.open()
        w.shell.save_rail_prefs({"order": [f.id for f in FEATURES], "hidden": ["calendar", "files"],
                                 "pinned": ["tasks"]})
        order = self.visible_order(w.shell.rail)
        self.assertEqual(order[:2], ["home", "tasks"])                # pinned right after Home
        self.assertNotIn("calendar", order)
        self.assertTrue(w.shell.rail.divider.isVisibleTo(w.shell.rail))
        w.shell.show_view("calendar")                                 # hidden ≠ gone (Ctrl+K)
        self.assertEqual(w.shell.current_key(), "calendar")
        w.close()
        w2 = self.open()                                              # remembered
        self.assertNotIn("calendar", self.visible_order(w2.shell.rail))
        focus = w2.pages["focus"]
        focus.start(None, None, distraction_free=True)
        self.assertNotIn("tasks", self.visible_order(w2.shell.rail))
        focus.stop()                                                   # back to the user's rail, not "all"
        self.assertNotIn("files", self.visible_order(w2.shell.rail))
        self.assertIn("tasks", self.visible_order(w2.shell.rail))

    def test_dialog(self):
        w = self.open()
        dialog = RailDialog(FEATURES, {}, w)
        dialog.list.item(0).setCheckState(__import__("PySide6.QtCore").QtCore.Qt.Unchecked)
        dialog.toggle_pin(2)
        prefs = dialog.prefs()
        self.assertEqual(prefs["hidden"], [FEATURES[0].id])
        self.assertEqual(prefs["pinned"], [FEATURES[2].id])
        dialog.reset()
        self.assertEqual(dialog.prefs()["hidden"], [])



class RailScrollTest(RailShellTest):
    def test_many_icons_scroll_instead_of_overlap(self):
        w = self.open()
        w.resize(900, 600)                                          # small window
        __import__("PySide6.QtTest").QtTest.QTest.qWait(50)
        rail = w.shell.rail
        last = [f.id for f in RAIL_FEATURES][-1]
        w.shell.show_view(last)
        btn = rail.buttons[last]
        top = btn.mapTo(rail.scroll.viewport(), btn.rect().topLeft()).y()
        self.assertGreaterEqual(top, 0)                             # scrolled into view
        self.assertLessEqual(top + btn.height(), rail.scroll.viewport().height())


if __name__ == "__main__":
    unittest.main()
