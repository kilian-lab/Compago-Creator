"""v0.67.1: pages fit a window snapped to a third of a Full-HD screen (640 px wide)."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint                                     # noqa: E402
from PySide6.QtWidgets import (QHBoxLayout, QPushButton, QScrollArea,  # noqa: E402
                               QVBoxLayout, QWidget)

from compago.ui.qt import application                                 # noqa: E402
from compago.ui.widgets.common import (Card, FeaturePage, FlowRow,     # noqa: E402
                                       reflow)

app = application()


def _wait(ms=60):
    from PySide6.QtCore import QEventLoop, QTimer
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FlowRowTest(unittest.TestCase):
    def _row(self, n=8):
        host = QWidget()
        flow = FlowRow(host, spacing=6)
        buttons = [QPushButton(f"Filter {i}") for i in range(n)]
        for b in buttons:
            flow.addWidget(b)
        return host, flow, buttons

    def test_one_line_when_it_fits(self):
        host, _flow, buttons = self._row(3)
        host.resize(900, 100)
        host.show()
        _wait()
        self.assertEqual(len({b.y() for b in buttons}), 1)

    def test_wraps_when_narrow(self):
        host, flow, buttons = self._row(8)
        host.resize(260, 400)
        host.show()
        _wait()
        self.assertGreater(len({b.y() for b in buttons}), 1)
        for b in buttons:
            self.assertLessEqual(b.geometry().right(), 260)
        self.assertGreater(flow.heightForWidth(260), buttons[0].height() * 2)


class ReflowTest(unittest.TestCase):
    def test_chip_row_becomes_a_flow_row(self):
        root = QWidget()
        col = QVBoxLayout(root)
        row = QHBoxLayout()
        for i in range(9):
            row.addWidget(QPushButton(f"Kategorie {i}"))
        row.addStretch()
        col.addLayout(row)
        reflow(col, True, 400)
        self.assertIsInstance(col.itemAt(0).layout(), FlowRow)

    def test_panels_stack_and_come_back(self):
        root = QWidget()
        col = QVBoxLayout(root)
        row = QHBoxLayout()
        left, right = Card("Links"), Card("Rechts")
        left.body.addWidget(QScrollArea())             # a list: a tall panel
        row.addWidget(left)
        row.addWidget(right)
        col.addLayout(row)
        reflow(col, True, 400)
        self.assertEqual(row.direction(), QHBoxLayout.TopToBottom)
        reflow(col, False, 1200)
        self.assertEqual(row.direction(), QHBoxLayout.LeftToRight)


class MainWindowTest(unittest.TestCase):
    def test_minimum_width_allows_snap_in_thirds(self):
        from compago.ui.main_window import MainWindow
        import tempfile
        path = os.path.join(tempfile.mkdtemp(), "t.db")
        w = MainWindow(db_path=path)
        try:
            self.assertLessEqual(w.minimumWidth(), 640)
        finally:
            w.close()
            w.deleteLater()

    def test_feature_page_fits_640(self):
        page = FeaturePage("Seite", "Untertitel")
        row = QHBoxLayout()
        for i in range(7):
            row.addWidget(QPushButton(f"Filter Nummer {i}"))
        page.body.addLayout(row)
        page.resize(560, 700)
        page.show()
        _wait(120)
        for b in page.findChildren(QPushButton):
            right = b.mapTo(page, QPoint(b.width(), 0)).x()
            self.assertLessEqual(right, 560, b.text())
        page.resize(1300, 700)
        _wait(120)
        self.assertEqual(len({b.y() for b in page.findChildren(QPushButton)}), 1)


if __name__ == "__main__":
    unittest.main()
