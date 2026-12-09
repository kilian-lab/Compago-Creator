"""Mitteilungen feature: every reminder and alert in one place, plus the settings.

- Ungelesen / Alle, filter by category, "Alle gelesen", "Gelesene ausblenden".
- Click a notification: marks it read and opens what it is about.
- Right side: which categories create notifications, toast in the window, desktop pop-ups.
"""

from datetime import datetime

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QFrame, QHBoxLayout,
                               QVBoxLayout)

from ...storage import notification_store as store
from ...ui.widgets.common import (Card, ElidedLabel, FeaturePage, button, clear_list, label,
                                  scroll_list)
from compago.i18n import tr

EMPTY = {"ungelesen": tr("Alles gelesen. Neue Erinnerungen erscheinen hier und unten rechts."),
         "alle": tr("Noch keine Mitteilungen.")}


class NotificationRow(QFrame):
    def __init__(self, row, on_click):
        super().__init__()
        self.setObjectName("itemRow")
        self.row = row
        self.setProperty("selected", row["read_at"] is None)      # unread rows are brighter
        line = QHBoxLayout(self)
        line.setContentsMargins(12, 8, 12, 8)
        line.setSpacing(12)
        cat = label(store.CATEGORY_LABEL.get(row["category"], row["category"]), "rowMeta")
        cat.setFixedWidth(88)
        line.addWidget(cat, alignment=Qt.AlignTop)
        col = QVBoxLayout()
        col.setSpacing(2)
        col.addWidget(ElidedLabel(row["title"], "rowTitle"))
        local = datetime.fromisoformat(row["created_at"]).astimezone()
        stamp = local.strftime("%d.%m. %H:%M")
        col.addWidget(ElidedLabel(f"{row['body']}   ·   {stamp}", "rowMeta"))
        line.addLayout(col, 1)
        if row["read_at"] is None:
            line.addWidget(label("neu", "priority"), alignment=Qt.AlignTop)
        self.setCursor(Qt.PointingHandCursor)
        self._on_click = on_click

    def mouseReleaseEvent(self, event):
        self._on_click(self.row)


class NotificationsView(FeaturePage):
    unread_changed = Signal(int)

    def __init__(self, db_path=None):
        super().__init__(tr("Mitteilungen"), tr("Erinnerungen an Termine, fällige Aufgaben, nahe Deadlines und "
                                         "System-Warnungen. Klick öffnet, was gemeint ist."))
        self._db = db_path
        self.mode = "ungelesen"
        self.rows = {}
        row = QHBoxLayout()
        row.setSpacing(16)

        card = Card(tr("Mitteilungen"))
        bar = QHBoxLayout()
        group = QButtonGroup(self)
        self.mode_buttons = {}
        for key, text in (("ungelesen", tr("Ungelesen")), ("alle", tr("Alle"))):
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(90)
            chip.clicked.connect(lambda checked=False, k=key: self.set_mode(k))
            group.addButton(chip)
            bar.addWidget(chip)
            self.mode_buttons[key] = chip
        self.mode_buttons["ungelesen"].setChecked(True)
        self.category = QComboBox()
        self.category.addItem(tr("Alle Kategorien"), None)
        for key, text in store.CATEGORIES:
            self.category.addItem(text, key)
        self.category.currentIndexChanged.connect(lambda _: self.refresh())
        bar.addWidget(self.category)
        bar.addStretch()
        read_all = button(tr("Alle gelesen"), "ghostButton")
        read_all.clicked.connect(self.mark_all_read)
        clear = button(tr("Gelesene ausblenden"), "ghostButton")
        clear.clicked.connect(self.clear_read)
        bar.addWidget(read_all)
        bar.addWidget(clear)
        card.body.addLayout(bar)
        self.scroll, self.list_layout = scroll_list()
        card.body.addWidget(self.scroll, 1)
        card.setMaximumWidth(900)
        row.addWidget(card, 3)

        settings = Card(tr("Einstellungen"))
        settings.setFixedWidth(330)
        self.pref_boxes = {}
        prefs = store.prefs(db_path)
        settings.body.addWidget(label(tr("Mitteilungen erstellen für"), "muted"))
        for key, text in store.CATEGORIES:
            box = QCheckBox(text)
            box.setChecked(prefs[key])
            box.toggled.connect(lambda on, k=key: store.set_pref(k, on, self._db))
            settings.body.addWidget(box)
            self.pref_boxes[key] = box
        settings.body.addSpacing(8)
        settings.body.addWidget(label(tr("Anzeigen"), "muted"))
        for key, text in (("toast", tr("Kleine Karte im Fenster")),
                          ("desktop", tr("Windows-Benachrichtigung (optional)"))):
            box = QCheckBox(text)
            box.setChecked(prefs[key])
            box.toggled.connect(lambda on, k=key: store.set_pref(k, on, self._db))
            settings.body.addWidget(box)
            self.pref_boxes[key] = box
        settings.body.addWidget(label(tr("Erinnerungen stellst du pro Termin im Kalender ein. Aufgaben "
                                      "melden sich am Fälligkeitstag, Projekte 3 Tage vor der Deadline."),
                                      "dim", wrap=True))
        settings.body.addStretch()
        row.addWidget(settings)
        row.addStretch(1)
        self.body.addLayout(row, 1)
        self.refresh()

    # --- public ----------------------------------------------------------------------
    def set_mode(self, mode):
        self.mode = mode
        self.mode_buttons[mode].setChecked(True)
        self.refresh()

    def refresh(self):
        clear_list(self.list_layout)
        self.rows = {}
        items = store.list_notifications(self._db, unread_only=self.mode == "ungelesen",
                                         category=self.category.currentData())
        if not items:
            self.list_layout.insertWidget(0, label(EMPTY[self.mode], "dim"))
        for item in items:
            row = NotificationRow(item, self.activate)
            self.list_layout.insertWidget(self.list_layout.count() - 1, row)
            self.rows[item["id"]] = row
        unread = store.unread_count(self._db)
        self.info_label.setText(tr("{n} ungelesen", n=unread) if unread else tr("Alles gelesen"))
        self.unread_changed.emit(unread)

    def activate(self, row):
        """Mark read and open the item it is about."""
        store.mark_read(row["id"], self._db)
        self.refresh()
        if row.get("item_type") and row.get("item_id"):
            self.open_requested.emit(row["item_type"], row["item_id"])

    def mark_all_read(self):
        store.mark_all_read(self._db)
        self.refresh()

    def clear_read(self):
        store.clear_read(self._db)
        self.refresh()

    def open_item(self, notification_id):
        self.set_mode("alle")
