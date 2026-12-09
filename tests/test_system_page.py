"""Phase 12: System Monitor page (real readings, so values are only checked for shape)."""

import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt                                       # noqa: E402

from compago.system import details, processes                       # noqa: E402
from compago.storage import profile_store                           # noqa: E402
from compago.ui.main_window import MainWindow                       # noqa: E402
from compago.ui.qt import application                               # noqa: E402

app = application()


class DetailsTest(unittest.TestCase):
    def test_readings_have_the_right_shape(self):
        info = details.cpu_info()
        self.assertGreaterEqual(info["threads"], 1)
        self.assertEqual(len(details.per_core()), info["threads"])
        mem = details.memory()
        self.assertGreater(mem["total_gb"], 0)
        self.assertTrue(any(p["total_gb"] > 0 for p in details.partitions()))
        rate = details.DiskRate()
        self.assertIsNone(rate.sample(now=0.0))                         # first call: no rate yet
        second = rate.sample(now=1.0)
        self.assertTrue(second is None or second["read_bps"] >= 0)
        self.assertGreater(details.uptime().total_seconds(), 0)

    def test_formatting_and_report(self):
        self.assertEqual(details.format_uptime(timedelta(days=1, hours=2, minutes=5)), "1 T. 2 Std. 5 Min.")
        self.assertEqual(details.format_bytes_rate(2_500_000), "2,5 MB/s")
        self.assertEqual(details.format_bytes_rate(None), "–")
        text = details.report({"cpu": 12.0}, None, [{"name": "obs64", "cpu": 3.5, "ram_gb": 0.4}])
        self.assertIn("CPU-Auslastung: 12 %", text)
        self.assertIn("GPU: nicht verfügbar", text)
        self.assertIn("obs64: 3.5 %", text)

    def test_process_scan_has_full_list(self):
        result = processes.scan()
        self.assertLessEqual(len(result["top"]), 4)
        self.assertGreaterEqual(len(result["all"]), len(result["top"]))


class SystemPageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.db = Path(self._tmp.name) / "sys.db"
        profile_store.save_profile("Sam", "Kreativ", "Mehr Videos", self.db)
        self.window = MainWindow(db_path=self.db)
        self.window.show()
        self.shell, self.page = self.window.shell, self.window.pages["system"]

    def tearDown(self):
        self.window.close()
        self._tmp.cleanup()

    def test_live_while_visible_and_report(self):
        self.window.home.system.clicked.emit()                          # Home card opens the page
        self.assertEqual(self.shell.current_key(), "system")
        self.assertTrue(self.shell.monitor._timer.isActive())           # readings run here too
        self.shell.monitor.sample()
        self.assertTrue(self.page.cards["cpu"].value.text().endswith("%"))
        self.assertEqual(len(self.page.core_bars), details.cpu_info()["threads"])
        self.page.on_processes({"all": [{"name": "obs64", "cpu": 5.0, "ram_gb": 0.5},
                                        {"name": "Resolve", "cpu": 20.0, "ram_gb": 2.0}]})
        self.assertEqual(self.page.table.item(0, 0).text(), "Resolve")  # busiest first
        self.page.proc_search.setText("obs")
        self.assertEqual(self.page.table.rowCount(), 1)
        out = self.page.export_report(str(Path(self._tmp.name) / "report.txt"))
        self.assertIn("Systembericht", Path(out).read_text(encoding="utf-8"))
        self.page.interval.setCurrentIndex(2)
        self.assertEqual(self.shell.monitor._timer.interval(), 5000)
        self.shell.show_view("tasks")
        self.assertFalse(self.shell.monitor._timer.isActive())          # paused elsewhere


if __name__ == "__main__":
    unittest.main()
