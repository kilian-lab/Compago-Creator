"""Darstellung feature (Appearance): one place for the look of the whole app.

Changes apply immediately (live preview) and are saved. "Zurücksetzen" goes back to the
default look (Compago Salbei). Presets, accent colour, glass strength, blur, background animation,
reduced motion and text size; own presets can be saved, deleted, exported and imported.
A readability check warns about low contrast. The tabs Farben … Bewegung are built from the
table in ui/appearance_options.py; "↺" resets one option.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QComboBox, QFileDialog, QGridLayout, QHBoxLayout, QInputDialog,
                               QLineEdit, QMessageBox, QPushButton, QScrollArea, QSlider, QStackedWidget,
                               QVBoxLayout, QWidget)

from ...ui import appearance, fonts, glass, motion, theme
from ...ui import appearance_options as options
from ...ui.widgets.common import Card, FeaturePage, button, label
from compago.i18n import tr


class AppearanceView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("Darstellung"), tr("So sieht Compago aus – Änderungen wirken sofort in der ganzen App und "
                                        "werden gespeichert."))
        self._db = db_path
        self.settings, self.custom = appearance.load(db_path)
        self._loading = False
        row = QHBoxLayout()
        row.setSpacing(16)
        left = QVBoxLayout()
        left.setSpacing(16)
        left.addWidget(self._build_presets())
        left.addWidget(self._build_custom())
        left.addStretch()
        lw = QWidget()
        lw.setLayout(left)
        lw.setFixedWidth(420)
        row.addWidget(lw)
        right = QVBoxLayout()
        right.setSpacing(12)
        tabs = QHBoxLayout()
        group = QButtonGroup(self)
        self.tab_buttons, self.rows = {}, {}
        self.tabs = QStackedWidget()
        for key, text in [("basis", tr("Grundlagen"))] + options.GROUPS:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(len(text) * 8 + 26)
            chip.clicked.connect(lambda checked=False, k=key: self.show_tab(k))
            group.addButton(chip)
            tabs.addWidget(chip)
            self.tab_buttons[key] = chip
            self.tabs.addWidget(self._build_controls() if key == "basis" else self._build_group(key, text))
        tabs.addStretch()
        self.tab_buttons["basis"].setChecked(True)
        right.addLayout(tabs)
        right.addWidget(self.tabs, 1)
        row.addLayout(right, 1)
        self.body.addLayout(row, 1)
        self._fill()

    # ------------------------------------------------------------------ layout
    def _build_presets(self):
        card = Card(tr("Stil"))
        grid = QGridLayout()
        grid.setSpacing(8)
        self.preset_buttons = {}
        for n, (key, preset) in enumerate(appearance.PRESETS.items()):
            b = button(preset["label"], "chip")
            b.setCheckable(True)
            b.setMinimumHeight(34)
            b.clicked.connect(lambda checked=False, k=key: self.choose_preset(k))
            grid.addWidget(b, n // 2, n % 2)
            self.preset_buttons[key] = b
        card.body.addLayout(grid)
        card.body.addWidget(label(tr("Hell: „Grau-Weiß“. Alle anderen Stile sind dunkles Glas."), "dim", wrap=True))
        return card

    def _build_custom(self):
        card = Card(tr("Eigene Stile"))
        self.custom_box = QVBoxLayout()
        card.body.addLayout(self.custom_box)
        line = QHBoxLayout()
        save = button(tr("Speichern …"), "ghostButton", tr("Aktuelle Einstellungen als eigenen Stil speichern"))
        save.clicked.connect(lambda: self.save_custom())
        line.addWidget(save)
        exp = button(tr("Exportieren"), "ghostButton", opens_window=True)
        exp.clicked.connect(lambda: self.export_file())
        imp = button(tr("Importieren"), "ghostButton", opens_window=True)
        imp.clicked.connect(lambda: self.import_file())
        line.addWidget(exp)
        line.addWidget(imp)
        card.body.addLayout(line)
        return card

    def _build_controls(self):
        card = Card(tr("Feinschliff"))
        card.body.addWidget(label(tr("AKZENTFARBE"), "sectionLabel"))
        swatches = QHBoxLayout()
        for color in appearance.PALETTE:
            b = QPushButton()
            b.setObjectName("swatch")
            b.setFixedSize(28, 28)
            b.setToolTip(color)
            b.setStyleSheet(f"background: {color}; border-radius: 14px; border: 1px solid rgba(255,255,255,90);")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda checked=False, c=color: self.set_value("accent", c))
            swatches.addWidget(b)
        pick = button(tr("Eigene …"), "ghostButton")
        pick.clicked.connect(self.pick_color)
        swatches.addWidget(pick)
        self.hex = QLineEdit()
        self.hex.setObjectName("inlineEdit")
        self.hex.setPlaceholderText("#RRGGBB")
        self.hex.setMaximumWidth(110)
        self.hex.editingFinished.connect(self._hex_entered)
        swatches.addWidget(self.hex)
        swatches.addStretch()
        card.body.addLayout(swatches)

        self.sliders = {}
        for key, text, low, high, scale in (("glass", tr("GLAS-STÄRKE"), 30, 250, 100), ("blur", tr("UNSCHÄRFE"), 4, 20, 1),
                                            ("font_scale", tr("TEXTGRÖSSE"), 85, 135, 100)):
            card.body.addWidget(label(text, "sectionLabel"))
            line = QHBoxLayout()
            slider = QSlider(Qt.Horizontal)
            slider.setRange(low, high)
            slider.setTracking(False)            # apply on release, not on every pixel of a drag
            slider.valueChanged.connect(lambda v, k=key, sc=scale: self._slider(k, v / sc if sc != 1 else v))
            slider.sliderMoved.connect(lambda v, k=key, sc=scale: self._show_value(k, v / sc if sc != 1 else v))
            value = label("", "rowMeta")
            value.setFixedWidth(60)
            line.addWidget(slider, 1)
            line.addWidget(value)
            card.body.addLayout(line)
            self.sliders[key] = (slider, value, scale)
        self.animated = QCheckBox(tr("Hintergrund bewegt sich (nur auf Home, ~2 % CPU)"))
        self.animated.toggled.connect(lambda on: self.set_value("animated", on))
        self.reduced = QCheckBox(tr("Weniger Bewegung (keine Animationen)"))
        self.reduced.toggled.connect(lambda on: self.set_value("reduced_motion", on))
        card.body.addWidget(self.animated)
        card.body.addWidget(self.reduced)
        card.body.addSpacing(8)
        card.body.addWidget(label(tr("LESBARKEIT"), "sectionLabel"))
        self.check = label("", "rowMeta", wrap=True)
        card.body.addWidget(self.check)
        card.body.addStretch()
        reset = button(tr("Zurücksetzen ({name})", name=appearance.PRESETS[appearance.DEFAULT_PRESET]["label"]), "ghostButton")
        reset.clicked.connect(self.reset)
        card.body.addWidget(reset, alignment=Qt.AlignLeft)
        return card

    def show_tab(self, key):
        self.tab_buttons[key].setChecked(True)
        self.tabs.setCurrentIndex(list(self.tab_buttons).index(key))
        motion.reveal(self.tabs.currentWidget())

    def _build_group(self, group, title):
        card = Card(title)
        reset = button(tr("Alle zurücksetzen"), "ghostButton", tr("Nur „{name}“", name=title))
        reset.clicked.connect(lambda: self.reset_group(group))
        card.header.addWidget(reset)
        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(12)
        grid.setColumnStretch(1, 1)
        for n, o in enumerate([o for o in options.OPTIONS if o.group == group]):
            name = label(tr(o.label), "rowTitle")
            name.setToolTip(o.tip)
            grid.addWidget(name, n, 0)
            line = QHBoxLayout()
            self.rows[o.key] = self._build_option(o, line)
            grid.addLayout(line, n, 1)
            undo = button("↺", "iconButton", tr("Diese Einstellung zurücksetzen"))
            undo.setFixedSize(24, 24)
            undo.clicked.connect(lambda checked=False, k=o.key: self.set_value(k, options.DEFAULTS[k]))
            grid.addWidget(undo, n, 2)
        grid.setRowStretch(grid.rowCount(), 1)
        scroll = QScrollArea()
        scroll.setObjectName("plain")
        scroll.setWidgetResizable(True)
        scroll.setWidget(host)
        card.body.addWidget(scroll, 1)
        return card

    def _build_option(self, o, line):
        """Widgets of one option; returns show(value), which displays a value."""
        if o.kind == "color":
            swatch = QPushButton()
            swatch.setFixedSize(44, 26)
            swatch.setCursor(Qt.PointingHandCursor)
            swatch.clicked.connect(lambda: self.pick_option_color(o.key))
            edit = QLineEdit()
            edit.setObjectName("inlineEdit")
            edit.setMaximumWidth(110)
            edit.setPlaceholderText(tr("wie im Stil"))
            edit.editingFinished.connect(lambda: self._hex_option(o.key, edit.text()))
            line.addWidget(swatch)
            line.addWidget(edit)
            line.addStretch()

            def show(value):
                swatch.setStyleSheet(f"background: {value or 'transparent'}; border-radius: 13px; "
                                     "border: 1px solid rgba(255,255,255,90);")
                edit.setText(value or "")
        elif o.kind == "slider":
            scale = 100 if o.percent else 1
            slider = QSlider(Qt.Horizontal)
            slider.setRange(round(o.low * scale), round(o.high * scale))
            slider.setTracking(False)
            text = label("", "rowMeta")
            text.setFixedWidth(60)
            words = lambda v: f"{round(v * 100)} %" if o.percent else str(v)    # noqa: E731
            slider.valueChanged.connect(lambda v: self.set_value(o.key, v / scale if o.percent else v))
            slider.sliderMoved.connect(lambda v: text.setText(words(v / scale if o.percent else v)))
            line.addWidget(slider, 1)
            line.addWidget(text)

            def show(value):
                slider.setValue(round(value * scale))
                text.setText(words(value))
        elif o.kind == "bool":
            box = QCheckBox(o.tip)
            box.toggled.connect(lambda on: self.set_value(o.key, on))
            line.addWidget(box)
            line.addStretch()
            show = box.setChecked
        elif o.kind == "image":
            pick = button(tr("Bild wählen …"), "ghostButton", o.tip)
            pick.clicked.connect(lambda: self.pick_image(o.key))
            text = label("", "rowMeta")
            line.addWidget(pick)
            line.addWidget(text, 1)

            def show(value):
                text.setText((value.replace("\\", "/").split("/")[-1] if value else tr("kein Bild"))
                             + (tr("  – nicht gefunden") if options.missing_image(value) else ""))
        else:                                        # choice or font
            combo = QComboBox()
            if o.kind == "choice":
                rows = o.choices
            else:                                    # bundled fonts first, then the installed ones
                bundled = fonts.load()
                rows = [("", "Standard")] + [(f, fonts.label(f)) for f in bundled] + [
                    (f, f) for f in QFontDatabase.families()
                    if f not in bundled and options.clean_value(o, f) == f]
            for value, text in rows:
                combo.addItem(text, value)
            combo.activated.connect(lambda _: self.set_value(o.key, combo.currentData()))
            line.addWidget(combo)
            line.addStretch()
            show = lambda value: combo.setCurrentIndex(max(0, combo.findData(value)))    # noqa: E731
        return show

    # ------------------------------------------------------------------ state
    def _fill(self):
        self._loading = True
        s = self.settings
        for key, b in self.preset_buttons.items():
            b.setChecked(s["preset"] == key)
        self.hex.setText(s["accent"] or "")
        for key, (slider, value, scale) in self.sliders.items():
            slider.setValue(round(s[key] * scale) if scale != 1 else int(s[key]))
            value.setText(f"{round(s[key] * 100)} %" if scale != 1 else str(s[key]))
        self.animated.setChecked(s["animated"])
        self.reduced.setChecked(s["reduced_motion"])
        for key, show in self.rows.items():
            show(s[key])
        self._loading = False
        while self.custom_box.count():
            w = self.custom_box.takeAt(0).widget()
            if w:
                w.deleteLater()
        if not self.custom:
            self.custom_box.addWidget(label(tr("Noch keine eigenen Stile."), "dim"))
        for name in sorted(self.custom):
            line = QWidget()
            lay = QHBoxLayout(line)
            lay.setContentsMargins(0, 0, 0, 0)
            use = button(name, "chip")
            use.setCheckable(True)
            use.setChecked(s["preset"] == f"custom:{name}")
            use.clicked.connect(lambda checked=False, n=name: self.choose_preset(f"custom:{n}"))
            delete = button("✕", "iconButton", tr("Löschen"))
            delete.setFixedSize(24, 24)
            delete.clicked.connect(lambda checked=False, n=name: self.delete_custom(n))
            lay.addWidget(use, 1)
            rename = button("✎", "iconButton", tr("Umbenennen"))
            rename.setFixedSize(24, 24)
            rename.clicked.connect(lambda checked=False, n=name: self.rename_custom(n))
            copy = button("⧉", "iconButton", tr("Duplizieren"))
            copy.setFixedSize(24, 24)
            copy.clicked.connect(lambda checked=False, n=name: self.duplicate_custom(n))
            lay.addWidget(rename)
            lay.addWidget(copy)
            lay.addWidget(delete)
            self.custom_box.addWidget(line)
        problems = appearance.warnings(theme)
        self.check.setText(tr("Alles gut lesbar.") if not problems else "⚠ " + "\n⚠ ".join(problems))
        if theme.SEE_THROUGH and not glass.see_through():      # Phase 53: Matt-Glas needs a new window
            self.check.setText(self.check.text() + "\n"
                               + tr("Matt-Glas: Der Desktop scheint nach einem Neustart durch (Windows 11)."))

    def set_value(self, key, value):
        if self._loading:
            return
        if self.settings["preset"].startswith("custom:"):      # a tweak starts from the saved style
            self.settings["preset"] = self.custom.get(self.settings["preset"][7:], {}).get("preset", "liquid_glass")
        self.settings[key] = value
        self._apply()

    def choose_preset(self, key):
        if key.startswith("custom:"):
            self.settings = dict(self.custom.get(key[7:], appearance.DEFAULTS))
            self.settings["preset"] = key
        else:
            self.settings = dict(appearance.DEFAULTS, preset=key)    # a preset starts clean
        self._apply()

    def reset(self):
        self.settings = dict(appearance.DEFAULTS)
        self._apply()

    def pick_color(self):
        color = QColorDialog.getColor(QColor(self.settings["accent"] or theme.ACCENT_HEX), self, tr("Akzentfarbe"))
        if color.isValid():
            self.set_value("accent", color.name().upper())

    def save_custom(self, name=None):
        if name is None:
            name, ok = QInputDialog.getText(self, tr("Eigener Stil"), tr("Name:"))
            if not ok or not name.strip():
                return None
        base = dict(self.settings)
        if base["preset"].startswith("custom:"):
            base["preset"] = self.custom.get(base["preset"][7:], {}).get("preset", "liquid_glass")
        self.custom = appearance.save_custom(name, base, self._db)
        self.settings["preset"] = f"custom:{name.strip()}"
        self._apply()
        return name.strip()

    def rename_custom(self, name, new=None):
        if new is None:
            new, ok = QInputDialog.getText(self, tr("Umbenennen"), tr("Name:"), text=name)
            if not ok:
                return
        try:
            self.custom = appearance.rename_custom(name, new, self._db)
        except ValueError as error:
            QMessageBox.information(self, tr("Umbenennen"), str(error))
            return
        if self.settings["preset"] == f"custom:{name}":
            self.settings["preset"] = f"custom:{new.strip()}"
        self._apply()

    def duplicate_custom(self, name):
        self.custom, copy_name = appearance.duplicate_custom(name, self._db)
        self._fill()
        return copy_name

    def reset_group(self, group):
        for o in options.OPTIONS:
            if o.group == group:
                self.settings[o.key] = o.default
        self._apply()

    def pick_option_color(self, key):
        color = QColorDialog.getColor(QColor(self.settings[key] or "#FFFFFF"), self, tr(options.BY_KEY[key].label))
        if color.isValid():
            self.set_value(key, color.name().upper())

    def _hex_option(self, key, text):
        text = text.strip()
        if not text or options.is_hex(text):
            value = text.upper() or None
            if value != self.settings[key]:
                self.set_value(key, value)
        else:
            self.rows[key](self.settings[key])           # not a colour: show the old value again

    def pick_image(self, key, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, tr("Hintergrundbild"), "",
                                                  tr("Bilder (*.png *.jpg *.jpeg *.webp *.bmp)"))
        if path:
            self.set_value(key, path)

    def delete_custom(self, name):
        self.custom = appearance.delete_custom(name, self._db)
        if self.settings["preset"] == f"custom:{name}":
            self.settings["preset"] = appearance.DEFAULT_PRESET
        self._apply()

    def export_file(self, path=None):
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, tr("Darstellung exportieren"), tr("Compago-Darstellung.json"),
                                                  tr("JSON (*.json)"))
            if not path:
                return None
        with open(path, "w", encoding="utf-8") as f:
            f.write(appearance.export_json(self.settings))
        return path

    def import_file(self, path=None):
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, tr("Darstellung importieren"), "", tr("JSON (*.json)"))
            if not path:
                return None
        try:
            with open(path, encoding="utf-8") as f:
                self.settings = appearance.import_json(f.read())
        except (ValueError, OSError) as error:
            QMessageBox.warning(self, tr("Importieren"), tr("Konnte nicht importiert werden: {error}", error=error))
            return None
        self._apply()
        return self.settings

    # ------------------------------------------------------------------ internals
    def _apply(self):
        self.settings = appearance.clean(self.settings)
        appearance.save(self.settings, self._db)
        appearance.apply(self.settings, self.window(), self.custom)
        self._fill()

    def _show_value(self, key, value):
        _slider, label_, scale = self.sliders[key]
        label_.setText(f"{round(value * 100)} %" if scale != 1 else str(value))

    def _slider(self, key, value):
        self._show_value(key, value)
        self.set_value(key, value)

    def _hex_entered(self):
        text = self.hex.text().strip()
        if not text:
            self.set_value("accent", None)
        elif appearance.is_hex(text):
            self.set_value("accent", text.upper())
        else:
            QMessageBox.warning(self, tr("Farbe"), tr("Bitte als #RRGGBB eingeben, z. B. #8FD3F0."))
