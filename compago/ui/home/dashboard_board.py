"""The widgets of Home in a 12-column grid, with an edit mode.

Edit mode ("Anpassen"): every widget gets a bar – drag it by ⠿, ◂ ▸ move it (without a
mouse drag), width, height, … settings, × removes it. Every change is saved at once.
"""

from PySide6.QtCore import QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QComboBox, QGridLayout, QHBoxLayout, QInputDialog, QLineEdit, QMenu,
                               QMessageBox, QPlainTextEdit, QVBoxLayout, QWidget)

from ...core import dashboard as rules
from ...core import first_steps
from ...storage import settings_store
from .. import motion, theme
from ..dot_field import vivid
from ..widgets.common import button, label
from ..widgets.forms import FormDialog
from .creator_cards import TYPES as CREATOR_TYPES
from .studio_cards import TYPES as STUDIO_TYPES
from .extra_cards import TYPES as EXTRA_TYPES
from .streak_card import StreakCard
from .work_cards import TYPES as WORK_TYPES
from .obs_card import TYPES as OBS_TYPES
from ...integrations import obs
from compago.i18n import tr

TYPES = {**EXTRA_TYPES, **WORK_TYPES, **CREATOR_TYPES, **STUDIO_TYPES, **OBS_TYPES, "streak": StreakCard}
OBS_KEY = "dashboards_obs"                    # Phase 61: the OBS card was put on Home once

KEY = "dashboards"
UPGRADED_KEY = "dashboards_phase34"
CREATOR_KEY = "dashboards_phase55"           # the "Creator" view was added once
STUDIO_KEY = "dashboards_phase58"            # the Creator view became the studio view once
MIME = "application/x-compago-widget"
HEIGHT, TALL = 210, 380


class ConfigDialog(FormDialog):
    """Settings of one widget: title, number of rows, or the text."""

    def __init__(self, w, parent=None):
        super().__init__(tr("Widget einstellen"), parent, width=380)
        self.title = self.add_row(tr("TITEL"), QLineEdit(w["config"].get("title", "")))
        self.title.setPlaceholderText(tr(rules.WIDGETS[w["type"]][0]))
        self.rows = self.text = None
        if w["type"] == "text":
            self.text = QPlainTextEdit(w["config"].get("text", ""))
            self.text.setFixedHeight(140)
            self.add_row(tr("TEXT"), self.text)
        elif w["type"] not in ("section", "system", "processes", "channel", "activity_graph", "next_up", "blitz",
                               "dayplan"):
            self.rows = QComboBox()
            for n in rules.ROWS:
                self.rows.addItem(tr("{n} Zeilen", n=n), n)
            self.rows.setCurrentIndex(self.rows.findData(w["config"].get("rows", 5)))
            self.add_row(tr("ZEILEN"), self.rows)
        self.finish()

    def config(self):
        out = {"title": self.title.text().strip()}
        if self.text is not None:
            out["text"] = self.text.toPlainText()
        if self.rows is not None:
            out["rows"] = self.rows.currentData()
        return out


class _Grip(QWidget):
    """The ⠿ handle: starts the drag."""

    def __init__(self, tile):
        super().__init__(tile)
        self.tile = tile
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 0, 6, 0)
        row.addWidget(label("⠿", "muted"))
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip(tr("Ziehen: verschieben"))

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton:
            drag = QDrag(self.tile)
            mime = QMimeData()
            mime.setData(MIME, str(self.tile.widget["id"]).encode())
            drag.setMimeData(mime)
            drag.setPixmap(self.tile.grab().scaledToWidth(180, Qt.SmoothTransformation))
            drag.exec(Qt.MoveAction)


