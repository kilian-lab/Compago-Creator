"""Load test: fill a temporary database with a lot of data, then time the app.

    .venv\\Scripts\\python.exe tools\\load_report.py [small|full]

Writes docs/PERFORMANCE.md (timings + data sizes). Uses only a temporary database.
"""

import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="compago-load-"))
DB = TMP / "load.db"
os.environ["COMPAGO_DB"] = str(DB)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtTest import QTest                                          # noqa: E402

from compago.features import FEATURES                                     # noqa: E402
from compago.storage import profile_store                                 # noqa: E402
from compago.ui.main_window import MainWindow                             # noqa: E402
from compago.ui.qt import application                                     # noqa: E402
from tools.load_data import fill                                          # noqa: E402


class Timer:
    def __init__(self):
        self.rows = []

    def __call__(self, name, fn):
        start = time.perf_counter()
        result = fn()
        self.rows.append((name, time.perf_counter() - start))
        print(f"{time.perf_counter() - start:7.2f}s  {name}", flush=True)
        return result


def run(size="full"):
    app = application()
    t = Timer()
    profile_store.save_profile("Last-Test", "Test", "Test", DB)
    counts = t("Testdaten anlegen (Datenbank füllen)", lambda: fill(DB, size, file_dir=TMP / "files"))
    window = t("Hauptfenster bauen", lambda: MainWindow(db_path=DB))
    window.resize(1440, 900)
    t("Fenster zeigen + Home füllen", lambda: (window.show(), QTest.qWait(50)))
    shell = window.shell
    for f in FEATURES:
        t(f"Seite öffnen: {f.title}", lambda k=f.id: (shell.show_view(k), app.processEvents()))
    t("Home erneut (Karten neu laden)", lambda: (shell.show_view("home"), app.processEvents()))
    bar = window.home.command_bar
    for query in ("Last", "Aufgabe 4", "Projekt 1", "Idee"):
        t(f"Globale Suche „{query}“", lambda q=query: bar._update_matches(q))
    t("Mitteilungen prüfen (Erinnerungen)", shell.notifier.check)
    tasks = window.pages["tasks"].card
    t("Aufgaben: Ansicht „Überfällig“", lambda: tasks.set_view("ueberfaellig"))
    t("Aufgaben: Suche", lambda: tasks.search.setText("Aufgabe 19"))
    t("Kalender: Monat", lambda: window.pages["calendar"].go_to(window.pages["calendar"].current, "month"))
    t("Duplikate in der Datei-Sammlung", lambda: window.pages["files"].show_duplicates.__func__  # no dialog
      and __import__("compago.core.files", fromlist=["x"]).duplicates(
          [f["path"] for f in __import__("compago.storage.file_store", fromlist=["x"]).list_files(DB, limit=100000)]))
    window.close()
    return counts, t.rows


def write(size, counts, rows):
    lines = [f"# Performance – Lasttest ({size})", "",
             f"_Erzeugt mit `tools/load_report.py {size}` auf dem Entwickler-PC, temporäre Datenbank. "
             "Zeiten hängen von der Auslastung des PCs ab._", "",
             "## Datenmenge", "", "| Was | Anzahl |", "|---|---:|"]
    lines += [f"| {k} | {v} |" for k, v in counts.items()]
    lines += ["", "## Zeiten", "", "| Schritt | Sekunden |", "|---|---:|"]
    lines += [f"| {name} | {sec:.2f} |" for name, sec in rows]
    (ROOT / "docs" / "PERFORMANCE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    size = sys.argv[1] if len(sys.argv) > 1 else "full"
    counts, rows = run(size)
    write(size, counts, rows)
    print("temp database:", DB)
