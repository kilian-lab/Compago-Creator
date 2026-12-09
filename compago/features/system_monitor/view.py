"""System feature: the detailed PC monitor. Every number is a real reading.

Uses the shell's monitors (CPU/RAM/disk every second, GPU via nvidia-smi, processes in a
background thread, network). They only run while Home or this page is visible.
- Top: CPU, GPU, RAM, network with a 2-minute history graph each.
- Middle: every CPU core, all drives with read/write speed, system information.
- Bottom: all programs (grouped like Task Manager), searchable and sortable.
- "Bericht exportieren" saves a plain-text report; the interval can be 1, 2 or 5 s.
"""

from collections import deque

import psutil
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QLineEdit,
                               QProgressBar, QScrollArea, QTableWidget, QTableWidgetItem,
                               QHeaderView, QVBoxLayout, QWidget)

from ...system import details
from ...system.network import format_rate
from ...ui import theme
from ...ui.widgets.common import Card, FeaturePage, button, de_number, label
from compago.i18n import tr

HISTORY = 120                 # samples (2 minutes at 1 s)
INTERVALS = [(1000, "1 s"), (2000, "2 s"), (5000, "5 s")]


class Sparkline(QWidget):
    """A small history graph: line + soft fill, 0 … max (or auto for rates)."""

    def __init__(self, maximum=100.0, color=None):
        super().__init__()
        self.values, self.maximum = [], maximum
        self.color = QColor(color or theme.ACCENT_HEX)
        self.setMinimumHeight(54)

    def set_values(self, values):
        self.values = list(values)
        self.update()

    def paintEvent(self, event):
        if len(self.values) < 2:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height() - 2
        top = self.maximum or max(max(self.values), 1.0)
        step = w / (HISTORY - 1)
        start = w - step * (len(self.values) - 1)
        points = [QPointF(start + i * step, h - min(v / top, 1.0) * (h - 2) + 1)
                  for i, v in enumerate(self.values)]
        path = QPainterPath(points[0])
        for pt in points[1:]:
            path.lineTo(pt)
        fill = QPainterPath(path)
        fill.lineTo(points[-1].x(), h + 1)
        fill.lineTo(points[0].x(), h + 1)
        soft = QColor(self.color)
        soft.setAlpha(36)
        p.fillPath(fill, soft)
        p.setPen(QPen(self.color, 1.6))
        p.drawPath(path)
        p.end()


class MetricCard(Card):
    def __init__(self, title, maximum=100.0, color=None):
        super().__init__(title)
        self.value = label("–", "bigName")
        self.detail = label("", "rowMeta", wrap=True)
        self.graph = Sparkline(maximum, color)
        self.body.addWidget(self.value)
        self.body.addWidget(self.detail)
        self.body.addWidget(self.graph)


