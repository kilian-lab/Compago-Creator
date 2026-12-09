"""Channel statistics card. Not connected yet, so it says exactly that (no fake numbers)."""

from PySide6.QtCore import Qt

from .common import Card, label
from compago.i18n import tr


class ChannelCard(Card):
    def __init__(self, title=tr("Kanal")):
        super().__init__(title)
        self.body.addStretch()
        title = label(tr("Kanal noch nicht verbunden"), "bigMuted", wrap=True)
        title.setAlignment(Qt.AlignCenter)
        hint = label(tr("Statistiken erscheinen, sobald YouTube verbunden ist"), "dim", wrap=True)
        hint.setAlignment(Qt.AlignCenter)
        self.body.addWidget(title)
        self.body.addWidget(hint)
        self.body.addStretch()
