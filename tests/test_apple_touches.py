"""v0.65.6: sidebar with names, numbers that count, a title that gets smaller while scrolling."""

import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QLabel, QListWidget                    # noqa: E402

from compago.features import FEATURES                                # noqa: E402
from compago.ui import motion                                        # noqa: E402
from compago.ui.qt import application                                # noqa: E402
from compago.ui.rail import WIDE_WIDTH, Rail                         # noqa: E402
from compago.ui.widgets.common import FeaturePage                    # noqa: E402

app = application()


def settle(ms=900):
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        app.processEvents()


class RailNamesTest(unittest.TestCase):
    def test_expand_shows_names_and_sections_and_collapses_back(self):
        rail = Rail(FEATURES)
        rail.arrange([], [f.id for f in FEATURES])
        narrow = rail.width()
        seen = []
        rail.expanded_changed.connect(seen.append)
        rail.set_expanded(True, animate=False)
        self.assertEqual(rail.width(), WIDE_WIDTH)
        self.assertIn(rail.names["tasks"], rail.buttons["tasks"].text())
        self.assertTrue(rail.names_action.isChecked())
        heads = [w for w in rail.group_lines if isinstance(w, QLabel)]
        self.assertTrue(heads)
        self.assertTrue(all(not h.isHidden() for h in heads))
        rail.set_expanded(False, animate=False)
        self.assertEqual(rail.width(), narrow)
        self.assertEqual(rail.buttons["tasks"].text(), "")
        self.assertTrue(all(h.isHidden() for h in heads))
        self.assertEqual(seen, [True, False])


class CountToTest(unittest.TestCase):
    def test_counts_whole_numbers_and_keeps_the_format(self):
        label = QLabel("–")
        label.show()
        motion.count_to(label, "1.234 Aufrufe")
        settle(motion.DATA_MS + 300)
        self.assertEqual(label.text(), "1.234 Aufrufe")
        motion.count_to(label, "1,5k")            # a decimal is just set
        self.assertEqual(label.text(), "1,5k")

    def test_hidden_label_is_set_at_once(self):
        label = QLabel()
        motion.count_to(label, "42 %")
        self.assertEqual(label.text(), "42 %")


class SqueezeTitleTest(unittest.TestCase):
    def test_title_gets_smaller_while_the_list_scrolls(self):
        page = FeaturePage("Aufgaben", "Untertitel")
        items = QListWidget()
        items.addItems([f"Zeile {i}" for i in range(300)])
        page.body.addWidget(items, 1)
        page.resize(900, 800)
        page.show()
        settle(100)
        bar = items.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.assertIn(f"{FeaturePage.SMALL_TITLE_PX}px", page.title_label.styleSheet())
        self.assertTrue(page.subtitle_label.isHidden())
        bar.setValue(0)
        self.assertEqual(page.title_label.styleSheet(), "")
        self.assertFalse(page.subtitle_label.isHidden())


if __name__ == "__main__":
    unittest.main()