class SystemView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("System"), tr("Was dein PC gerade macht – alles echte Messwerte. Läuft nur, "
                                   "solange diese Seite oder Home offen ist."))
        self._db = db_path
        self.monitor = self.gpu_monitor = self.process_monitor = self.network_monitor = None
        self.history = {k: deque(maxlen=HISTORY) for k in ("cpu", "gpu", "ram", "down", "up")}
        self.disk_rate = details.DiskRate()
        self.processes = []
        self.gpu = None
        self.cpu = details.cpu_info()

        content = QWidget()
        col = QVBoxLayout(content)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(16)

        bar = QHBoxLayout()
        self.uptime = label("", "rowMeta")
        bar.addWidget(self.uptime)
        self._own = psutil.Process()
        self._own.cpu_percent(None)             # the first call only starts the measurement
        self.own_usage = label("", "rowMeta")
        bar.addWidget(self.own_usage)
        bar.addStretch()
        bar.addWidget(label(tr("Intervall"), "muted"))
        self.interval = QComboBox()
        for ms, text in INTERVALS:
            self.interval.addItem(text, ms)
        self.interval.currentIndexChanged.connect(self._set_interval)
        bar.addWidget(self.interval)
        export = button(tr("Bericht exportieren"), "ghostButton")
        export.clicked.connect(self.export_report)
        bar.addWidget(export)
        col.addLayout(bar)

        top = QHBoxLayout()
        top.setSpacing(16)
        self.cards = {
            "cpu": MetricCard("CPU"),
            "gpu": MetricCard("GPU"),
            "ram": MetricCard("RAM", color=theme.SECONDARY_HEX),
            "net": MetricCard(tr("Netzwerk"), maximum=0, color="#8FD3F0"),
        }
        for card in self.cards.values():
            top.addWidget(card, 1)
        col.addLayout(top)

        middle = QHBoxLayout()
        middle.setSpacing(16)
        self.cores_card = Card(tr("Kerne"))
        self.cores_grid = QGridLayout()
        self.cores_grid.setSpacing(6)
        self.cores_card.body.addLayout(self.cores_grid)
        self.core_bars = []
        middle.addWidget(self.cores_card, 2)
        self.disks_card = Card(tr("Laufwerke"))
        self.disk_io = label("", "rowMeta")
        self.disks_card.body.addWidget(self.disk_io)
        self.disk_rows = QVBoxLayout()
        self.disks_card.body.addLayout(self.disk_rows)
        middle.addWidget(self.disks_card, 2)
        self.info_card = Card("Info")
        self.info_text = label("", "bodyText", wrap=True)
        self.info_card.body.addWidget(self.info_text)
        middle.addWidget(self.info_card, 2)
        col.addLayout(middle)

        procs = Card(tr("Prozesse"))
        self.proc_search = QLineEdit()
        self.proc_search.setObjectName("inlineEdit")
        self.proc_search.setPlaceholderText(tr("Prozess suchen …"))
        self.proc_search.textChanged.connect(lambda _: self._fill_processes())
        procs.header.addWidget(self.proc_search)
        self.table = QTableWidget(0, 3)
        self.table.setObjectName("procTable")
        self.table.setHorizontalHeaderLabels([tr("Programm"), tr("CPU %"), tr("RAM GB")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.sortItems(1, Qt.DescendingOrder)      # busiest first, like Task Manager
        self.table.setMinimumHeight(260)
        procs.body.addWidget(self.table)
        col.addWidget(procs)

        scroll = QScrollArea()
        scroll.setObjectName("plain")
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        self.body.addWidget(scroll, 1)

        self.timer = QTimer(self)                 # cores, disks, uptime (own, cheap readings)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.sample)
        self._fill_info()

    # ------------------------------------------------------------------ wiring
    def attach_monitors(self, monitor, gpu_monitor, process_monitor, network_monitor):
        """Called by the shell: use its monitors instead of starting new ones."""
        self.monitor, self.gpu_monitor = monitor, gpu_monitor
        self.process_monitor, self.network_monitor = process_monitor, network_monitor
        monitor.updated.connect(self.on_stats)
        gpu_monitor.updated.connect(self.on_gpu)
        process_monitor.updated.connect(self.on_processes)
        if network_monitor is not None:
            network_monitor.updated.connect(self.on_network)

    def showEvent(self, event):
        super().showEvent(event)
        self.sample()
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        super().hideEvent(event)

    # ------------------------------------------------------------------ readings
    def on_stats(self, s):
        if not self.isVisible():
            return
        self.own_usage.setText(self._own_usage_text())
        self.history["cpu"].append(s["cpu"])
        self.history["ram"].append(s["ram_percent"])
        freq = self.cpu["freq"]
        clock = f" · {de_number(freq['current_mhz'] / 1000, 2)} GHz" if freq and freq.get("current_mhz") else ""
        self.cards["cpu"].value.setText(f"{s['cpu']:.0f} %")
        self.cards["cpu"].detail.setText(f"{self.cpu['model'] or 'CPU'}{clock}")
        self.cards["cpu"].graph.set_values(self.history["cpu"])
        self.cards["ram"].value.setText(f"{s['ram_percent']:.0f} %")
        self.cards["ram"].detail.setText(
            tr("{used} von {total} GB · {free} GB frei", used=de_number(s["ram_used_gb"]),
               total=de_number(s["ram_total_gb"], 0), free=de_number(s["ram_total_gb"] - s["ram_used_gb"])))
        self.cards["ram"].graph.set_values(self.history["ram"])

    def on_gpu(self, g):
        if not self.isVisible():
            return
        self.gpu = g
        card = self.cards["gpu"]
        if not g:
            card.value.setText("–")
            card.detail.setText(tr("Nicht verfügbar (kein NVIDIA-Treiber mit nvidia-smi)"))
            return
        self.history["gpu"].append(g["util"])
        card.value.setText(f"{g['util']:.0f} %")
        temp = f" · {g['temp_c']:.0f} °C" if g.get("temp_c") is not None else ""
        extra = "".join(f" · {text}" for text in (
            f"{g['clock_mhz']:.0f} MHz" if g.get("clock_mhz") is not None else "",
            f"{g['power_w']:.0f} W" if g.get("power_w") is not None else "") if text)
        card.detail.setText(f"{g['name']}\nVRAM {de_number(g['mem_used_gb'])} / "
                            f"{de_number(g['mem_total_gb'], 0)} GB{temp}{extra}")
        card.graph.set_values(self.history["gpu"])

    def on_network(self, status):
        if not self.isVisible() or not status:
            return
        down, up = status.get("down") or 0, status.get("up") or 0
        self.history["down"].append(down)
        card = self.cards["net"]
        card.value.setText(f"▾ {format_rate(down)}")
        name = status.get("name") or (tr("Offline") if not status.get("connected", True) else "")
        card.detail.setText(f"▴ {format_rate(up)} · {name}")
        card.graph.set_values(self.history["down"])

    def on_processes(self, result):
        self.processes = result.get("all") or result.get("top") or []
        if self.isVisible():
            self._fill_processes()

    def sample(self):
        """Cores, drives and uptime (own timer while the page is visible)."""
        cores = details.per_core()
        if len(self.core_bars) != len(cores):
            self._build_cores(len(cores))
        for bar, value in zip(self.core_bars, cores):
            bar.setValue(round(value))
            bar.setToolTip(f"{value:.0f} %")
        rate = self.disk_rate.sample()
        if rate:
            self.disk_io.setText(tr("Lesen {read} · Schreiben {write}", read=details.format_bytes_rate(rate["read_bps"]),
                                    write=details.format_bytes_rate(rate["write_bps"])))
        self._fill_disks()
        self.uptime.setText(tr("Läuft seit {time}", time=details.format_uptime(details.uptime())))

    def export_report(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("Bericht speichern"), tr("Compago-Systembericht.txt"),
                                                  tr("Text (*.txt)"))
        if not path:
            return None
        stats = self.monitor.latest if self.monitor else None
        with open(path, "w", encoding="utf-8") as f:
            f.write(details.report(stats, self.gpu, self.processes))
        return path

    # ------------------------------------------------------------------ internals
    def _set_interval(self, _index=None):
        ms = self.interval.currentData()
        if self.monitor is not None:
            self.monitor._timer.setInterval(ms)
        self.timer.setInterval(ms)

    def _build_cores(self, n):
        while self.cores_grid.count():
            self.cores_grid.takeAt(0).widget().deleteLater()
        self.core_bars = []
        columns = 4 if n > 8 else 2
        for i in range(n):
            bar = QProgressBar()
            bar.setRange(0, 100)
            self.cores_grid.addWidget(label(f"{i + 1}", "dim"), i // columns, (i % columns) * 2)
            self.cores_grid.addWidget(bar, i // columns, (i % columns) * 2 + 1)
            self.core_bars.append(bar)

    def _fill_disks(self):
        while self.disk_rows.count():
            item = self.disk_rows.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for p in details.partitions():
            self.disk_rows.addWidget(label(f"{p['mount']}  " + tr("{free} GB frei von {total} GB", free=de_number(p["free_gb"], 0),
                                                                    total=de_number(p["total_gb"], 0)), "rowMeta"))
            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(round(p["percent"]))
            self.disk_rows.addWidget(bar)

    def _own_usage_text(self):
        """What Compago itself uses (CPU as a share of the whole PC, like the task manager)."""
        try:
            cpu = self._own.cpu_percent(None) / (psutil.cpu_count() or 1)
            ram = self._own.memory_info().rss / 1e6
        except psutil.Error:
            return ""
        return "·  " + tr("Compago selbst: {cpu} % CPU, {ram} MB RAM", cpu=de_number(cpu), ram=de_number(ram, 0))

    def _fill_info(self):
        info = details.system_info()
        mem = details.memory()
        self.info_text.setText(
            f"{info['os']}\n{self.cpu['model'] or tr('CPU unbekannt')}\n"
            + tr("{cores} Kerne · {threads} Threads", cores=self.cpu["cores"], threads=self.cpu["threads"]) + "\n"
            + f"{de_number(mem['total_gb'], 0)} GB RAM\n"
            + tr("Gestartet {when}", when=f"{info['boot']:%d.%m. %H:%M}") + "\n"
            + tr("Temperatur der CPU: Windows liefert keinen verlässlichen Wert."))

    def _fill_processes(self):
        query = self.proc_search.text().strip().lower()
        rows = [p for p in self.processes if query in p["name"].lower()]
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for r, p in enumerate(rows):
            name = QTableWidgetItem(p["name"])
            cpu = QTableWidgetItem()
            cpu.setData(Qt.DisplayRole, round(p["cpu"], 1))
            ram = QTableWidgetItem()
            ram.setData(Qt.DisplayRole, round(p["ram_gb"], 2))
            for c, item in enumerate((name, cpu, ram)):
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        self.info_label.setText(tr("{n} Programme", n=len(self.processes)))
