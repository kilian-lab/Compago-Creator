"""SYSTEM card: three ring gauges (CPU, GPU, RAM), GPU temperature, free space on C:,
and a network row (Wi-Fi / LAN / Offline with live ↓/↑ speed)."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout

from ...system.monitor import system_drive
from ...system.network import format_link, format_rate
from .. import theme
from ..widgets.common import Card, ElidedLabel, label
from .net_icon import NetIcon
from .ring import Ring
from compago.i18n import tr


class SystemCard(Card):
    clicked = Signal()

    def __init__(self, monitor, gpu_monitor, network_monitor=None):
        super().__init__(tr("System"))
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Klick: System-Monitor mit allen Details"))
        self.title_label.setObjectName("sectionLabel")
        self.body.setContentsMargins(20, 20, 20, 20)

        row = QHBoxLayout()
        row.setSpacing(16)
        self.rings = {}
        for key, text, color in (("cpu", "CPU", theme.ACCENT), ("gpu", "GPU", theme.ACCENT),
                                 ("ram", "RAM", theme.SECONDARY)):
            col = QVBoxLayout()
            col.setSpacing(6)
            ring = Ring(color)
            col.addWidget(ring, alignment=Qt.AlignHCenter)
            col.addWidget(label(text, "ringLabel"), alignment=Qt.AlignHCenter)
            row.addLayout(col)
            self.rings[key] = ring
        row.addSpacing(8)

        facts = QVBoxLayout()
        facts.setSpacing(6)
        facts.addStretch()
        self.temp_label = label(tr("Temperatur –"), "muted")
        self.disk_label = label(f"{system_drive()[:2]} –", "muted")
        self.gpu_name_label = label("", "dim")
        for w in (self.temp_label, self.disk_label, self.gpu_name_label):
            facts.addWidget(w)
        facts.addStretch()
        row.addLayout(facts, 1)
        self.body.addLayout(row)
        self.body.addStretch()

        # --- network row: icon · name · detail ............ ↓ down  ↑ up
        line = QFrame()
        line.setObjectName("divider")
        self.body.addWidget(line)
        net = QHBoxLayout()
        net.setContentsMargins(0, 4, 0, 0)
        net.setSpacing(10)
        self.net_icon = NetIcon()
        self.net_name = ElidedLabel(tr("Netzwerk …"), "netName")
        self.net_detail = label("", "dim")
        self.net_speed = label("", "netSpeed")
        net.addWidget(self.net_icon, alignment=Qt.AlignVCenter)
        net.addWidget(self.net_name, 1)
        net.addWidget(self.net_detail)
        net.addSpacing(6)
        net.addWidget(self.net_speed)
        self.body.addLayout(net)

        monitor.updated.connect(self._show_system)
        gpu_monitor.updated.connect(self._show_gpu)
        if network_monitor is not None:
            network_monitor.updated.connect(self.show_network)
        if not gpu_monitor.available:
            self.gpu_name_label.setText(tr("GPU: nicht verfügbar"))

    def show_network(self, status):
        """status from system.network: kind wifi/lan/offline, name, signal, link_mbps, down, up."""
        kind = status["kind"]
        offline = kind == "offline"
        self.net_icon.set_status(kind, status.get("signal"))
        self.net_name.setText(status["name"])
        if kind == "wifi":
            parts = [f"{status['signal']} %" if status.get("signal") is not None else "",
                     format_link(status.get("link_mbps"))]
            self.net_detail.setText(" · ".join(p for p in parts if p))
        elif kind == "lan":
            self.net_detail.setText(format_link(status.get("link_mbps")))
        else:
            self.net_detail.setText(tr("keine Verbindung"))
        self.net_speed.setText(
            # ▾ ▴ instead of ↓ ↑: Windows paints the arrows as colour emoji
            "" if offline else f"▾ {format_rate(status.get('down'))}   ▴ {format_rate(status.get('up'))}")
        if self.net_name.property("offline") != offline:
            self.net_name.setProperty("offline", offline)     # greyed via stylesheet
            self.net_name.style().unpolish(self.net_name)
            self.net_name.style().polish(self.net_name)

    def _show_system(self, s):
        self.rings["cpu"].set_value(s["cpu"])
        self.rings["ram"].set_value(s["ram_percent"])
        self.disk_label.setText(f"{system_drive()[:2]} " + tr("{n} GB frei", n=f"{s['disk_free_gb']:.0f}"))

    def _show_gpu(self, s):
        if s is None:
            self.rings["gpu"].set_value(None)
            self.temp_label.setText(tr("Temperatur –"))
            return
        self.rings["gpu"].set_value(s["util"])
        temp = s.get("temp_c")
        # Windows offers no reliable CPU temperature; this is the GPU's own sensor.
        self.temp_label.setText(f"GPU {temp:.0f} °C" if temp is not None else tr("Temperatur –"))
        self.gpu_name_label.setText(s["name"].replace("NVIDIA ", "").replace("GeForce ", ""))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
