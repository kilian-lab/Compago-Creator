"""Dateien feature: browse your folders and keep a collection of important files.

- Left: places (Desktop, Dokumente, Downloads, Videos, Bilder, drives) and the collection
  (Alle, Favoriten, Zuletzt geöffnet, per category), plus storage use and a duplicate check.
- Middle: the folder (breadcrumbs, search below this folder, new folder) or the collection.
  Double-click opens a folder or the file (with Windows' default program).
  "Galerie" shows pictures as tiles (automatic when a folder is mostly pictures).
- Right: preview (image or text) and details. "Zur Sammlung" remembers the file; then it
  can be a favourite, get tags, a note, a project, and be linked to other items.
- Drop files from Explorer onto the page to add them to the collection.
Compago never deletes or moves your files; "Exportieren" makes a copy.
"""

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPlainTextEdit,
                               QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...core import files as rules
from ...core import launch
from ...storage import file_store, tag_store
from ...storage.entities import FILE
from ...system.details import partitions
from ...ui.widgets.common import Card, FeaturePage, button, label
from ...ui.widgets.forms import project_combo
from ...ui.widgets.thumbs import load_pixmap
from .gallery import Gallery
from compago.i18n import tr

HOME = Path.home()


def _windows_folder(location, fallback):
    """The real folder (it may have been moved, e.g. into OneDrive)."""
    path = QStandardPaths.writableLocation(location)
    return Path(path) if path else HOME / fallback


_L = QStandardPaths.StandardLocation
PLACES = [(tr("Persönlicher Ordner"), HOME), (tr("Desktop"), _windows_folder(_L.DesktopLocation, tr("Desktop"))),
          (tr("Dokumente"), _windows_folder(_L.DocumentsLocation, "Documents")),
          (tr("Downloads"), _windows_folder(_L.DownloadLocation, tr("Downloads"))),
          (tr("Videos"), _windows_folder(_L.MoviesLocation, tr("Videos"))),
          (tr("Bilder"), _windows_folder(_L.PicturesLocation, "Pictures"))]


