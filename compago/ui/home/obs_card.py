"""Phase 61: "OBS Studio" on Home – record, pause, go live and switch scenes from Compago.

Talks to OBS through integrations/obs.py in a worker thread; the card asks OBS for its state every
2 seconds while it is visible and never waits itself. A finished recording becomes a notification
with the file's path ("aufnahme").
"""

import os
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QWidget

from ...integrations import editors, obs
from ...storage import notification_store, settings_store
from ..widgets.common import Card, button, label
from compago.i18n import tr

LAST_KEY = "obs_last_recording"
POLL_MS = 2000
COLUMNS = 3


class ObsCard(Card):
    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("OBS Studio"))
        self._db, self.state, self.error = None, None, None
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-obs")
        self._job, self._after = None, None
        self._timer = QTimer(self)
        self._timer.setInterval(150)
        self._timer.timeout.connect(self._check)
        self._poll = QTimer(self)
        self._poll.setInterval(POLL_MS)
        self._poll.timeout.connect(self.refresh)
        setup = button("⚙", "iconButton", tr("OBS-Verbindung einrichten"))
        setup.setFixedSize(24, 24)
        setup.clicked.connect(lambda: self.feature_requested.emit("integrations"))
        self.header.addWidget(setup)
        self.status = label("", "bodyText", wrap=True)
        self.body.addWidget(self.status)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.record_button = button(tr("● Aufnahme"), "ghostButton")
        self.record_button.clicked.connect(lambda: self.toggle_record())
        self.pause_button = button(tr("Pause"), "ghostButton")
        self.pause_button.clicked.connect(lambda: self.act(obs.pause))
        self.stream_button = button(tr("Live gehen"), "ghostButton")
        self.stream_button.clicked.connect(lambda: self.toggle_stream())
        for b in (self.record_button, self.pause_button, self.stream_button):
            row.addWidget(b)
        row.addStretch()
        self.controls = QWidget()
        self.controls.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.body.addWidget(self.controls)
        self.scene_host = QWidget()
        self.scene_grid = QGridLayout(self.scene_host)
        self.scene_grid.setContentsMargins(0, 0, 0, 0)
        self.scene_grid.setSpacing(6)
        self.body.addWidget(self.scene_host)
        # Phase 62: the last recording goes straight to the editing program
        last = QHBoxLayout()
        last.setContentsMargins(0, 0, 0, 0)
        last.setSpacing(8)
        self.last_label = label("", "rowMeta")
        self.cut_button = button(tr("Schneiden"), "ghostButton", tr("Im Schnittprogramm öffnen"))
        self.cut_button.clicked.connect(lambda: self.cut_last())
        self.folder_button = button(tr("Ordner"), "ghostButton", tr("Im Explorer zeigen"))
        self.folder_button.clicked.connect(lambda: editors.show_in_folder(self.last_recording()))
        last.addWidget(self.last_label, 1)
        last.addWidget(self.cut_button)
        last.addWidget(self.folder_button)
        self.last_row = QWidget()
        self.last_row.setLayout(last)
        self.body.addWidget(self.last_row)
        self.body.addStretch()
        self.scene_buttons = {}
        self._show()

    def last_recording(self):
        path = settings_store.get(LAST_KEY, "", self._db) or ""
        return path if path and os.path.isfile(path) else ""

    def cut_last(self, launcher=None):
        path = self.last_recording()
        if not path:
            return None
        name = editors.open_in(path, self._db, launcher)
        if name is None:
            self.feature_requested.emit("integrations")            # no editor yet: pick one there
        return name

    def _show_last(self):
        path = self.last_recording()
        self.last_row.setVisible(bool(path))
        if path:
            self.last_label.setText(tr("Letzte Aufnahme: {name}", name=os.path.basename(path)))
            choice = editors.chosen(self._db)
            self.cut_button.setToolTip(tr("In {editor} öffnen", editor=choice[1]) if choice
                                       else tr("Erst ein Schnittprogramm unter Integrationen wählen"))

    # --- state -------------------------------------------------------------------------------
    def load(self, db_path=None):
        self._db = db_path
        self.refresh()

    def refresh(self):
        if self._job is None:
            self._run(lambda: obs.snapshot(self._db))

    def showEvent(self, event):
        super().showEvent(event)
        self._poll.start()
        self.refresh()

    def hideEvent(self, event):
        self._poll.stop()
        super().hideEvent(event)

    def _run(self, work, after=None):
        if not obs.configured(self._db):
            self.state, self.error = None, None
            self._show()
            return
        self._job, self._after = self._pool.submit(work), after
        self._timer.start()

    def _check(self):
        if self._job is None or not self._job.done():
            return
        self._timer.stop()
        job, after = self._job, self._after
        self._job = self._after = None
        error = job.exception()
        if error is not None:
            self.state, self.error = None, error
            self._show()
            return
        result = job.result()
        if after:
            after(result)
            self.refresh()                       # show what OBS does now
            return
        self.state, self.error = result, None
        self._show()

    def wait(self, seconds=5):
        """Tests: finish the background job now."""
        while self._job is not None:
            self._job.exception(seconds)
            self._check()

    # --- actions -----------------------------------------------------------------------------
    def act(self, function, *args, after=None):
        if self._job is not None:
            return False
        self._run(lambda: function(*args, db_path=self._db), after or (lambda _: None))
        return True

    def toggle_record(self):
        recording = bool(self.state and self.state["recording"])
        return self.act(obs.record, not recording, after=self._recorded if recording else None)

    def _recorded(self, path):
        if path:
            settings_store.set(LAST_KEY, path, self._db)
            notification_store.add("aufnahme", tr("Aufnahme gespeichert"), self._db, body=path)

    def toggle_stream(self):
        streaming = bool(self.state and self.state["streaming"])
        return self.act(obs.stream, not streaming)

    def choose_scene(self, name):
        return self.act(obs.scene, name)

    # --- drawing -----------------------------------------------------------------------------
    def _show(self):
        self._show_last()
        s = self.state
        self.controls.setVisible(s is not None)
        self.scene_host.setVisible(s is not None)
        if s is None:
            if self.error is not None:
                self.status.setText(str(self.error))
            elif not obs.configured(self._db):
                self.status.setText(tr("Noch nicht verbunden. Unter Integrationen → OBS Studio einrichten "
                                       "(einmalig, OBS 28 oder neuer)."))
            else:
                self.status.setText(tr("Frage OBS …"))
            return
        parts = []
        if s["recording"]:
            parts.append(tr("⏸ Pausiert {time}", time=s["record_time"]) if s["paused"]
                         else tr("● Aufnahme läuft {time}", time=s["record_time"]))
        if s["streaming"]:
            parts.append(tr("● Live {time}", time=s["stream_time"]))
        if not parts:
            parts.append(tr("Bereit"))
        if s["scene"]:
            parts.append(tr("Szene: {name}", name=s["scene"]))
        self.status.setText("   ·   ".join(parts))
        self.record_button.setText(tr("■ Aufnahme stoppen") if s["recording"] else tr("● Aufnahme"))
        self.pause_button.setVisible(s["recording"])
        self.pause_button.setText(tr("Weiter") if s["paused"] else tr("Pause"))
        self.stream_button.setText(tr("Live beenden") if s["streaming"] else tr("Live gehen"))
        if list(self.scene_buttons) != s["scenes"]:
            for b in self.scene_buttons.values():
                self.scene_grid.removeWidget(b)
                b.deleteLater()
            self.scene_buttons = {}
            for i, name in enumerate(s["scenes"]):
                chip = button(name, "chip")
                chip.setCheckable(True)
                chip.clicked.connect(lambda checked=False, n=name: self.choose_scene(n))
                self.scene_grid.addWidget(chip, i // COLUMNS, i % COLUMNS)
                self.scene_buttons[name] = chip
        for name, chip in self.scene_buttons.items():
            chip.setChecked(name == s["scene"])


TYPES = {"obs": ObsCard}
