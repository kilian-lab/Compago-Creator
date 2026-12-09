"""Verlauf feature (time machine): what happened in the whole workspace, day by day.

Left: the activity log with filters; a double-click opens the item. Right: activity per day
and the milestones reached. Versions of a note are in Notizen (right-click → Versionen).
"""

from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem

from ...storage import activity_store
from ...storage.entities import LABEL
from ...ui.widgets.common import Card, FeaturePage
from ...ui.widgets.linking import ACTION
from compago.i18n import tr

PERIODS = [(7, tr("7 Tage")), (30, tr("30 Tage")), (365, tr("1 Jahr")), (None, tr("Alles"))]
MAX_SHOWN = 500


class HistoryView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("Verlauf"), tr("Was du wann angelegt, geändert und geschafft hast – über alle Bereiche. "
                                    "Doppelklick öffnet das Element."))
        self._db = db_path
        row = QHBoxLayout()
        row.setSpacing(16)
        card = Card(tr("Was passiert ist"))
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("inlineEdit")
        self.search.setPlaceholderText(tr("Suchen …"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(lambda _: self.refresh())
        tools.addWidget(self.search, 1)
        self.kind, self.period = QComboBox(), QComboBox()
        self.kind.addItem(tr("Alles"), None)
        for key, text in LABEL.items():
            self.kind.addItem(text, key)
        for days, text in PERIODS:
            self.period.addItem(text, days)
        self.period.setCurrentIndex(1)
        for box in (self.kind, self.period):
            box.currentIndexChanged.connect(lambda _: self.refresh())
            tools.addWidget(box)
        card.body.addLayout(tools)
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.itemDoubleClicked.connect(self._open)
        card.body.addWidget(self.list, 1)
        row.addWidget(card, 3)

        side = Card(tr("Aktivität pro Tag"))
        from ...ui.widgets.chart import Chart
        self.chart = Chart()
        side.body.addWidget(self.chart, 1)
        row2 = Card(tr("Meilensteine und Ziele"))
        self.milestones = QListWidget()
        self.milestones.setObjectName("itemList")
        row2.body.addWidget(self.milestones, 1)
        from PySide6.QtWidgets import QVBoxLayout
        col = QVBoxLayout()
        col.setSpacing(16)
        col.addWidget(side, 1)
        col.addWidget(row2, 1)
        row.addLayout(col, 2)
        self.body.addLayout(row, 1)
        self.refresh()

    def refresh(self):
        days = self.period.currentData()
        since = (date.today() - timedelta(days=days - 1)) if days else None
        rows = [a for a in activity_store.recent(100000, self.kind.currentData(), db_path=self._db)
                if since is None or activity_store.local_day(a["at"]) >= since.isoformat()]
        words = self.search.text().lower().split()
        rows = [a for a in rows if all(w in f"{a['title']} {a['detail']}".lower() for w in words)]
        self.rows = rows
        self.list.clear()
        self.entries, last = [], None
        for a in rows[:MAX_SHOWN]:
            day = activity_store.local_day(a["at"])
            if day != last:
                head = QListWidgetItem(f"{date.fromisoformat(day):%d.%m.%Y}")
                head.setFlags(Qt.NoItemFlags)
                self.list.addItem(head)
                self.entries.append(None)
                last = day
            detail = f"   ·   {a['detail']}" if a["detail"] else ""
            self.list.addItem(f"{activity_store.local_time(a['at'])[-5:]}   {tr(LABEL.get(a['item_type'], a['item_type']))} "
                              f"„{a['title']}“ {tr(ACTION.get(a['action'], a['action']))}{detail}")
            self.entries.append(a)
        if not rows:
            self.list.addItem(tr("In diesem Zeitraum ist nichts passiert."))
            self.list.item(0).setFlags(Qt.NoItemFlags)
        more = tr(" · die neuesten {n} gezeigt", n=MAX_SHOWN) if len(rows) > MAX_SHOWN else ""
        self.info_label.setText(tr("{n} Einträge", n=len(rows)) + more)

        span = min(days or 30, 60)
        per_day = {(date.today() - timedelta(days=i)).isoformat(): 0 for i in range(span - 1, -1, -1)}
        for a in rows:
            key = activity_store.local_day(a["at"])
            if key in per_day:
                per_day[key] += 1
        self.per_day = list(per_day.items())
        self.chart.set_data([self.per_day] if any(per_day.values()) else [], [tr("Einträge")], "bar")
        self.milestones.clear()
        for a in rows:
            if a["action"] in ("milestone", "achieved"):
                self.milestones.addItem(f"{activity_store.local_time(a['at'])}   {a['title']}")
        if not self.milestones.count():
            self.milestones.addItem(tr("Noch keiner in diesem Zeitraum."))

    def _open(self, item):
        a = self.entries[self.list.row(item)] if self.entries else None
        if a and a["action"] != "deleted" and a["item_id"]:
            self.open_requested.emit(a["item_type"], a["item_id"])
