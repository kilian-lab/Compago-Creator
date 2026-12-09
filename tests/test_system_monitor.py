"""Tests for the PC monitor (real psutil values) and the nvidia-smi parser."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402

from compago.system import gpu, monitor, processes  # noqa: E402

from compago.ui.qt import application  # noqa: E402

app = application()


class MonitorTest(unittest.TestCase):
    def test_read_stats_values_in_range(self):
        stats = monitor.read_stats()
        self.assertTrue(0 <= stats["cpu"] <= 100)
        self.assertTrue(0 <= stats["ram_percent"] <= 100)
        self.assertTrue(0 < stats["ram_used_gb"] <= stats["ram_total_gb"])
        self.assertTrue(0 <= stats["disk_free_gb"] <= stats["disk_total_gb"])
        self.assertTrue(0 <= stats["disk_percent"] <= 100)

    def test_history_keeps_last_60(self):
        mon = monitor.SystemMonitor()
        for _ in range(65):
            mon.sample()
        self.assertEqual(len(mon.history["cpu"]), monitor.HISTORY)
        self.assertIsNotNone(mon.latest)


class NvidiaSmiParserTest(unittest.TestCase):
    def test_parses_first_gpu(self):
        out = "11, 1024, 8192, 54, NVIDIA GeForce RTX 3060 Ti\r\n5, 10, 20, 40, Second GPU\r\n"
        stats = gpu.parse_nvidia_smi(out)
        self.assertEqual(stats["util"], 11.0)
        self.assertAlmostEqual(stats["mem_used_gb"], 1.0)
        self.assertAlmostEqual(stats["mem_total_gb"], 8.0)
        self.assertEqual(stats["temp_c"], 54.0)
        self.assertEqual(stats["name"], "NVIDIA GeForce RTX 3060 Ti")

    def test_missing_temperature_is_none(self):
        stats = gpu.parse_nvidia_smi("3, 100, 4096, [N/A], Some GPU")
        self.assertIsNone(stats["temp_c"])
        self.assertEqual(stats["util"], 3.0)

    def test_garbage_gives_none(self):
        self.assertIsNone(gpu.parse_nvidia_smi(""))
        self.assertIsNone(gpu.parse_nvidia_smi("NVIDIA-SMI has failed"))
        self.assertIsNone(gpu.parse_nvidia_smi("[N/A], 1, 2, 3, X"))


class ProcessGroupingTest(unittest.TestCase):
    def test_groups_by_name_ignores_idle_and_sorts(self):
        rows = [
            {"name": "System Idle Process", "cpu": 1400.0, "rss": 0},
            {"name": "chrome.exe", "cpu": 40.0, "rss": 2 * processes.GB},
            {"name": "chrome.exe", "cpu": 24.0, "rss": 1 * processes.GB},
            {"name": "obs64.exe", "cpu": 80.0, "rss": processes.GB // 2},
            {"name": "explorer.exe", "cpu": None, "rss": None},
            {"name": "Resolve.exe", "cpu": 8.0, "rss": 3 * processes.GB},
            {"name": "Code.exe", "cpu": 4.0, "rss": processes.GB},
        ]
        top = processes.group_processes(rows, cpu_count=16, limit=4)
        self.assertEqual([p["name"] for p in top], ["obs64", "chrome", "Resolve", "Code"])
        self.assertAlmostEqual(top[0]["cpu"], 5.0)          # 80 / 16 cores
        self.assertAlmostEqual(top[1]["cpu"], 4.0)          # (40 + 24) / 16
        self.assertAlmostEqual(top[1]["ram_gb"], 3.0)

    def test_real_scan_runs(self):
        result = processes.scan()
        self.assertLessEqual(len(result["top"]), 4)
        self.assertTrue(result["running_exes"])            # at least python itself
        for proc in result["top"]:
            self.assertGreaterEqual(proc["cpu"], 0)


if __name__ == "__main__":
    unittest.main()
