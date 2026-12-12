"""Onboarding flow shown inside the glass card.

Pages (one visible at a time, in a QStackedWidget):
    name -> greeting -> occupation -> goals -> summary

Every page change fades the old page out and the new one in.
The main window calls `start()` and listens for `finished` (after "Fertig").
Returning users skip this and go straight to the dashboard.
"""

from PySide6.QtCore import QEasingCurve, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from compago.storage import auth_store, profile_store
from compago.ui import motion
from compago import i18n
from compago.i18n import tr

FADE_OUT_MS = 220
FADE_IN_MS = 380
GREETING_HOLD_MS = 1500          # greeting continues by itself after this
CHIPS = [tr("Schule"), tr("Studium"), tr("Arbeit"), tr("Selbstständig"), tr("Kreativ"), tr("Sonstiges")]
TOTAL_STEPS = 3                  # occupation, goals, summary



def _label(text, name, wrap=False):
    label = QLabel(text)
    label.setObjectName(name)
    label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)      # v0.64.2: a left-aligned column
    label.setWordWrap(wrap)
    return label


def _text_button(text):
    button = QPushButton(text)
    button.setObjectName("textButton")
    button.setCursor(Qt.PointingHandCursor)
    return button


def _main_button(text):
    button = QPushButton(text)
    button.setObjectName("startPrimary")
    button.setCursor(Qt.PointingHandCursor)
    button.setMinimumWidth(150)
    return button


