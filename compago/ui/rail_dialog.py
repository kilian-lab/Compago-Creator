"""'Leiste anpassen': show/hide features, drag to reorder, pin favourites to the top."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QHBoxLayout, QListWidget, QListWidgetItem

from ..core import navigation
from .widgets.common import button, label
from .widgets.forms import FormDialog
from compago.i18n import tr

PIN = "★ "


class RailDialog(FormDialog):
    def __init__(self, features, prefs, parent=None):
        super().__init__(tr("Leiste anpassen"), parent, width=380)
        self._titles = {f.id: f.title for f in features}
        p = navigation.clean(prefs, [f.id for f in features])
        self.add_row("", label(tr("Haken = sichtbar. Ziehen = Reihenfolge. ★ = oben angeheftet. Ausgeblendetes "
                               "bleibt über Strg+K erreichbar."), "dim", wrap=True))
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.setMinimumHeight(380)
        pinned = set(p["pinned"])
        for fid in p["order"]:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, fid)
            item.setData(Qt.UserRole + 1, fid in pinned)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
            item.setCheckState(Qt.Unchecked if fid in p["hidden"] else Qt.Checked)
            self.list.addItem(item)
            self._label(item)
        self.add_row("", self.list)
        row = QHBoxLayout()
        pin = button(tr("★ Anheften / lösen"), "ghostButton")
        pin.clicked.connect(self.toggle_pin)
        reset = button(tr("Zurücksetzen"), "ghostButton")
        reset.clicked.connect(self.reset)
        row.addWidget(pin)
        row.addWidget(reset)
        row.addStretch()
        self.layout_.addLayout(row)
        self.finish()

    def _label(self, item):
        fid = item.data(Qt.UserRole)
        item.setText((PIN if item.data(Qt.UserRole + 1) else "") + self._titles[fid])

    def toggle_pin(self, row=None):
        item = self.list.item(self.list.currentRow() if row is None else row)
        if item is not None:
            item.setData(Qt.UserRole + 1, not item.data(Qt.UserRole + 1))
            self._label(item)

    def reset(self):
        order = list(self._titles)
        self.list.clear()
        for fid in order:
            item = QListWidgetItem()
            item.setData(Qt.UserRole, fid)
            item.setData(Qt.UserRole + 1, False)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled)
            item.setCheckState(Qt.Checked)
            self.list.addItem(item)
            self._label(item)

    def prefs(self):
        items = [self.list.item(i) for i in range(self.list.count())]
        return {"order": [i.data(Qt.UserRole) for i in items],
                "hidden": [i.data(Qt.UserRole) for i in items if i.checkState() != Qt.Checked],
                "pinned": [i.data(Qt.UserRole) for i in items if i.data(Qt.UserRole + 1)]}
