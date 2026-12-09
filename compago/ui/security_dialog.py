"""Passwortschutz settings: set, change or remove the app password, renew the recovery key.

Opened from the profile menu in the rail ("Passwortschutz …"). Changing or removing
needs the current password. The recovery key is shown exactly once (RecoveryKeyDialog).
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QDialogButtonBox, QHBoxLayout, QLineEdit, QPushButton

from ..storage import auth_store
from .widgets.common import label
from .widgets.forms import FormDialog
from compago.i18n import tr

NOT_ENCRYPTED = (tr("Hinweis: Das Passwort sperrt nur das Fenster von Compago. Die Datenbank auf "
                 "der Festplatte wird dadurch NICHT verschlüsselt – wer an die Datei kommt, kann "
                 "sie lesen."))


def _password_field(placeholder):
    field = QLineEdit()
    field.setEchoMode(QLineEdit.Password)
    field.setPlaceholderText(placeholder)
    return field


class RecoveryKeyDialog(FormDialog):
    """Shows a new recovery key once, with a copy button."""

    def __init__(self, key, parent=None):
        super().__init__(tr("Wiederherstellungsschlüssel"), parent, width=460)
        self.key = key
        self.add_row(None, label(tr("Notiere diesen Schlüssel und bewahre ihn sicher auf. Er wird "
                                 "nur jetzt angezeigt. Damit entsperrst du Compago, wenn du das "
                                 "Passwort vergisst (das Passwort wird dabei entfernt)."), wrap=True))
        self.key_label = label(key, "greeting")
        self.key_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.key_label.setAlignment(Qt.AlignCenter)
        self.add_row(None, self.key_label)
        row = QHBoxLayout()
        self.copy_button = QPushButton(tr("Kopieren"))
        self.copy_button.setObjectName("ghostButton")
        self.copy_button.clicked.connect(self._copy)
        done = QPushButton(tr("Notiert"))
        done.clicked.connect(self.accept)
        row.addStretch()
        row.addWidget(self.copy_button)
        row.addWidget(done)
        self.layout_.addLayout(row)

    def _copy(self):
        QGuiApplication.clipboard().setText(self.key)
        self.copy_button.setText(tr("Kopiert ✓"))


class SecurityDialog(FormDialog):
    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("Passwortschutz"), parent, width=460)
        self._db = db_path
        self.recovery_dialog = None
        has = auth_store.has_password(db_path)
        self.add_row(None, label(
            tr("Compago ist mit einem Passwort geschützt. Strg+L sperrt sofort.") if has else
            tr("Kein Passwort gesetzt. Mit einem Passwort fragt Compago beim Start danach."), wrap=True))
        self.current = self.add_row(tr("AKTUELLES PASSWORT"), _password_field(tr("Aktuelles Passwort"))) if has else None
        self.new = self.add_row(tr("NEUES PASSWORT"), _password_field(
            tr("Mindestens {n} Zeichen", n=auth_store.MIN_LENGTH)))
        self.repeat = self.add_row(None, _password_field(tr("Neues Passwort wiederholen")))
        self.status = self.add_row(None, label("", "status", wrap=True))

        row = QHBoxLayout()
        self.remove_button = QPushButton(tr("Passwort entfernen"))
        self.remove_button.setObjectName("ghostButton")
        self.remove_button.clicked.connect(self.remove)
        self.key_button = QPushButton(tr("Neuer Wiederherstellungsschlüssel"))
        self.key_button.setObjectName("ghostButton")
        self.key_button.clicked.connect(self.renew_key)
        for b in (self.remove_button, self.key_button):
            b.setVisible(has)
            row.addWidget(b)
        row.addStretch()
        self.layout_.addLayout(row)
        self.add_row(None, label(NOT_ENCRYPTED, "muted", wrap=True))
        self.finish(tr("Passwort ändern") if has else tr("Passwort setzen"))
        self.buttons.accepted.disconnect()
        self.buttons.accepted.connect(self.save)
        self.buttons.button(QDialogButtonBox.Cancel).setText(tr("Schließen"))

    # ------------------------------------------------------------------ actions
    def _current_ok(self):
        if self.current is None:
            return True
        if auth_store.check_password(self.current.text(), self._db):
            return True
        self.status.setText(tr("Das aktuelle Passwort stimmt nicht."))
        return False

    def save(self):
        if not self._current_ok():
            return
        if self.new.text() != self.repeat.text():
            self.status.setText(tr("Die beiden neuen Passwörter sind nicht gleich."))
            return
        try:
            auth_store.set_password(self.new.text(), self._db)
        except ValueError as error:
            self.status.setText(str(error))
            return
        auth_store.reset_failures(self._db)
        self._show_key(auth_store.create_recovery_key(self._db))
        self.accept()

    def remove(self):
        if not self._current_ok():
            return
        auth_store.clear_password(self._db)
        self.accept()

    def renew_key(self):
        if not self._current_ok():
            return
        self._show_key(auth_store.create_recovery_key(self._db))
        self.status.setText(tr("Neuer Schlüssel erzeugt; der alte gilt nicht mehr."))

    def _show_key(self, key):
        self.recovery_dialog = RecoveryKeyDialog(key, self.parentWidget())
        self.recovery_dialog.open()
