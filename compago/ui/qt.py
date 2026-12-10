"""One place to create the QApplication – with a clean shutdown.

Why: when Python exits, it can destroy the QApplication while some Qt windows
(closed windows, pop-up menus …) still exist. Qt then crashes during cleanup
("access violation") even though everything worked. `application()` registers an
exit hook that deletes all remaining top-level widgets first.
"""

import atexit
import gc

from PySide6.QtCore import QCoreApplication, QEvent, QTimer
from PySide6.QtWidgets import QApplication

_registered = False
GC_CHECK_MS = 500
_gc_timer = None


def _collect_garbage():
    """Python's cycle collector, run here on the main thread instead of automatically.

    Automatic collection starts in whichever thread happens to allocate – also the worker
    threads (process list, network, updates). If it then frees a Qt widget that was only kept
    alive by a reference cycle, Qt deletes the widget off the GUI thread and crashes (seen on
    Linux in GitHub Actions: segfault while psutil read the process list). So the automatic
    collector is off and this timer does the same work on the main thread, with the same
    thresholds (generation 0 often, the older ones rarely)."""
    first, second, third = gc.get_threshold()
    count0, count1, count2 = gc.get_count()
    if count0 > first:
        if count1 > second:
            gc.collect(2 if count2 > third else 1)
        else:
            gc.collect(0)


def collect_on_main_thread(app):
    global _gc_timer
    if _gc_timer is not None:
        return
    gc.disable()
    _gc_timer = QTimer(app)
    _gc_timer.setInterval(GC_CHECK_MS)
    _gc_timer.timeout.connect(_collect_garbage)
    _gc_timer.start()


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
        collect_on_main_thread(app)
        from . import fonts
        fonts.load()                                 # bundled fonts (Monocraft) before any window picks one
    return app
