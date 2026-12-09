"""PROZESSE card: top 4 programs by CPU right now (name, CPU %, RAM)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout

from ..widgets.common import Card, ElidedLabel, de_number, label
from compago.i18n import tr

ROWS = 4


class ProcessesCard(Card):
    def __init__(self, process_monitor):
        super().__init__(tr("Prozesse"))
        self.title_label.setObjectName("sectionLabel")
        self.body.setContentsMargins(20, 20, 20, 20)
        self.body.setSpacing(0)
        self.setMinimumWidth(290)          # keep process names readable in narrow windows
        self.header.addWidget(label("CPU · RAM", "dim"))
        self.body.addSpacing(10)

        self.rows = []
        for n in range(ROWS):
            if n:
                line = QFrame()
                line.setObjectName("divider")
                self.body.addWidget(line)
            row = QHBoxLayout()
            row.setContentsMargins(0, 9, 0, 9)
            name = ElidedLabel(tr("Wird gelesen …") if n == 0 else "", "procName")
            cpu = label("", "procValue")
            ram = label("", "procValue")
            cpu.setFixedWidth(60)
            ram.setFixedWidth(80)
            cpu.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            ram.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            row.addWidget(name, 1)
            row.addWidget(cpu)
            row.addWidget(ram)
            self.body.addLayout(row)
            self.rows.append((name, cpu, ram))
        self.body.addStretch()
        process_monitor.updated.connect(self.show_processes)

    def show_processes(self, result):
        top = result.get("top", [])
        for n, (name, cpu, ram) in enumerate(self.rows):
            if n < len(top):
                p = top[n]
                name.setText(p["name"])
                cpu.setText(f"{de_number(p['cpu'])} %")
                ram.setText(f"{de_number(p['ram_gb'])} GB")
            else:
                name.setText("")
                cpu.setText("")
                ram.setText("")
