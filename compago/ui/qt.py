"""One place to create the QApplication – with a clean shutdown.

Why: when Python exits, it can destroy the QApplication while some Qt windows
(closed windows, pop-up menus …) still exist. Qt then crashes during cleanup
("access violation") even though everything worked. `application()` registers an
exit hook that deletes all remaining top-level widgets first.
"""

import atexit

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication

_registered = False


def _cleanup():
    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QCoreApplication.processEvents()


def application(argv=None):
    """The QApplication (created on first call)."""
    global _registered
    app = QApplication.instance() or QApplication(argv if argv is not None else [])
    if not _registered:
        atexit.register(_cleanup)
        _registered = True
        from . import fonts
        fonts.load()                                 # bundled fonts (Monocraft) before any window picks one
    return app
