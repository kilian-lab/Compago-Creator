"""Compago entry point: start the Qt application and open the main window."""

import sys

from compago import i18n
from compago.system import legacy

legacy.migrate()                       # Phase 52: NodusOS data + autostart -> Compago, before anything reads them
i18n.use_saved()                       # the language first: the UI modules translate while importing

from compago.storage import backup     # noqa: E402
from compago.ui import errors  # noqa: E402
from compago.ui.main_window import MainWindow  # noqa: E402
from compago.ui.qt import application  # noqa: E402


def windows_app_id():
    """Windows groups the taskbar button by app id. Without one, Compago shows up as
    "Python" with the Python icon; with one, the Compago mark is used."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Compago.Compago")
        except (AttributeError, OSError):
            pass


def main():
    errors.install()                   # unexpected errors: log file + a plain message
    windows_app_id()
    app = application(sys.argv)        # QApplication with a clean shutdown
    try:
        backup.auto_daily()            # first start of the day: a copy of all data (newest 14 kept)
    except Exception as error:         # a failed backup must never stop the app from starting
        print("Automatische Sicherung fehlgeschlagen:", error, file=sys.stderr)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
