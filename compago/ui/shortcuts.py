"""F1: every keyboard shortcut, and short help."""

from PySide6.QtWidgets import QTextBrowser

from .widgets.forms import FormDialog
from compago.i18n import tr

SHORTCUTS = [
    (tr("Überall"), [(tr("Strg+K"), tr("Suchen oder starten")), (tr("Strg+I"), tr("Neue Idee")),
                 (tr("Strg+1 … 9"), tr("Die ersten Seiten der Leiste")), ("Alt+← / Alt+→", tr("Vorige / nächste Seite")),
                 (tr("Strg+Z"), tr("Zuletzt gelöschte Aufgabe zurückholen")), (tr("Strg+L"), tr("Compago sperren (wenn ein Passwort gesetzt ist)")), ("F1", tr("Diese Übersicht")),
                 ("F11", tr("Vollbild an / aus")), ("Esc", tr("Startkarte oder Suche schließen"))]),
    (tr("Suche"), [("↑ ↓", tr("Auswählen")), ("Enter", tr("Öffnen"))]),
    (tr("Maus"), [(tr("Doppelklick"), tr("Bearbeiten oder öffnen")), (tr("Rechtsklick"), tr("Alles Weitere zu einem Element")),
              (tr("Ziehen"), tr("Board, Kalender, Home (im Modus „Anpassen“)"))]),
]


class ShortcutsDialog(FormDialog):
    def __init__(self, parent=None):
        super().__init__(tr("Tastenkürzel und Hilfe"), parent, width=560)
        view = QTextBrowser()
        view.setObjectName("notePreview")
        view.setMinimumHeight(430)
        view.setHtml("".join(
            f"<h3>{title}</h3><table>" + "".join(f"<tr><td width=150><b>{k}</b></td><td>{v}</td></tr>" for k, v in rows)
            + "</table>" for title, rows in SHORTCUTS)
            + tr("<h3>Deine Daten</h3><p>Alles liegt nur auf diesem PC. Unter „Sicherung“ findest du tägliche Kopien.</p>"))
        self.add_row("", view)
