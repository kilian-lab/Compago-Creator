"""Schnellstart feature: tiles that open a program, shortcut or folder with one click."""

import os
import re
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (QFileDialog, QGridLayout, QMenu, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from ...storage import launcher_store
from ...system import desktop
from ...ui.widgets.common import Card, FeaturePage, button, label
from compago.i18n import tr

COLUMNS = 8


def monogram(name):
    """'DaVinci Resolve' -> 'DR', 'obs64' -> 'OB'."""
    words = re.findall(r"[^\W_]+", name)
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return (name.strip()[:2] or "?").upper()


class LauncherTile(QPushButton):
    def __init__(self, launcher):
        super().__init__()
        self.setObjectName("launcher")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(86, 78)
        self.setToolTip(f"{launcher['path']}\n" + tr("Rechtsklick: entfernen"))
        self.launcher = launcher
        inner = QVBoxLayout(self)
        inner.setContentsMargins(6, 10, 6, 8)
        inner.setSpacing(2)
        mono = label(monogram(launcher["name"]), "hello")
        mono.setAlignment(Qt.AlignCenter)
        name = label(launcher["name"], "muted")
        name.setAlignment(Qt.AlignCenter)
        name.setText(name.fontMetrics().elidedText(launcher["name"], Qt.ElideRight, 74))
        for lbl in (mono, name):
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents)   # clicks go to the tile
            inner.addWidget(lbl)


class QuickStartCard(Card):
    def __init__(self, db_path=None):
        super().__init__(tr("Schnellstart"))
        self._db_path = db_path
        self.add_button = button(tr("+ Hinzufügen"), "ghostButton")
        self.header.addWidget(self.add_button)
        add_menu = QMenu(self)
        add_menu.addAction(tr("Programm oder Verknüpfung …"), self._pick_program)
        add_menu.addAction(tr("Ordner …"), self._pick_folder)
        self.add_button.clicked.connect(
            lambda: add_menu.exec(self.add_button.mapToGlobal(QPoint(0, self.add_button.height() + 4))))

        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(10)
        self.grid.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.body.addWidget(self.grid_host)
        self.empty_label = label(
            tr("Noch nichts hier. Füge z. B. OBS, DaVinci Resolve oder deinen Projektordner hinzu."),
            "dim", wrap=True)
        self.body.addWidget(self.empty_label)
        self.body.addStretch()
        self.refresh()

    # --- public actions -------------------------------------------------------
    def add_launcher(self, name, path):
        launcher_store.add_launcher(name, path, self._db_path)
        self.refresh()

    def remove(self, launcher_id):
        launcher_store.delete_launcher(launcher_id, self._db_path)
        self.refresh()

    def launch(self, path):
        try:
            desktop.open_path(path)     # like a double-click (Windows, Linux, macOS)
        except OSError as error:
            QMessageBox.warning(self, tr("Konnte nicht öffnen"),
                                f"{path}\n\n{error.strerror or error}")

    def refresh(self):
        while self.grid.count():
            old = self.grid.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        launchers = launcher_store.list_launchers(self._db_path)
        for n, launcher in enumerate(launchers):
            tile = LauncherTile(launcher)
            tile.clicked.connect(lambda checked=False, p=launcher["path"]: self.launch(p))
            tile.setContextMenuPolicy(Qt.CustomContextMenu)
            tile.customContextMenuRequested.connect(
                lambda pos, t=tile: self._open_menu(t, pos))
            self.grid.addWidget(tile, n // COLUMNS, n % COLUMNS)
        self.empty_label.setVisible(not launchers)

    # --- internals -------------------------------------------------------------
    def _open_menu(self, tile, pos):
        menu = QMenu(self)
        remove = menu.addAction(tr("Entfernen"))
        if menu.exec(tile.mapToGlobal(pos)) is remove:
            self.remove(tile.launcher["id"])

    def _pick_program(self):
        path, _ = QFileDialog.getOpenFileName(
            self, tr("Programm wählen"), "", tr("Programme (*.exe *.lnk);;Alle Dateien (*)") if sys.platform == "win32" else "")
        if path:
            self.add_launcher(Path(path).stem, os.path.normpath(path))

    def _pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, tr("Ordner wählen"))
        if path:
            path = os.path.normpath(path)
            self.add_launcher(Path(path).name or path, path)


class QuickStartView(FeaturePage):
    """The Schnellstart page: single programs, shortcuts or folders, one click each."""

    def __init__(self, db_path=None):
        super().__init__(tr("Schnellstart"),
                         tr("Einzelne Programme und Ordner mit einem Klick öffnen. "
                         "Ganze Sets startest du als Workspace auf Home."))
        self.card = QuickStartCard(db_path)
        self.body.addWidget(self.card, 1)
        self.refresh()

    def refresh(self):
        self.card.refresh()
