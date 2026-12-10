"""The "Updates" card in Einstellungen → Über Compago (Phase 59) and the quiet check on start.

The card looks for a newer version, shows what is new, downloads the Setup (with progress) and
starts it silently: Compago closes, the Setup replaces the program in place and starts it again.
The user's data stays where it is. The network work runs in a worker thread (integrations/updater.py).
"""

import subprocess
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QHBoxLayout

from ..integrations import updater
from ..storage import notification_store
from .widgets.common import Card, button, label
from compago import version_label
from compago.i18n import tr

START_DELAY_MS = 8000            # the start check waits until the window is calm


class UpdatePanel(Card):
    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("Updates"), parent)
        self._db = db_path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-update")
        self._job, self._step, self.release, self._progress = None, None, None, 0.0
        self._poll = QTimer(self)
        self._poll.setInterval(120)
        self._poll.timeout.connect(self._check_job)
        self.status = label(tr("Du hast {v}.").format(v=version_label()), "rowMeta", wrap=True)
        self.body.addWidget(self.status)
        self.notes = label("", "dim", wrap=True)
        self.notes.hide()
        self.body.addWidget(self.notes)
        row = QHBoxLayout()
        self.check_button = button(tr("Nach Updates suchen"), "ghostButton")
        self.check_button.clicked.connect(self.check)
        row.addWidget(self.check_button)
        self.update_button = button(tr("Jetzt aktualisieren"), "")
        self.update_button.clicked.connect(self.install)
        self.update_button.hide()
        row.addWidget(self.update_button)
        row.addStretch()
        self.body.addLayout(row)
        self.auto_box = QCheckBox(tr("Beim Start automatisch nach Updates suchen"))
        self.auto_box.setChecked(updater.auto_check(db_path))
        self.auto_box.toggled.connect(lambda on: updater.set_auto_check(on, self._db))
        self.body.addWidget(self.auto_box)
        self.body.addWidget(label(tr("Deine Daten bleiben beim Update, wo sie sind. Compago schließt sich kurz "
                                     "und startet danach von selbst neu."), "dim", wrap=True))

    # --- background work --------------------------------------------------------------
    def _run(self, step, fn, *args):
        self._step = step
        self._job = self._pool.submit(fn, *args)
        self.check_button.setEnabled(False)
        self.update_button.setEnabled(False)
        self._poll.start()

    def _check_job(self):
        if self.status and self._step == "download" and self._progress:
            self.status.setText(tr("Lädt {v} … {p} %").format(v=self.release["version"], p=round(self._progress * 100)))
        if self._job is None or not self._job.done():
            return
        self._poll.stop()
        job, step, self._job = self._job, self._step, None
        self.check_button.setEnabled(True)
        self.update_button.setEnabled(True)
        try:
            result = job.result()
        except updater.UpdateError as error:
            self.status.setText(str(error))
            return
        if step == "check":
            self.show_release(result)
        else:
            self.start_setup(result)

    # --- steps ------------------------------------------------------------------------
    def check(self):
        self.status.setText(tr("Sucht nach Updates …"))
        self._run("check", updater.check)

    def show_release(self, release):
        self.release = release
        if release is None:
            self.status.setText(tr("Du hast die neueste Version ({v}).").format(v=version_label()))
            self.update_button.hide()
            self.notes.hide()
            return
        self.status.setText(tr("Version {v} ist da.").format(v=release["version"]))
        self.notes.setText(release["notes"])
        self.notes.setVisible(bool(release["notes"]))
        if updater.installed():
            self.update_button.show()
        else:
            self.update_button.hide()
            self.status.setText(tr("Version {v} ist da. Du startest Compago aus dem Quellcode – hol dir die neue "
                                   "Version dort.").format(v=release["version"]))

    def install(self):
        if not self.release:
            return
        self._progress = 0.0
        self.status.setText(tr("Lädt {v} …").format(v=self.release["version"]))
        self._run("download", updater.download, self.release, None, self._set_progress)

    def _set_progress(self, value):           # called from the worker thread: only store it
        self._progress = value

    def start_setup(self, path):
        if updater.linux():
            try:
                target = updater.replace_appimage(path)
            except updater.UpdateError as error:
                self.status.setText(str(error))
                return
            self.status.setText(tr("{v} ist installiert – Compago startet neu …").format(v=self.release["version"]))
            from ..system import desktop
            desktop.spawn([str(target)])
            QTimer.singleShot(400, QApplication.quit)
            return
        self.status.setText(tr("Installiert {v} – Compago startet in etwa einer Minute von selbst neu.").format(v=self.release["version"]))
        subprocess.Popen(updater.install_command(path), close_fds=True,   # noqa: S603 (checked file)
                         creationflags=updater.LAUNCH_FLAGS)
        QTimer.singleShot(400, QApplication.quit)

    def closeEvent(self, event):
        self._pool.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(event)


def check_on_start(parent, db_path=None):
    """A quiet look after the start: a newer version becomes one notification (once per version)."""
    if not updater.auto_check(db_path) or not updater.feed_url():
        return None
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-update-start")
    state = {}

    def start():
        state["job"] = pool.submit(updater.check)
        timer.start()

    def poll():
        job = state.get("job")
        if job is None or not job.done():
            return
        timer.stop()
        pool.shutdown(wait=False)
        try:
            release = job.result()
        except updater.UpdateError:
            return                                   # offline etc.: say nothing, try next start
        if release:
            notification_store.add(
                "system", tr("Compago {v} ist da").format(v=release["version"]), db_path,
                body=tr("Einstellungen → Über Compago → Jetzt aktualisieren. Deine Daten bleiben erhalten."),
                dedupe_key=f"update:{release['version']}")

    timer = QTimer(parent)
    timer.setInterval(500)
    timer.timeout.connect(poll)
    QTimer.singleShot(START_DELAY_MS, timer, start)     # tied to the timer: a closed window cancels it
    return timer