class OnboardingFlow(QWidget):
    """Asks name, occupation and goals, then saves them via profile_store."""

    pulse_requested = Signal()   # main window connects this to the backdrop pulse
    finished = Signal()          # profile saved -> main window shows the dashboard
    recovery_key_created = Signal(str)   # a password was set -> show its key once
    restart_requested = Signal()         # another language was chosen: Compago starts again in it
    FINISH_DELAY_MS = 900        # how long "Profil gespeichert." stays visible

    def __init__(self, db_path=None, parent=None):
        super().__init__(parent)
        self._db_path = db_path
        self._name = ""
        self._password = ""      # optional; only kept in memory until "Fertig"
        self._busy = False       # True while a fade runs, so double clicks are ignored

        self.stack = QStackedWidget()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

        self.name_page = self._build_name_page()
        self.greeting_page = self._build_greeting_page()
        self.occupation_page = self._build_occupation_page()
        self.goals_page = self._build_goals_page()
        self.summary_page = self._build_summary_page()
        for page in (self.name_page, self.greeting_page, self.occupation_page,
                     self.goals_page, self.summary_page):
            effect = QGraphicsOpacityEffect(page)
            effect.setOpacity(1.0)       # Qt's default is 0.7, which looks dim
            effect.setEnabled(False)     # only on during a fade (an effect redraws offscreen)
            page.setGraphicsEffect(effect)
            self.stack.addWidget(page)

        # Greeting moves on by itself; the timer is stopped if the user is quicker.
        self._greeting_timer = QTimer(self)
        self._greeting_timer.setSingleShot(True)
        self._greeting_timer.setInterval(GREETING_HOLD_MS)
        self._greeting_timer.timeout.connect(self._leave_greeting)
        self.stack.setCurrentWidget(self.name_page)

    def start(self, profile=None):
        """Show the first page. With an existing profile, its answers are prefilled
        ("Profil neu einrichten"); they are overwritten on "Fertig"."""
        self._greeting_timer.stop()
        if profile:
            self._prefill(profile)
        self.status_label.setText("")
        self._password = ""
        self.password_input.clear()
        self.password_repeat.clear()
        self.name_hint.setText("")
        has = auth_store.has_password(self._db_path)
        self.password_input.setPlaceholderText(
            tr("Neues Passwort (leer = bisheriges behalten)") if has
            else tr("Mindestens {n} Zeichen", n=auth_store.MIN_LENGTH))
        self.finish_button.setEnabled(True)
        self.summary_back.setEnabled(True)
        for page in (self.name_page, self.greeting_page, self.occupation_page,
                     self.goals_page, self.summary_page):
            page.graphicsEffect().setOpacity(1.0)
            page.graphicsEffect().setEnabled(False)
        self._busy = False
        self.stack.setCurrentWidget(self.name_page)

    def choose_language(self, code):
        """Save the language and start Compago again in it (nothing typed is lost: the
        profile is only saved at the end, so the onboarding simply starts over)."""
        if code == i18n.language():
            return
        i18n.save(code, self._db_path)
        self.restart_requested.emit()

    # ================================================================ pages
    def _build_name_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # Phase 40: the language comes first, so everything after it (and the starter
        # workspaces) is in that language. Texts load at start, hence the restart.
        # v0.64.2: the box itself sits bottom left on the start page (main_window places it).
        self.language_box = QComboBox()
        for code, name in i18n.LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.setCurrentIndex(max(0, self.language_box.findData(i18n.language())))
        self.language_box.setToolTip(tr("Sprache"))
        self.language_box.activated.connect(lambda i: self.choose_language(self.language_box.itemData(i)))
        layout.addWidget(_label(tr("Richte dein Studio ein"), "startTitle", wrap=True))
        layout.addSpacing(8)
        layout.addWidget(_label(tr("Ein Name reicht für den Anfang, alles andere geht später"), "subtitle", wrap=True))
        layout.addSpacing(32)
        layout.addWidget(_label(tr("Name"), "fieldLabel"))
        layout.addSpacing(8)
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText(tr("Dein Name"))
        layout.addWidget(self.name_input)
        layout.addSpacing(20)
        layout.addWidget(_label(tr("Passwort (optional)"), "fieldLabel"))
        layout.addSpacing(8)
        # Optional app password: Compago then asks for it at every start.
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        self.password_input.setPlaceholderText(tr("Passwort (optional)"))
        self.password_repeat = QLineEdit()
        self.password_repeat.setEchoMode(QLineEdit.Password)
        self.password_repeat.setPlaceholderText(tr("Passwort wiederholen"))
        self.password_repeat.hide()                    # appears once a password is typed
        self.password_input.textChanged.connect(
            lambda text: self.password_repeat.setVisible(bool(text)))
        self.name_hint = _label("", "status", wrap=True)
        layout.addWidget(self.password_input)
        self.password_input.returnPressed.connect(self.submit_name)
        layout.addSpacing(8)
        layout.addWidget(self.password_repeat)
        self.password_repeat.returnPressed.connect(self.submit_name)
        layout.addSpacing(12)
        layout.addWidget(self.name_hint)
        layout.addSpacing(12)
        self.submit_button = _main_button(tr("Weiter"))
        layout.addWidget(self.submit_button)

        self.submit_button.clicked.connect(self.submit_name)
        self.name_input.returnPressed.connect(self.submit_name)
        return page

    def _build_greeting_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(8)
        layout.addStretch()
        self.greeting_label = _label("", "greeting", wrap=True)
        layout.addWidget(self.greeting_label)
        layout.addWidget(_label(tr("Schön, dich kennenzulernen."), "subgreeting"))
        layout.addSpacing(14)
        self.start_button = _main_button(tr("Los geht's"))
        layout.addWidget(self.start_button, alignment=Qt.AlignCenter)
        layout.addStretch()
        self.start_button.clicked.connect(self._leave_greeting)
        return page

    def _build_occupation_page(self):
        page, layout = self._question_page(1, tr("Was machst du?"))

        self.occupation_input = QLineEdit()
        self.occupation_input.setPlaceholderText(tr("z. B. Schüler, Entwicklerin, Musiker …"))
        self.occupation_input.returnPressed.connect(self._submit_occupation)
        self.occupation_input.textEdited.connect(self._sync_chips)
        layout.addWidget(self.occupation_input)

        grid = QGridLayout()
        grid.setSpacing(8)
        self.chips = {}
        for i, text in enumerate(CHIPS):
            chip = QPushButton(text)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setCursor(Qt.PointingHandCursor)
            chip.toggled.connect(lambda on, t=text: self._chip_toggled(t, on))
            grid.addWidget(chip, i // 3, i % 3)
            self.chips[text] = chip
        layout.addLayout(grid)
        layout.addStretch()

        self.occupation_back, self.occupation_next = self._nav_row(layout, tr("Weiter"))
        self.occupation_back.clicked.connect(lambda: self._go_to(self.name_page))
        self.occupation_next.clicked.connect(self._submit_occupation)
        return page

    def _build_goals_page(self):
        page, layout = self._question_page(2, tr("Was möchtest du erreichen?"))

        self.goals_input = QPlainTextEdit()
        self.goals_input.setPlaceholderText(
            tr("z. B. Ordnung in meine Projekte bringen, mehr lernen, ein Ziel verfolgen …")
        )
        line = self.goals_input.fontMetrics().lineSpacing()
        self.goals_input.setFixedHeight(int(line * 4 + 20))   # about 4 lines visible
        layout.addWidget(self.goals_input)
        layout.addStretch()

        self.goals_back, self.goals_next = self._nav_row(layout, tr("Weiter"))
        self.goals_back.clicked.connect(lambda: self._go_to(self.occupation_page))
        self.goals_next.clicked.connect(self._submit_goals)
        return page

    def _build_summary_page(self):
        page, layout = self._question_page(3, "")
        self.summary_title = self._question_label   # reuse the title slot: "Alles klar, …"

        for key, attr in ((tr("Was du machst"), "summary_occupation"),
                          (tr("Was du erreichen möchtest"), "summary_goals")):
            layout.addWidget(_label(key, "summaryKey"))
            value = _label("", "summaryValue", wrap=True)
            setattr(self, attr, value)
            layout.addWidget(value)
        layout.addStretch()

        self.status_label = _label("", "status")
        layout.addWidget(self.status_label)
        self.summary_back, self.finish_button = self._nav_row(layout, tr("Fertig"))
        self.summary_back.clicked.connect(lambda: self._go_to(self.goals_page))
        self.finish_button.clicked.connect(self._finish)
        return page

    # --- shared page pieces ----------------------------------------------
    def _question_page(self, step, question):
        """Page skeleton: step indicator + question title. Returns (page, layout)."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(_label(tr("Schritt {n} von {total}", n=step, total=TOTAL_STEPS), "step"))
        self._question_label = _label(question, "question", wrap=True)
        layout.addWidget(self._question_label)
        return page, layout

    def _nav_row(self, layout, next_text):
        """Bottom row: small 'Zurück' on the left, main button on the right."""
        row = QHBoxLayout()
        back = _text_button(tr("‹ Zurück"))
        forward = _main_button(next_text)
        row.addWidget(back)
        row.addStretch()
        row.addWidget(forward)
        layout.addLayout(row)
        return back, forward

    # ============================================================ behaviour
    def submit_name(self):
        name = self.name_input.text().strip()
        if not name:
            self._flash_error(self.name_input)
            return
        password = self.password_input.text()
        if password:
            if len(password) < auth_store.MIN_LENGTH:
                self.name_hint.setText(tr("Das Passwort braucht mindestens {n} Zeichen.", n=auth_store.MIN_LENGTH))
                self._flash_error(self.password_input)
                return
            if password != self.password_repeat.text():
                self.name_hint.setText(tr("Die beiden Passwörter sind nicht gleich."))
                self._flash_error(self.password_repeat)
                return
        self.name_hint.setText("")
        self._password = password
        self._name = name
        self.greeting_label.setText(tr("Willkommen in Compago Creator, {name}.", name=name))
        self.pulse_requested.emit()
        self._go_to(self.greeting_page)

    def _leave_greeting(self):
        self._greeting_timer.stop()
        if self.stack.currentWidget() is self.greeting_page:
            self._go_to(self.occupation_page)

    def _chip_toggled(self, text, on):
        """Add or remove the chip's word in the comma-separated answer."""
        parts = [p.strip() for p in self.occupation_input.text().split(",") if p.strip()]
        if on and text not in parts:
            parts.append(text)
        elif not on and text in parts:
            parts.remove(text)
        self.occupation_input.setText(", ".join(parts))

    def _sync_chips(self, text):
        """When the user types, keep each chip's on/off state matching the field."""
        parts = {p.strip() for p in text.split(",")}
        for label, chip in self.chips.items():
            chip.blockSignals(True)          # don't trigger _chip_toggled here
            chip.setChecked(label in parts)
            chip.blockSignals(False)

    def _submit_occupation(self):
        if not self.occupation_input.text().strip():
            self._flash_error(self.occupation_input)
            return
        self.pulse_requested.emit()
        self._go_to(self.goals_page)

    def _submit_goals(self):
        goals = self.goals_input.toPlainText().strip()
        if not goals:
            self._flash_error(self.goals_input)
            return
        self.summary_title.setText(tr("Alles klar, {name}.", name=self._name))
        self.summary_occupation.setText(self.occupation_input.text().strip())
        self.summary_goals.setText(goals if len(goals) <= 140 else goals[:139] + "…")
        self.status_label.setText("")
        self.finish_button.setEnabled(True)
        self.pulse_requested.emit()
        self._go_to(self.summary_page)

    def _finish(self):
        profile_store.save_profile(
            self._name,
            self.occupation_input.text().strip(),
            self.goals_input.toPlainText().strip(),
            self._db_path,
        )
        if self._password:
            auth_store.set_password(self._password, self._db_path)
            auth_store.reset_failures(self._db_path)
            key = auth_store.create_recovery_key(self._db_path)
            self._password = ""
            self.password_input.clear()
            self.password_repeat.clear()
            QTimer.singleShot(self.FINISH_DELAY_MS, lambda: self.recovery_key_created.emit(key))
        self.pulse_requested.emit()
        # Confirm briefly, then hand over to the dashboard.
        self.status_label.setText(tr("✓  Profil gespeichert."))
        self.finish_button.setEnabled(False)
        self.summary_back.setEnabled(False)
        QTimer.singleShot(self.FINISH_DELAY_MS, self.finished.emit)

    @property
    def name(self):
        return self._name

    def _prefill(self, profile):
        self._name = profile["name"] or ""
        self.name_input.setText(self._name)
        self.occupation_input.setText(profile["occupation"] or "")
        self._sync_chips(self.occupation_input.text())
        self.goals_input.setPlainText(profile["goals"] or "")

    # --- transitions -------------------------------------------------------
    def _go_to(self, page):
        """Fade the current page out, switch, fade the new page in."""
        current = self.stack.currentWidget()
        if self._busy or page is current:
            return
        self._busy = True
        self._anim = self._fade(current, 1.0, 0.0, FADE_OUT_MS, QEasingCurve.InQuad)
        self._anim.finished.connect(lambda: self._fade_in(page))
        self._anim.start()

    def _fade_in(self, page):
        self.stack.setCurrentWidget(page)
        self._anim = self._fade(page, 0.0, 1.0, FADE_IN_MS, QEasingCurve.OutCubic)
        self._anim.finished.connect(lambda: self._arrived(page))
        self._anim.start()

    def _arrived(self, page):
        self._busy = False
        if page is self.greeting_page:
            self._greeting_timer.start()
        focus = {self.name_page: self.name_input,
                 self.occupation_page: self.occupation_input,
                 self.goals_page: self.goals_input}.get(page)
        if focus:
            focus.setFocus()

    def _fade(self, page, start, end, ms, curve):
        effect = page.graphicsEffect()
        effect.setEnabled(True)
        effect.setOpacity(start)
        anim = motion.Tween(self, start, end, ms, QEasingCurve(curve))
        anim.valueChanged.connect(effect.setOpacity)
        if end >= 1.0:
            anim.finished.connect(lambda: effect.setEnabled(False))
        return anim

    def is_idle(self):
        """True when no page transition is running (handy for tests)."""
        return not self._busy

    # --- feedback ------------------------------------------------------------
    def _flash_error(self, widget):
        """Briefly turn a field's border pink."""
        self._set_error(widget, True)
        card = self.parentWidget()
        from compago.ui import live
        live.shake(card if card is not None else self)
        QTimer.singleShot(600, widget, lambda: self._set_error(widget, False))

    @staticmethod
    def _set_error(widget, on):
        widget.setProperty("error", on)
        # Qt only re-reads property selectors after an explicit re-polish.
        widget.style().unpolish(widget)
        widget.style().polish(widget)
