"""Phase 62: "Videoschnitt" on the Integrations page – which editing program gets the recordings."""

import sys

from PySide6.QtWidgets import QComboBox, QFileDialog, QHBoxLayout

from ...integrations import editors
from ...ui.widgets.common import Card, button, label
from compago.i18n import tr


class EditorCard(Card):
    def __init__(self, db_path=None, parent=None, roots=None):
        super().__init__(tr("Videoschnitt"), parent)
        self._db, self._roots = db_path, roots
        self.body.addWidget(label(tr("Compago schneidet nicht selbst, sondern gibt deine Aufnahmen an dein "
                                     "Schnittprogramm weiter: „Schneiden“ auf der OBS-Karte öffnet die letzte Aufnahme "
                                     "dort."), "rowMeta", wrap=True))
        row = QHBoxLayout()
        row.setSpacing(8)
        self.box = QComboBox()
        self.box.activated.connect(lambda _: self._chosen())
        pick = button(tr("Anderes Programm …"), "ghostButton", tr("Eine .exe auswählen, z. B. ein Schnittprogramm, "
                                                                 "das Compago nicht kennt"))
        pick.clicked.connect(lambda: self.pick_program())
        row.addWidget(self.box, 1)
        row.addWidget(pick)
        self.body.addLayout(row)
        self.status = label("", "dim", wrap=True)
        self.body.addWidget(self.status)
        self.fill()

    def fill(self):
        options = editors.choices(self._db, self._roots)
        current = editors.chosen(self._db, self._roots)
        self.box.clear()
        for editor_id, name, _, _ in options:
            self.box.addItem(name, editor_id)
        self.box.setVisible(bool(options))
        if current:
            self.box.setCurrentIndex(max(0, self.box.findData(current[0])))
            how = (tr("öffnet die Datei direkt") if current[3]
                   else tr("startet, die Datei liegt markiert im Explorer zum Hineinziehen"))
            self.status.setText(tr("{n} gefunden. {editor} {how}.", n=len(options), editor=current[1], how=how))
        else:
            self.status.setText(tr("Kein Schnittprogramm gefunden. Kostenlos sind z. B. DaVinci Resolve, CapCut "
                                   "oder Shotcut – oder oben ein anderes Programm wählen."))

    def _chosen(self):
        editors.choose(self.box.currentData(), self._db)
        self.fill()

    def pick_program(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, tr("Schnittprogramm wählen"), "", tr("Programme (*.exe)") if sys.platform == "win32" else "")
        if not path:
            return False
        try:
            editors.set_custom(path, self._db)
        except ValueError:
            self.status.setText(tr("Das ist kein Programm (.exe)."))
            return False
        self.fill()
        return True
