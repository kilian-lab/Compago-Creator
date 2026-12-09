"""Tiles for files: pictures show themselves, everything else its kind.

Only the tiles on screen are loaded (in the background), so folders with thousands of
photos open quickly. Reads the files only; nothing is written next to them.
"""

from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QListView, QListWidget, QListWidgetItem

from ...core import files as rules
from ...ui import theme
from ...ui.widgets.thumbs import ThumbLoader
from compago.i18n import tr

TILE = 150


def tile(text, pix=None):
    """A square tile: the picture centred, or a glass card with a word."""
    out = QPixmap(TILE, TILE)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.Antialiasing)
    if pix is None:
        p.setPen(theme.ink(40))
        p.setBrush(theme.ink(12))
        p.drawRoundedRect(QRectF(8, 8, TILE - 16, TILE - 16), 14, 14)
        p.setPen(QColor(theme.MUTED_HEX))
        p.drawText(QRectF(12, 12, TILE - 24, TILE - 24), Qt.AlignCenter | Qt.TextWordWrap, text)
    else:
        p.drawPixmap((TILE - pix.width()) // 2, (TILE - pix.height()) // 2, pix)
    p.end()
    return QIcon(out)


class Gallery(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("itemList")
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setUniformItemSizes(True)
        self.setIconSize(QSize(TILE, TILE))
        self.setGridSize(QSize(TILE + 18, TILE + 40))
        self.setTextElideMode(Qt.ElideMiddle)
        self.entries, self._rows, self._blank = [], {}, {}
        self.loader = ThumbLoader(TILE, parent=self)
        self.loader.ready.connect(self._ready)
        loader = self.loader
        self.destroyed.connect(lambda *_: setattr(loader, "stopped", True))
        self._wait = QTimer(self)                     # collect scroll events, then load
        self._wait.setSingleShot(True)
        self._wait.setInterval(60)
        self._wait.timeout.connect(self.load_visible)
        self.verticalScrollBar().valueChanged.connect(lambda _: self._wait.start())

    def set_entries(self, entries):
        self.loader.cancel()
        self.blockSignals(True)
        self.clear()
        self.entries = entries
        self._rows = {e["path"]: i for i, e in enumerate(entries)}
        for e in entries:
            kind = tr("Ordner") if e["is_dir"] else e["category"]
            if kind not in self._blank:
                self._blank[kind] = tile(tr(kind))
            item = QListWidgetItem(self._blank[kind], e["name"])
            item.setToolTip(e["path"])
            self.addItem(item)
        self.blockSignals(False)
        self._wait.start()

    def visible_rows(self):
        area = self.viewport().rect().adjusted(0, -TILE, 0, TILE)       # one row ahead
        return [i for i in range(self.count())
                if self.visualItemRect(self.item(i)).intersects(area)]

    def load_visible(self):
        if not self.isVisible():
            return
        for i in self.visible_rows():
            e = self.entries[i]
            if e["is_dir"] or Path(e["path"]).suffix.lower() not in rules.IMAGE_PREVIEW:
                continue
            pix = self.loader.request(e["path"], e.get("modified"))
            if pix is not None:
                self._ready(e["path"], pix)

    def _ready(self, path, pix):
        row = self._rows.get(path)
        if row is not None and pix is not None and row < self.count():
            self.item(row).setIcon(tile("", pix))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._wait.start()

    def showEvent(self, event):
        super().showEvent(event)
        self._wait.start()
