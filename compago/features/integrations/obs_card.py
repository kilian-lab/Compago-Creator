"""Phase 61: the OBS Studio connection on the Integrations page – address, port, password, test."""

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit

from ...integrations import obs
from ...ui.widgets.common import Card, button, label
from compago.i18n import tr

HOW = tr("So verbindest du OBS (einmalig, OBS 28 oder neuer):\n"
         "1. In OBS: Werkzeuge → WebSocket-Server-Einstellungen → „WebSocket-Server aktivieren“.\n"
         "2. „Verbindungsinfo anzeigen“: Port (meist 4455) und Passwort hier eintragen.\n"
         "3. „Speichern und testen“. Danach steuerst du Aufnahme, Livestream und Szenen von der Startseite.")


class ObsSettingsCard(Card):
    changed = Signal()

    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("OBS Studio"), parent)
        self._db = db_path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-obs-test")
        self._job = None
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._check)
        self.body.addWidget(label(HOW, "rowMeta", wrap=True))
        s = obs.settings(db_path)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.host = QLineEdit(s["host"])
        self.host.setPlaceholderText(tr("Adresse (dieser PC: 127.0.0.1)"))
        self.port = QLineEdit(str(s["port"]))
        self.port.setFixedWidth(80)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText(tr("Passwort gespeichert – leer lassen behält es") if s["password"]
                                         else tr("Passwort (aus OBS)"))
        for w, stretch in ((self.host, 2), (self.port, 0), (self.password, 2)):
            w.setObjectName("inlineEdit")
            row.addWidget(w, stretch)
        self.body.addLayout(row)
        line = QHBoxLayout()
        self.test_button = button(tr("Speichern und testen"), "ghostButton")
        self.test_button.clicked.connect(lambda: self.save_and_test())
        line.addWidget(self.test_button)
        self.status = label(tr("eingerichtet") if obs.configured(db_path) else "", "dim", wrap=True)
        line.addWidget(self.status, 1)
        self.body.addLayout(line)

    def save_and_test(self):
        try:
            obs.save_settings(self.host.text(), self.port.text() or obs.DEFAULT_PORT,
                              self.password.text() or None, self._db)
        except ValueError as error:
            self.status.setText(str(error))
            return False
        self.password.clear()
        self.test_button.setEnabled(False)
        self.status.setText(tr("Frage OBS …"))
        self._job = self._pool.submit(obs.test, self._db)
        self._timer.start()
        return True

    def _check(self):
        if self._job is None or not self._job.done():
            return
        self._timer.stop()
        job, self._job = self._job, None
        self.test_button.setEnabled(True)
        error = job.exception()
        if error is not None:
            self.status.setText(str(error) if isinstance(error, obs.ObsError) else tr("Hat nicht geklappt: {why}",
                                                                                     why=error))
            return
        version, socket_version = job.result()
        self.status.setText(tr("Verbunden mit OBS {version}. Die Karte „OBS Studio“ liegt auf der Startseite.",
                               version=version or socket_version))
        self.changed.emit()

    def wait(self, seconds=5):
        """Tests."""
        if self._job is not None:
            self._job.exception(seconds)
            self._check()
