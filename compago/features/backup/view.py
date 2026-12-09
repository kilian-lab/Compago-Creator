"""Sicherung feature: backups of the whole Compago database, restore, health check.

- "Jetzt sichern" makes a copy in backups/ next to the database. Compago also makes one
  automatically on the first start of each day (the newest 14 are kept) and before every
  schema update.
- "Wiederherstellen" replaces today's data with the chosen copy, after asking. The state
  just before is saved first, so a restore can be undone with the same button.
- "Datenbank prüfen" runs SQLite's integrity check. "Kopie speichern unter …" exports a copy
  (e.g. to a USB stick). Everything stays on the PC.
"""

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox,
                               QVBoxLayout)

from ...storage import backup
from ...ui.widgets.common import Card, FeaturePage, button, de_number, label
from compago.i18n import tr


def _size(n):
    return f"{de_number(n / 1e6, 1)} MB" if n >= 1e5 else f"{de_number(n / 1e3, 0)} KB"


class BackupView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("Sicherung"), tr("Kopien deiner gesamten Compago-Daten – automatisch jeden Tag, "
                                      "von Hand, und vor jedem Update. Alles bleibt auf deinem PC."))
        self._db = db_path
        row = QHBoxLayout()
        row.setSpacing(16)

        # --- left: the backups
        card = Card(tr("Sicherungen"))
        self.count_label = label("", "dim")
        card.header.addWidget(self.count_label)
        self.list = QListWidget()
        self.list.setObjectName("itemList")
        self.list.itemSelectionChanged.connect(self._selection_changed)
        self.list.itemDoubleClicked.connect(lambda _: self.restore_selected())
        card.body.addWidget(self.list, 1)
        actions = QHBoxLayout()
        self.backup_button = button(tr("Jetzt sichern"), "ghostButton")
        self.backup_button.clicked.connect(self.backup_now)
        self.restore_button = button(tr("Wiederherstellen …"), "ghostButton")
        self.restore_button.clicked.connect(lambda: self.restore_selected())
        self.check_backup_button = button(tr("Sicherung prüfen"), "ghostButton")
        self.check_backup_button.clicked.connect(self.check_selected)
        for b in (self.backup_button, self.restore_button, self.check_backup_button):
            actions.addWidget(b)
        actions.addStretch()
        card.body.addLayout(actions)
        row.addWidget(card, 3)

        # --- right: the database itself
        side = Card(tr("Datenbank"))
        self.db_info = label("", "rowMeta", wrap=True)
        self.db_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        side.body.addWidget(self.db_info)
        self.status = label("", "rowMeta", wrap=True)
        side.body.addWidget(self.status)
        col = QVBoxLayout()
        check = button(tr("Datenbank prüfen"), "ghostButton")
        check.clicked.connect(self.check_database)
        export = button(tr("Kopie speichern unter …"), "ghostButton")
        export.clicked.connect(lambda: self.save_copy())
        folder = button(tr("Ordner öffnen"), "ghostButton")
        folder.clicked.connect(self.open_folder)
        for b in (check, export, folder):
            col.addWidget(b)
        side.body.addLayout(col)
        side.body.addStretch()
        side.setMaximumWidth(380)
        row.addWidget(side, 2)
        self.body.addLayout(row, 1)
        self.refresh()

    # --- actions ---------------------------------------------------------------------
    def backup_now(self):
        path = backup.create(self._db, "manuell")
        self.refresh()
        self._say(tr("Gesichert: {name}", name=path.name) if path else tr("Noch keine Daten zum Sichern."))
        return path

    def selected(self):
        item = self.list.currentItem()
        return item.data(Qt.UserRole) if item else None

    def restore_selected(self, confirm=True):
        chosen = self.selected()
        if chosen is None:
            self._say(tr("Wähle zuerst eine Sicherung aus."))
            return None
        if confirm:
            answer = QMessageBox.question(
                self, tr("Wiederherstellen"),
                tr("Alle Daten auf den Stand vom {when} zurücksetzen?", when=f"{chosen['created']:%d.%m.%Y, %H:%M}") + "\n\n"
                + tr("Der jetzige Stand wird vorher als eigene Sicherung gespeichert – du kannst das "
                     "also rückgängig machen."))
            if answer != QMessageBox.Yes:
                return None
        try:
            safety = backup.restore(chosen["path"], self._db)
        except ValueError as error:
            self._say(tr("Nicht wiederhergestellt: {error}", error=error))
            return None
        self.refresh()
        self._say(tr("Wiederhergestellt: Stand vom {when}.", when=f"{chosen['created']:%d.%m.%Y, %H:%M}") + " "
                  + tr("Jede Seite zeigt ihn, sobald du sie öffnest.")
                  + (" " + tr("Vorheriger Stand: {name}", name=safety.name) if safety else ""))
        return safety

    def check_selected(self):
        chosen = self.selected()
        if chosen is None:
            self._say(tr("Wähle zuerst eine Sicherung aus."))
            return None
        ok, text, _ = backup.check(chosen["path"])
        self._say(f"{chosen['name']}: {text}")
        return ok

    def check_database(self):
        ok, text, _ = backup.check(backup._db(self._db))
        self._say(tr("Datenbank: {result}", result=text))
        return ok

    def save_copy(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("Kopie speichern"), "compago-kopie.db",
                                                  tr("Datenbank (*.db)"))
            if not path:
                return None
        target = backup.save_copy(path, self._db)
        self._say(tr("Kopie gespeichert: {path}", path=target))
        return target

    def open_folder(self):
        folder = backup.folder(self._db)
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # --- view ------------------------------------------------------------------------
    def refresh(self):
        current = self.selected()
        self.list.clear()
        backups = backup.list_backups(self._db)
        for b in backups:
            item = QListWidgetItem(f"{b['created']:%d.%m.%Y  %H:%M}   ·   {tr(b['kind_label'])}   ·   {_size(b['size'])}")
            item.setData(Qt.UserRole, b)
            item.setToolTip(str(b["path"]))
            self.list.addItem(item)
            if current and b["path"] == current["path"]:
                self.list.setCurrentItem(item)
        if not backups:
            self.list.addItem(QListWidgetItem(tr("Noch keine Sicherung. „Jetzt sichern“ legt die erste an.")))
            self.list.item(0).setFlags(Qt.NoItemFlags)
        s = backup.summary(self._db)
        self.count_label.setText(f"{s['count']} · {_size(s['total_size'])}" if s["count"] else "")
        self.info_label.setText(tr("Letzte Sicherung: {when}", when=f"{s['newest']['created']:%d.%m. %H:%M}")
                                if s["newest"] else tr("Noch nie gesichert"))
        self.db_info.setText(f"{s['path']}\n{_size(s['size'])}\n"
                             + tr("Automatisch: einmal am Tag beim Start, die neuesten {n} bleiben.", n=backup.KEEP_AUTO))
        self._selection_changed()

    def _selection_changed(self):
        has = self.selected() is not None
        self.restore_button.setEnabled(has)
        self.check_backup_button.setEnabled(has)

    def _say(self, text):
        self.status.setText(text)