class FilesView(FeaturePage):
    def __init__(self, db_path=None, start_folder=None):
        super().__init__(tr("Mediathek"), tr("Videos, Bilder, Audio und Schnitt-Projekte sammeln, taggen und mit "
                                      "Projekten verbinden. Compago löscht und verschiebt nichts."))
        self._db = db_path
        self.folder = str(start_folder or HOME)
        self.mode = "folder"                # "folder", "search" or ("collection", filter)
        self.collection_filter = None
        self.entries = []
        self.selected = None
        self.layout_choice = None           # None = automatic, else "list" / "gallery"
        self.setAcceptDrops(True)

        row = QHBoxLayout()
        row.setSpacing(16)
        row.addWidget(self._build_side())
        row.addWidget(self._build_center(), 1)
        row.addWidget(self._build_details())
        self.body.addLayout(row, 1)
        self.show_folder(self.folder)

    # ------------------------------------------------------------------ layout
    def _build_side(self):
        card = Card(tr("Mediathek"))
        card.setFixedWidth(240)
        self.places = QListWidget()
        self.places.setObjectName("sideList")
        self.places.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Phase 55: the collection (creator media first) above the folders of the PC
        for text, key in ((tr("Alle Medien"), "alle"), (tr("Favoriten"), "favoriten"),
                          (tr("Zuletzt geöffnet"), "recent")):
            self._place(text, ("collection", key))
        for name in rules.MEDIA:
            self._place("   " + tr(name), ("collection", name))
        self._place(tr("— Weitere gesammelte —"), None)
        for name in rules.CATEGORY_NAMES:
            if name not in rules.MEDIA:
                self._place("   " + tr(name), ("collection", name))
        self._place(tr("— Ordner —"), None)
        for text, path in PLACES:
            if path.exists():
                self._place(text, ("folder", str(path)))
        try:
            for p in partitions():
                self._place(tr("Laufwerk {drive}", drive=p["mount"]), ("folder", p["mount"]))
        except Exception:      # noqa: BLE001 – drives are a convenience; never block the page
            pass
        self.places.itemClicked.connect(self._place_clicked)
        card.body.addWidget(self.places, 1)
        self.usage = label("", "rowMeta", wrap=True)
        card.body.addWidget(self.usage)
        dup = button(tr("Doppelte suchen"), "ghostButton")
        dup.clicked.connect(self.show_duplicates)
        card.body.addWidget(dup)
        return card

    def _place(self, text, data):
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, data)
        if data is None:
            item.setFlags(Qt.NoItemFlags)
        self.places.addItem(item)

    def _build_center(self):
        card = Card(tr("Ordner"))
        self.crumbs = QHBoxLayout()
        self.crumbs.setSpacing(2)
        crumb_host = QWidget()
        crumb_host.setLayout(self.crumbs)
        card.body.addWidget(crumb_host)
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setObjectName("inlineEdit")
        self.search.setPlaceholderText(tr("In diesem Ordner suchen (mit Unterordnern) … Enter"))
        self.search.setClearButtonEnabled(True)
        self.search.returnPressed.connect(lambda: self.search_here(self.search.text()))
        tools.addWidget(self.search, 1)
        up = button("↑", "iconButton", tr("Übergeordneter Ordner"))
        up.setFixedSize(28, 28)
        up.clicked.connect(self.go_up)
        new = button(tr("+ Ordner"), "ghostButton", opens_window=True)
        new.clicked.connect(self.new_folder)
        add = button(tr("+ Dateien"), "ghostButton", opens_window=True)
        add.setToolTip(tr("Dateien zur Sammlung hinzufügen (oder aus dem Explorer hierher ziehen)"))
        add.clicked.connect(self.pick_files)
        for w in (up, new, add):
            tools.addWidget(w)
        group = QButtonGroup(self)
        self.layout_buttons = {}
        for key, text in (("list", tr("Liste")), ("gallery", tr("Galerie"))):
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(70)
            chip.clicked.connect(lambda checked=False, k=key: self.set_layout(k))
            group.addButton(chip)
            tools.addWidget(chip)
            self.layout_buttons[key] = chip
        card.body.addLayout(tools)
        self.table = QTableWidget(0, 4)
        self.table.setObjectName("procTable")
        self.table.setHorizontalHeaderLabels([tr("Name"), tr("Art"), tr("Größe"), tr("Geändert")])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        for column in (1, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        self.table.cellDoubleClicked.connect(lambda r, c: self.activate(r))
        self.gallery = Gallery()
        self.gallery.currentRowChanged.connect(self._gallery_selected)
        self.gallery.itemActivated.connect(lambda item: self.activate(self.gallery.row(item)))
        self.center = QStackedWidget()
        self.center.addWidget(self.table)
        self.center.addWidget(self.gallery)
        empty = QWidget()
        col = QVBoxLayout(empty)
        col.addStretch()
        self.empty_text = label("", "dim", wrap=True)
        self.empty_text.setAlignment(Qt.AlignCenter)
        col.addWidget(self.empty_text)
        self.empty_button = button("", "ghostButton")
        self.empty_button.clicked.connect(lambda: self.show_folder(self._empty_folder))
        col.addWidget(self.empty_button, alignment=Qt.AlignCenter)
        col.addStretch()
        self.center.addWidget(empty)
        self.empty_page = empty
        self._empty_folder = None
        card.body.addWidget(self.center, 1)
        self.center_card = card
        return card

    def _build_details(self):
        card = Card(tr("Details"))
        card.setFixedWidth(300)
        self.preview = label("", "dim")
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setMinimumHeight(140)
        self.preview.setWordWrap(True)
        card.body.addWidget(self.preview)
        self.meta = label(tr("Wähle eine Datei."), "rowMeta", wrap=True)
        card.body.addWidget(self.meta)
        self.collect_button = button(tr("Zur Sammlung"), "ghostButton")
        self.collect_button.clicked.connect(self.collect_selected)
        card.body.addWidget(self.collect_button)
        self.fav = button(tr("Favorit"), "chip")
        self.fav.setCheckable(True)
        self.fav.clicked.connect(lambda on: self._update(favorite=on))
        card.body.addWidget(self.fav)
        self.project = project_combo(db_path=self._db)
        self.project.activated.connect(lambda _: self._update(project_id=self.project.currentData()))
        card.body.addWidget(self.project)
        self.tags = QLineEdit()
        self.tags.setObjectName("inlineEdit")
        self.tags.setPlaceholderText(tr("Tags: thumbnail, final …"))
        self.tags.editingFinished.connect(self._save_tags)
        card.body.addWidget(self.tags)
        self.note = QPlainTextEdit()
        self.note.setPlaceholderText(tr("Notiz zur Datei"))
        self.note.setFixedHeight(60)
        self.note.textChanged.connect(lambda: self._update(note=self.note.toPlainText()))
        card.body.addWidget(self.note)
        actions = QHBoxLayout()
        for text, slot, tip in ((tr("Öffnen"), lambda: self.open_selected(), tr("Mit dem Standardprogramm öffnen")),
                                (tr("Ordner"), self.reveal, tr("Den Ordner im Explorer zeigen")),
                                (tr("Kopie"), self.export_copy, tr("Eine Kopie woanders speichern (Export)"))):
            b = button(text, "ghostButton", tip)
            b.clicked.connect(lambda checked=False, f=slot: f())
            actions.addWidget(b)
        card.body.addLayout(actions)
        self.remove_button = button(tr("Aus Sammlung entfernen"), "ghostButton")
        self.remove_button.clicked.connect(self.uncollect)
        card.body.addWidget(self.remove_button)
        card.body.addStretch()
        self.details = card
        self._show_details(None)
        return card

    # ------------------------------------------------------------------ navigation
    def show_folder(self, folder):
        self.mode, self.folder = "folder", str(folder)
        self.entries = rules.list_folder(self.folder)
        self.center_card.title_label.setText(tr("Ordner"))
        self._fill_crumbs()
        self._fill_table()

    def go_up(self):
        parent = str(Path(self.folder).parent)
        if parent != self.folder:
            self.show_folder(parent)

    def search_here(self, query):
        if not query.strip():
            self.show_folder(self.folder)
            return
        self.mode = "search"
        self.entries = rules.search(self.folder, query)
        self.center_card.title_label.setText(tr("Suche") + f": {query}")
        self._fill_table()

    def show_collection(self, key="alle"):
        self.mode, self.collection_filter = "collection", key
        kwargs = {"favoriten": {"favorites": True}, "recent": {"recent": True}}.get(key, {})
        if key in rules.CATEGORY_NAMES:
            kwargs = {"category": key}
        rows = file_store.list_files(self._db, **kwargs)
        self.entries = []
        for r in rows:
            e = rules.entry(r["path"]) or {"path": r["path"], "name": r["name"] + tr(" (fehlt)"), "is_dir": False,
                                           "size": None, "modified": None, "category": r["category"]}
            self.entries.append(e)
        title = {"alle": tr("Sammlung"), "favoriten": tr("Favoriten"), "recent": tr("Zuletzt geöffnet")}.get(key, tr(key))
        self.center_card.title_label.setText(title)
        self._clear_crumbs()
        self._fill_table()

    def refresh(self):
        if self.mode == "collection":
            self.show_collection(self.collection_filter)
        elif self.mode == "folder":
            self.show_folder(self.folder)
        self._fill_usage()

    def open_item(self, file_id):
        f = file_store.get_file(file_id, self._db)
        if f:
            self.show_folder(str(Path(f["path"]).parent))
            self.select_path(f["path"])

    # ------------------------------------------------------------------ actions
    def activate(self, row):
        e = self.entries[row]
        if e["is_dir"]:
            self.show_folder(e["path"])
        else:
            self.open_selected(e["path"])

    def open_selected(self, path=None):
        path = path or (self.selected or {}).get("path")
        if not path:
            return
        f = file_store.find_by_path(path, self._db)
        if f:
            file_store.touch(f["id"], self._db)
        error = launch.launch_item("app", path)
        if error:
            QMessageBox.warning(self, tr("Konnte nicht öffnen"), error)

    def reveal(self):
        if self.selected:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.selected["path"]).parent)))

    def collect(self, paths):
        """Add files to the collection; returns their ids (folders are skipped)."""
        ids = [file_store.add_file(p, self._db) for p in paths if os.path.isfile(p)]
        self._fill_usage()
        if self.selected:
            self._show_details(self.selected)
        if self.mode == "collection":
            self.show_collection(self.collection_filter)
        return ids

    def collect_selected(self):
        if self.selected and not self.selected["is_dir"]:
            self.collect([self.selected["path"]])

    def uncollect(self):
        f = self._collected()
        if f:
            file_store.remove_file(f["id"], self._db)
            self.refresh()
            self._show_details(self.selected)

    def pick_files(self):
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Dateien zur Sammlung"), self.folder)
        self.collect(paths)

    def new_folder(self, name=None):
        if self.mode != "folder":
            return None
        if name is None:
            name, ok = QInputDialog.getText(self, tr("Neuer Ordner"), tr("Name:"))
            if not ok:
                return None
        name = name.strip().replace("/", "").replace("\\", "")
        if not name:
            return None
        target = rules.unique_target(self.folder, name)
        target.mkdir()
        self.show_folder(self.folder)
        return target

    def export_copy(self, folder=None):
        """Copy the selected file to another folder (the original stays)."""
        if not self.selected or self.selected["is_dir"]:
            return None
        folder = folder or QFileDialog.getExistingDirectory(self, tr("Kopie speichern in"))
        if not folder:
            return None
        target = rules.unique_target(folder, Path(self.selected["path"]).name)
        shutil.copy2(self.selected["path"], target)
        return target

    def select_path(self, path):
        for r, e in enumerate(self.entries):
            if os.path.normcase(e["path"]) == os.path.normcase(path):
                self.table.selectRow(r)
                if self.gallery.count():
                    self.gallery.setCurrentRow(r)
                return True
        return False

    def show_duplicates(self):
        groups = rules.duplicates([f["path"] for f in file_store.list_files(self._db) if f["exists"]])
        if not groups:
            QMessageBox.information(self, tr("Doppelte Dateien"), tr("In der Sammlung gibt es keine doppelten Dateien."))
        else:
            text = "\n\n".join("\n".join(g) for g in groups)
            QMessageBox.information(self, tr("Doppelte Dateien"), tr("{n} Gruppe(n) mit gleichem Inhalt:", n=len(groups)) + f"\n\n{text}")
        return groups

    # ------------------------------------------------------------------ drag & drop
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        ids = self.collect(paths)
        self.info_label.setText(tr("{n} zur Sammlung hinzugefügt", n=len(ids)))
        event.acceptProposedAction()

    # ------------------------------------------------------------------ internals
    def _place_clicked(self, item):
        data = item.data(Qt.UserRole)
        if not data:
            return
        kind, value = data
        if kind == "folder":
            self.show_folder(value)
        else:
            self.show_collection(value)

    def _clear_crumbs(self):
        while self.crumbs.count():
            w = self.crumbs.takeAt(0).widget()
            if w:
                w.deleteLater()

    def _fill_crumbs(self):
        self._clear_crumbs()
        for path in rules.breadcrumbs(self.folder)[-5:]:
            b = button(Path(path).name or path, "textButton")
            b.clicked.connect(lambda checked=False, p=path: self.show_folder(p))
            self.crumbs.addWidget(b)
            self.crumbs.addWidget(label("›", "dim"))
        if self.crumbs.count():
            self.crumbs.takeAt(self.crumbs.count() - 1).widget().deleteLater()
        self.crumbs.addStretch()

    def _fill_table(self):
        collected = {os.path.normcase(f["path"]) for f in file_store.list_files(self._db, limit=100000)}
        self.table.setRowCount(len(self.entries))
        for r, e in enumerate(self.entries):
            mark = "★ " if os.path.normcase(e["path"]) in collected else ""
            cells = [("▸ " if e["is_dir"] else mark) + e["name"], tr(e["category"]),
                     "" if e["is_dir"] else rules.human_size(e["size"]),
                     e["modified"].strftime("%d.%m.%Y %H:%M") if e.get("modified") else ""]
            for c, text in enumerate(cells):
                self.table.setItem(r, c, QTableWidgetItem(text))
        self._arrange()
        files = sum(1 for e in self.entries if not e["is_dir"])
        self.info_label.setText(tr("{folders} Ordner · {files} Dateien", folders=len(self.entries) - files, files=files))
        self._show_details(None)
        self._fill_usage()

    def set_layout(self, key):
        self.layout_choice = key
        self._arrange()

    def current_layout(self):
        """The user's choice, else a gallery when at least half of the files are pictures."""
        if self.layout_choice:
            return self.layout_choice
        files = [e for e in self.entries if not e["is_dir"]]
        pictures = sum(Path(e["path"]).suffix.lower() in rules.IMAGE_PREVIEW for e in files)
        return "gallery" if pictures and pictures * 2 >= len(files) else "list"

    def _arrange(self):
        key = self.current_layout()
        self.layout_buttons[key].setChecked(True)
        self.gallery.set_entries(self.entries if key == "gallery" else [])
        self.center.setCurrentWidget(self.gallery if key == "gallery" else self.table)
        if not self.entries:
            self._show_empty()

    def _show_empty(self):
        place = None
        if self.mode == "collection" and self.collection_filter in (tr("Bilder"), tr("Videos"), tr("Dokumente")):
            place = self.collection_filter
        self._empty_folder = next((str(p) for text, p in PLACES if place and text == tr(place) and p.exists()), None)
        self.empty_button.setVisible(bool(self._empty_folder))
        self.empty_button.setText(tr("Meinen Ordner „{name}“ öffnen", name=tr(place or "")))
        if self.mode == "collection":
            self.empty_text.setText(tr("Hier ist noch nichts gesammelt.\nDie Sammlung zeigt nur Dateien, die du mit "
                                    "„Zur Sammlung“ gemerkt oder hierher gezogen hast."))
        else:
            self.empty_text.setText(tr("Nichts gefunden.") if self.mode == "search" else tr("Dieser Ordner ist leer."))
        self.center.setCurrentWidget(self.empty_page)

    def _gallery_selected(self, row):
        if self.center.currentWidget() is self.gallery:
            self._show_details(self.entries[row] if 0 <= row < len(self.entries) else None)

    def _fill_usage(self):
        stats = rules.usage([dict(e, is_dir=False) for e in
                             ({"category": f["category"], "size": f["size"]}
                              for f in file_store.list_files(self._db, limit=100000))])
        if not stats:
            self.usage.setText(tr("Sammlung leer. Dateien hierher ziehen oder „Zur Sammlung“."))
            return
        lines = [f"{tr(name)}: {count} · {rules.human_size(size)}" for name, (count, size) in stats.items()]
        self.usage.setText(tr("Sammlung\n") + "\n".join(lines))

    def _selection_changed(self):
        rows = self.table.selectionModel().selectedRows()
        self._show_details(self.entries[rows[0].row()] if rows else None)

    def _collected(self):
        if not self.selected or self.selected["is_dir"]:
            return None
        return file_store.find_by_path(self.selected["path"], self._db)

    def _show_details(self, e):
        self.selected = e
        f = self._collected() if e else None
        for w in (self.fav, self.project, self.tags, self.note, self.remove_button):
            w.setEnabled(f is not None)
        self.collect_button.setEnabled(bool(e) and not e["is_dir"] and f is None)
        self.preview.clear()
        if e is None:
            self.preview.setText("")
            self.meta.setText(tr("Wähle eine Datei."))
            return
        suffix = Path(e["path"]).suffix.lower()
        if not e["is_dir"] and suffix in rules.IMAGE_PREVIEW and (e["size"] or 0) < 40 * 1024 ** 2:
            pix = load_pixmap(e["path"], 260, 220)
            if pix is not None:
                self.preview.setPixmap(pix)
            else:
                self.preview.setText(tr("Keine Vorschau möglich"))
        elif not e["is_dir"] and suffix in rules.TEXT_PREVIEW:
            text = rules.read_text_preview(e["path"], 600) or ""
            self.preview.setText(text[:600])
        else:
            self.preview.setText(tr(e["category"]))
        modified = e["modified"].strftime("%d.%m.%Y %H:%M") if e.get("modified") else "–"
        self.meta.setText(f"{e['name']}\n{tr(e['category'])} · {rules.human_size(e['size'])}\n"
                          + tr("Geändert {date}", date=modified) + f"\n{e['path']}" + (tr("\nIn der Sammlung") if f else ""))
        if f:
            self.fav.blockSignals(True)
            self.fav.setChecked(f["favorite"])
            self.fav.blockSignals(False)
            self.project.setCurrentIndex(max(0, self.project.findData(f["project_id"])))
            self.tags.setText(", ".join(tag_store.tags_for(FILE, f["id"], self._db)))
            self.note.blockSignals(True)
            self.note.setPlainText(f["note"])
            self.note.blockSignals(False)

    def _update(self, **fields):
        f = self._collected()
        if f:
            file_store.update_file(f["id"], self._db, **fields)

    def _save_tags(self):
        f = self._collected()
        if f:
            self.tags.setText(", ".join(tag_store.set_tags(FILE, f["id"], self.tags.text(), self._db)))
