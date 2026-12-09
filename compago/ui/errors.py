"""Unexpected errors: written to a log file next to the database, and told in plain words.

The app keeps running. Every different error is shown only once per session, so a broken
timer cannot bury the user in messages. The log stays on this PC and is kept small.
"""

import sys
import traceback
from datetime import datetime

from ..storage.database import default_db_path
from compago.i18n import tr

MAX_BYTES = 500_000
_seen = set()


def log_path(db_path=None):
    return (default_db_path() if db_path is None else db_path).parent / "fehler.log"


def write(kind, value, tb, path=None):
    path = path or log_path()
    text = "".join(traceback.format_exception(kind, value, tb))
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    path.write_text((old + f"\n--- {datetime.now():%d.%m.%Y %H:%M:%S}\n{text}")[-MAX_BYTES:], encoding="utf-8")
    return path


def handle(kind, value, tb):
    if issubclass(kind, KeyboardInterrupt):
        sys.__excepthook__(kind, value, tb)
        return None
    last = traceback.extract_tb(tb)[-1:] if tb else []
    key = (kind.__name__, last[0].filename, last[0].lineno) if last else (kind.__name__, str(value), 0)
    try:
        path = write(kind, value, tb)
    except OSError:
        path = None
    sys.__excepthook__(kind, value, tb)
    if key in _seen:
        return None
    _seen.add(key)
    return _tell(path)


def _tell(path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QMessageBox
    if QApplication.instance() is None:
        return None
    box = QMessageBox(QMessageBox.Warning, tr("Etwas hat nicht geklappt"),
                      tr("Diese Aktion ist fehlgeschlagen, Compago läuft weiter. "
                         "Prüf bitte kurz, ob deine letzte Änderung gespeichert wurde.") + ("\n\n" + tr("Details für die Fehlersuche: {path}", path=path) if path else ""))
    box.setModal(False)
    box.setAttribute(Qt.WA_DeleteOnClose)
    box.show()
    return box


def install():
    sys.excepthook = handle