class Tile(QWidget):
    dropped = Signal(int, int)              # dragged widget id, put before this id
    action = Signal(str, int)               # "left"/"right"/"width"/"tall"/"config"/"remove", widget id

    def __init__(self, w, card, parent=None):
        super().__init__(parent)
        self.widget, self.card = w, card
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        self.bar = QWidget()
        bar = QHBoxLayout(self.bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(2)
        bar.addWidget(_Grip(self))
        bar.addStretch()
        self.buttons = {}
        for key, text, tip in (("left", "◂", tr("Nach vorn")), ("right", "▸", tr("Nach hinten")),
                               ("width", tr(rules.WIDTH_LABEL[w["w"]]), tr("Breite ändern")),
                               ("tall", "↕", tr("Höhe umschalten")), ("config", "…", tr("Einstellen")),
                               ("remove", "×", tr("Entfernen (deine Daten bleiben)"))):
            b = button(text, "iconButton", tip)
            b.setFixedSize(38 if key == "width" else 26, 26)
            b.clicked.connect(lambda checked=False, k=key: self.action.emit(k, w["id"]))
            bar.addWidget(b)
            self.buttons[key] = b
        self.bar.hide()
        col.addWidget(self.bar)
        col.addWidget(card, 1)
        if w["type"] != "section":
            card.setMinimumHeight(TALL if w["tall"] else HEIGHT)
            card.set_hoverable()

    def set_editing(self, on):
        self.bar.setVisible(on)
        self.setAcceptDrops(on)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(MIME):
            event.acceptProposedAction()

    def dropEvent(self, event):
        moved = int(bytes(event.mimeData().data(MIME)))
        event.acceptProposedAction()
        self.dropped.emit(moved, self.widget["id"])


class DashboardBoard(QWidget):
    open_requested = Signal(str, int)
    create_requested = Signal(str)
    feature_requested = Signal(str)
    focus_requested = Signal(object, int)      # project id (or None), minutes
    changed = Signal()

    def __init__(self, fixed_cards, db_path=None, parent=None):
        """`fixed_cards`: {type: card} – cards that live as long as Home (live readings)."""
        super().__init__(parent)
        self._db = db_path
        self.fixed = fixed_cards
        stored = settings_store.get(KEY, None, db_path)
        self.state = rules.clean(stored)
        if stored is None:                        # Phase 40: a brand-new user starts with "Erste Schritte"
            self.state = rules.clean(rules.first_start())
            settings_store.set(KEY, self.state, db_path)
            settings_store.set(UPGRADED_KEY, True, db_path)
        elif first_steps.all_done(db_path) and rules.drop_kind(self.state, "start"):
            settings_store.set(KEY, self.state, db_path)      # all done last time: it goes now
        if stored is not None and not settings_store.get(UPGRADED_KEY, False, db_path):
            if rules.upgrade(self.state):         # an untouched old standard view only
                settings_store.set(KEY, self.state, db_path)
            settings_store.set(UPGRADED_KEY, True, db_path)
        if not settings_store.get(CREATOR_KEY, False, db_path):
            if rules.add_creator_board(self.state):   # Phase 55: one new first view, nothing else changes
                settings_store.set(KEY, self.state, db_path)
            settings_store.set(CREATOR_KEY, True, db_path)
        if not settings_store.get(STUDIO_KEY, False, db_path):
            if rules.studio_upgrade(self.state):      # Phase 58: the old Creator view, if untouched
                settings_store.set(KEY, self.state, db_path)
            settings_store.set(STUDIO_KEY, True, db_path)
        if obs.configured(db_path) and not settings_store.get(OBS_KEY, False, db_path):
            if rules.add(rules.board(self.state), "obs", 4):  # Phase 61: OBS set up -> its card on Home, once
                settings_store.set(KEY, self.state, db_path)
            settings_store.set(OBS_KEY, True, db_path)
        self.editing = False
        self.tiles, self._narrow = [], None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(12)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.chips_row = QHBoxLayout()
        self.chips_row.setSpacing(6)
        head.addLayout(self.chips_row)
        head.addStretch()
        self.tools = QWidget()
        tools = QHBoxLayout(self.tools)
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(6)
        self.add_button = button(tr("+ Widget"), "ghostButton")
        self.add_button.clicked.connect(self._add_menu)
        new = button(tr("+ Ansicht"), "ghostButton", tr("Eine weitere Ansicht, z. B. „Fokus“"))
        new.clicked.connect(self._preset_menu)
        self.new_button = new
        more = button(tr("Mehr …"), "ghostButton")
        more.clicked.connect(self._more_menu)
        self.more_button = more
        for b in (self.add_button, new, more):
            tools.addWidget(b)
        self.tools.hide()
        head.addWidget(self.tools)
        self.edit_button = button(tr("Anpassen"), "chip", tr("Widgets verschieben, hinzufügen, entfernen"))
        self.edit_button.setCheckable(True)
        self.edit_button.setMinimumWidth(92)
        self.edit_button.toggled.connect(self.set_editing)
        head.addWidget(self.edit_button)
        outer.addLayout(head)

        self.empty = label(tr("Diese Ansicht ist leer. Mit „Anpassen“ → „+ Widget“ füllst du sie."), "dim")
        outer.addWidget(self.empty)
        self.grid = QGridLayout()
        self.grid.setSpacing(theme.opt("gap"))
        for c in range(12):
            self.grid.setColumnStretch(c, 1)
        outer.addLayout(self.grid)
        self._hidden = QWidget(self)               # keeps cards that are not on this board
        self._hidden.hide()
        self.rebuild()

    def refresh_look(self):
        self.grid.setSpacing(theme.opt("gap"))

    # --- state -----------------------------------------------------------------------
    @property
    def board(self):
        return rules.board(self.state)

    def save(self):
        self.state = rules.clean(self.state)
        settings_store.set(KEY, self.state, self._db)
        self.rebuild()
        self.load()

    def set_editing(self, on):
        self.editing = on
        self.edit_button.setChecked(on)
        self.edit_button.setText(tr("Fertig") if on else tr("Anpassen"))
        self.tools.setVisible(on)
        for t in self.tiles:
            t.set_editing(on)

    # --- building --------------------------------------------------------------------
    # v0.65.1: every kind of widget is lit in the colour of what it shows (Apple's system colours,
    # toned for the dark base): planning orange, ideas yellow, people cyan, focus indigo, tasks mint,
    # deadlines red; growth and numbers in the accent. System cards stay plain grey glass.
    WASHES = {"calendar": "#FF9F0A", "upcoming_posts": "#FF9F0A", "dayplan": "#FF9F0A",
              "deadlines": "#FF453A", "ideas": "#FFD60A", "blitz": "#FFD60A", "channel": "#64D2FF",
              "focus": "#5E5CE6", "next_up": "#5E5CE6", "tasks": "#66D4CF", "streak": "#66D4CF",
              "week": "#66D4CF", "continue": "#66D4CF", "projects": "#64D2FF", "recent_projects": "#64D2FF",
              "growth": "accent", "growth_chart": "accent", "creator_week": "accent", "post_mix": "#64D2FF",
              "start": "accent", "activity": "#8E8E93", "activity_graph": "#8E8E93", "obs": "#FF453A"}

    def _card(self, w):
        kind = w["type"]
        if kind in self.fixed:
            card = self.fixed[kind]
        elif kind == "section":
            card = label("", "sectionLabel")
            card.setMinimumHeight(28)
        else:
            card = TYPES[kind]()
            for name in ("open_requested", "create_requested", "feature_requested", "focus_requested"):
                if hasattr(card, name):
                    getattr(card, name).connect(getattr(self, name))
            if hasattr(card, "dismiss_requested"):
                card.dismiss_requested.connect(self.dismiss_start)
            if hasattr(card, "changed"):           # e.g. a task ticked off: the other widgets follow
                card.changed.connect(self.load)
        title = w["config"].get("title") or tr(rules.WIDGETS[kind][0])
        if kind == "section":
            card.setText(title)
        else:
            card.title_label.setText(title)
        card.config = w["config"]
        wash = self.WASHES.get(kind)
        if wash and hasattr(card, "set_wash"):
            card.set_wash(vivid(theme.ACCENT_HEX) if wash == "accent" else wash)
        if hasattr(card, "max_rows"):
            card.max_rows = w["config"].get("rows", 5)
        return card

    def rebuild(self):
        for card in self.fixed.values():           # rescue them before their tile goes away
            card.setParent(self._hidden)
        for t in self.tiles:
            self.grid.removeWidget(t)
            t.hide()
            t.deleteLater()
        self.tiles = []
        for w in self.board["widgets"]:
            card = self._card(w)
            tile = Tile(w, card)
            card.show()
            tile.dropped.connect(self.drop)
            tile.action.connect(self.act)
            tile.set_editing(self.editing)
            self.tiles.append(tile)
        self.empty.setVisible(not self.tiles)
        self._fill_chips()
        self.arrange()

    def arrange(self):
        by_id = {t.widget["id"]: t for t in self.tiles}
        for t in self.tiles:
            self.grid.removeWidget(t)
        for w, r, c, span in rules.place(self.board["widgets"], self.width()):
            self.grid.addWidget(by_id[w["id"]], r, c, 1, span)
        self._narrow = self.width() < rules.NARROW

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if (self.width() < rules.NARROW) != self._narrow:
            self.arrange()

    def _fill_chips(self):
        while self.chips_row.count():
            w = self.chips_row.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        self.chips = []
        if len(self.state["boards"]) < 2:
            return
        for i, b in enumerate(self.state["boards"]):
            chip = button(b["name"], "chip")
            chip.setCheckable(True)
            chip.setChecked(i == self.state["active"])
            chip.setMinimumWidth(len(b["name"]) * 8 + 28)
            chip.clicked.connect(lambda checked=False, n=i: self.switch(n))
            self.chips_row.addWidget(chip)
            self.chips.append(chip)

    def load(self):
        for t in self.tiles:
            if hasattr(t.card, "load"):
                t.card.load(self._db)

    # --- changes ---------------------------------------------------------------------
    def switch(self, index):
        self.state["active"] = index
        self.save()
        motion.reveal(self)
        self.changed.emit()

    def add_widget(self, kind):
        if rules.add(self.board, kind):
            self.save()

    def dismiss_start(self):
        """"Erste Schritte" closed: off every view, it does not come back by itself."""
        if rules.drop_kind(self.state, "start"):
            self.save()

    def add_board(self, name, preset):
        if len(self.state["boards"]) >= rules.MAX_BOARDS or not name.strip():
            return False
        self.state["boards"].append(rules.new_board(name.strip(), preset))
        self.switch(len(self.state["boards"]) - 1)
        return True

    def rename_board(self, name):
        if name.strip():
            self.board["name"] = name.strip()
            self.save()

    def remove_board(self):
        if len(self.state["boards"]) > 1:
            del self.state["boards"][self.state["active"]]
            self.switch(0)

    def reset_board(self):
        """This view back to the standard widgets (other views stay)."""
        self.board["widgets"] = rules.new_board("", "Standard")["widgets"]
        self.save()

    def drop(self, moved, before):
        """Onto a widget further back: after it; further forward: before it."""
        ids = [w["id"] for w in self.board["widgets"]]
        if moved not in ids or before not in ids or moved == before:
            return
        target = before
        if ids.index(moved) < ids.index(before):
            after = ids.index(before) + 1
            target = ids[after] if after < len(ids) else None
        rules.move(self.board, moved, target)
        self.save()

    def act(self, name, widget_id):
        widgets = self.board["widgets"]
        index = next(i for i, w in enumerate(widgets) if w["id"] == widget_id)
        w = widgets[index]
        if name == "remove":
            rules.remove(self.board, widget_id)
        elif name == "width":
            if w["type"] == "section":
                return
            w["w"] = rules.WIDTHS[(rules.WIDTHS.index(w["w"]) + 1) % len(rules.WIDTHS)]
        elif name == "tall":
            w["tall"] = not w["tall"]
        elif name == "left" and index:
            widgets[index - 1], widgets[index] = w, widgets[index - 1]
        elif name == "right" and index < len(widgets) - 1:
            widgets[index + 1], widgets[index] = w, widgets[index + 1]
        elif name == "config":
            dialog = ConfigDialog(w, self)
            if not dialog.exec():
                return
            w["config"] = dialog.config()
        self.save()

    # --- menus -----------------------------------------------------------------------
    def _below(self, b):
        return b.mapToGlobal(QPoint(0, b.height() + 4))

    def _add_menu(self):
        menu = QMenu(self)
        actions = {}
        for kind in rules.available(self.board):
            title, text = (tr(x) for x in rules.WIDGETS[kind])
            actions[kind] = menu.addAction(f"{title}  –  {text}")
        chosen = menu.exec(self._below(self.add_button))
        for kind, action in actions.items():
            if action is chosen:
                self.add_widget(kind)

    def _preset_menu(self):
        menu = QMenu(self)
        actions = {p: menu.addAction(tr("Vorlage „{name}“", name=p)) for p in rules.PRESETS}
        chosen = menu.exec(self._below(self.new_button))
        preset = next((p for p, a in actions.items() if a is chosen), None)
        if preset is None:
            return
        name, ok = QInputDialog.getText(self, tr("Neue Ansicht"), tr("Name:"), text=preset)
        if ok and not self.add_board(name, preset):
            QMessageBox.information(self, tr("Neue Ansicht"), tr("Mehr als {n} Ansichten gehen nicht.", n=rules.MAX_BOARDS))

    def _more_menu(self):
        menu = QMenu(self)
        rename = menu.addAction(tr("Ansicht umbenennen …"))
        reset = menu.addAction(tr("Auf Standard zurücksetzen"))
        delete = menu.addAction(tr("Ansicht löschen"))
        delete.setEnabled(len(self.state["boards"]) > 1)
        chosen = menu.exec(self._below(self.more_button))
        if chosen is rename:
            name, ok = QInputDialog.getText(self, tr("Umbenennen"), tr("Name:"), text=self.board["name"])
            if ok:
                self.rename_board(name)
        elif chosen is reset:
            if QMessageBox.question(self, tr("Zurücksetzen"), tr("Die Widgets dieser Ansicht auf Standard setzen? "
                                    "Deine Daten bleiben.")) == QMessageBox.Yes:
                self.reset_board()
        elif chosen is delete:
            if QMessageBox.question(self, tr("Löschen"), tr("Ansicht „{name}“ löschen? Deine Daten bleiben.",
                                       name=self.board["name"])) == QMessageBox.Yes:
                self.remove_board()
