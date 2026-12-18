"""Werkzeuge (Phase 55/56): helpers for writing posts.

Phase 56 (07.12.2026, "yes lets connect AI in the tools tab to help the user"): the first chip is
the KI-Assistent – Claude writes titles, a description, a Shorts script, captions per platform and
video ideas, with the creator's own Anthropic key (integrations/claude_ai.py). The other four tools
stay local, plain rules and templates: Text-Check, Titel, Beschreibung, Hashtags.
"""

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QPlainTextEdit,
                               QStackedWidget, QVBoxLayout, QWidget)

from ...core import creator_tools as tools
from ...integrations import ai_agent, claude_ai, local_ai
from ...storage import content_store
from ...ui.widgets.common import Card, FeaturePage, button, clear_list, label, scroll_list
from ...ui.widgets.forms import FormDialog
from ..planner.view import PlatformDot
from compago.i18n import tr

MODES = (("chat", tr("KI-Chat")), ("assistant", tr("KI-Assistent")), ("check", tr("Text-Check")), ("titles", tr("Titel")), ("description", tr("Beschreibung")),
         ("hashtags", tr("Hashtags")))


# task -> (chip, topic placeholder, notes placeholder)
AI_TASKS = {
    "titles": (tr("10 Titel"), tr("Worum geht das Video? z. B. Licht für YouTube"),
               tr("Was ist besonders? Zielgruppe, Ton, Stichworte …")),
    "description": (tr("Beschreibung"), tr("Worum geht das Video?"),
                    tr("Inhalt, Links, Kapitel mit Zeiten (0:00 Intro …) – Claude erfindet keine Zeiten")),
    "shorts": (tr("Shorts-Skript"), tr("Worum geht der Short?"), tr("Die eine Sache, die hängen bleiben soll …")),
    "captions": (tr("Captions"), tr("Worum geht der Beitrag? (kurz)"),
                 tr("Dein Text – Claude macht daraus eine Caption je Plattform")),
    "ideas": (tr("Video-Ideen"), tr("Optional: wovon willst du mehr machen?"),
              tr("Optional: was gerade gut lief, was du nicht mehr machen willst …")),
}
AI_EMPTY = {
    "titles": tr("Thema eintragen und „Erstellen“ klicken: Claude schlägt 10 verschiedene Titel vor."),
    "ideas": tr("Claude schaut auf deinen Kanal, deine geplanten Beiträge und gespeicherten Ideen und schlägt "
                "8 neue Videos vor. Gute kannst du direkt unter Ideen speichern."),
}


def copy(text):
    QGuiApplication.clipboard().setText(text)


def editor(placeholder, height=None):
    box = QPlainTextEdit()
    box.setPlaceholderText(placeholder)
    if height:
        box.setFixedHeight(height)
    return box


AI_KEY_STEPS = tr("So bekommst du den Schlüssel (einmalig, etwa 3 Minuten):\n"
                  "1. console.anthropic.com öffnen und ein Konto anlegen.\n"
                  "2. Unter „Billing“ ein kleines Guthaben aufladen (5 $ reichen für weit über hundert Vorschläge).\n"
                  "3. „API Keys“ → „Create Key“, kopieren und hier einfügen.\n\n"
                  "Der Schlüssel bleibt verschlüsselt auf diesem PC und geht nur an Anthropic.")


class AiKeyDialog(FormDialog):
    """Paste the creator's own Anthropic API key (claude_ai)."""

    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("KI einrichten"), parent, width=520)
        self._db = db_path
        self.add_row("", label(AI_KEY_STEPS, "bodyText", wrap=True))
        self.key = QLineEdit(claude_ai.api_key(db_path) or "")
        self.key.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.key.setPlaceholderText("sk-ant-…")
        self.add_row(tr("API-SCHLÜSSEL"), self.key)
        self.error = label("", "dim", wrap=True)
        self.layout_.addWidget(self.error)
        self.finish()

    def accept(self):
        try:
            claude_ai.set_api_key(self.key.text(), self._db)
        except ValueError as error:
            self.error.setText(str(error))
            return
        super().accept()


LOCAL_STEPS = tr("Lokale KI einrichten (einmalig, kostenlos):\n"
                 "1. ollama.com öffnen, Ollama herunterladen und installieren. Es läuft danach unten rechts in "
                 "der Taskleiste.\n"
                 "2. Hier „Modell laden“ klicken – einmal etwa {size}.\n\n"
                 "Danach schreibt die KI auf deinem PC: ohne Internet, ohne Kosten, nichts geht nach außen. "
                 "Mit einer Grafikkarte geht es schnell.").format(size=local_ai.DEFAULT_SIZE)


class LocalAiDialog(FormDialog):
    """Ollama: is it running, which models are there, load the default one (local_ai)."""

    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("Lokale KI einrichten"), parent, width=540)
        self._db = db_path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-ollama")
        self._job = None
        self._progress = 0.0
        self._poll = QTimer(self)
        self._poll.setInterval(250)
        self._poll.timeout.connect(self._check_pull)
        self.steps = self.add_row("", label(LOCAL_STEPS, "bodyText", wrap=True))
        links = QHBoxLayout()
        site = button(tr("ollama.com öffnen"), "ghostButton")
        site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://ollama.com/download")))
        links.addWidget(site)
        again = button(tr("Erneut prüfen"), "ghostButton")
        again.clicked.connect(self.check)
        links.addWidget(again)
        links.addStretch()
        self.layout_.addLayout(links)
        self.state = label("", "rowMeta", wrap=True)
        self.layout_.addWidget(self.state)
        self.model = QComboBox()
        self.add_row(tr("MODELL"), self.model)
        self.pull_button = button(tr("Modell laden ({model}, {size})").format(
            model=local_ai.DEFAULT_MODEL, size=local_ai.DEFAULT_SIZE), "")
        self.pull_button.clicked.connect(self.pull)
        self.layout_.addWidget(self.pull_button, alignment=Qt.AlignLeft)
        self.error = label("", "dim", wrap=True)
        self.layout_.addWidget(self.error)
        self.finish()
        self.check()

    def check(self):
        installed = local_ai.models()
        self.model.clear()
        for name in installed or []:
            self.model.addItem(name)
        current = claude_ai.local_model(self._db)
        if current in (installed or []):
            self.model.setCurrentText(current)
        if installed is None:
            self.state.setText(tr("Ollama läuft nicht oder ist noch nicht installiert."))
        else:
            self.state.setText(tr("Ollama läuft · {n} Modelle geladen").format(n=len(installed)))
        self.pull_button.setVisible(installed is not None and local_ai.DEFAULT_MODEL not in installed)
        self.pull_button.setEnabled(self._job is None)

    def pull(self):
        if self._job is not None:
            return
        self._progress = 0.0
        self.pull_button.setEnabled(False)
        self.error.setText(tr("Lädt … das dauert ein paar Minuten."))
        self._job = self._pool.submit(local_ai.pull, local_ai.DEFAULT_MODEL,
                                      lambda done: setattr(self, "_progress", done))
        self._poll.start()

    def _check_pull(self):
        if self._job is None:
            return
        if not self._job.done():
            self.error.setText(tr("Lädt … {p} %").format(p=int(self._progress * 100)))
            return
        self._poll.stop()
        job, self._job = self._job, None
        try:
            job.result()
        except local_ai.LocalError as error:
            self.error.setText(str(error))
        else:
            self.error.setText(tr("Fertig geladen."))
        self.check()

    def accept(self):
        if not self.model.currentText():
            self.error.setText(tr("Erst Ollama installieren und ein Modell laden."))
            return
        claude_ai.set_local_model(self.model.currentText(), self._db)
        claude_ai.set_provider("local", self._db)
        super().accept()

    def done(self, result):
        self._poll.stop()
        self._pool.shutdown(wait=False, cancel_futures=False)    # a running download goes on in Ollama
        super().done(result)


class ToolsView(FeaturePage):
    # v0.69.0: what the assistant did that only the window can do (focus timer, a page, a file);
    # the shell carries it out (ai_agent.Request)
    assistant_request = Signal(object)

    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("Werkzeuge"), tr("Helfer zum Schreiben – mit KI (Claude) oder lokal mit festen Regeln."),
                         parent)
        self._db = db_path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-ai")
        self._job = None
        self._poll = QTimer(self)
        self._poll.setInterval(150)
        self._poll.timeout.connect(self._check_job)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.chips = QButtonGroup(self)
        self.mode_buttons = {}
        for key, text in MODES:
            b = button(text, "chip")
            b.setCheckable(True)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(text) + 34)
            b.clicked.connect(lambda checked=False, k=key: self.show_mode(k))
            self.chips.addButton(b)
            self.mode_buttons[key] = b
            bar.addWidget(b)
        bar.addStretch()
        self.body.addLayout(bar)
        self.stack = QStackedWidget()
        self.pages = {}
        for key, build in (("assistant", self._build_assistant), ("chat", self._build_chat), ("check", self._build_check),
                           ("titles", self._build_titles),
                           ("description", self._build_description), ("hashtags", self._build_hashtags)):
            page = QWidget()
            build(page)
            self.stack.addWidget(page)
            self.pages[key] = page
        self.body.addWidget(self.stack, 1)
        self.show_mode("chat")

    def show_mode(self, key):
        self.mode_buttons[key].setChecked(True)
        self.stack.setCurrentWidget(self.pages[key])
        self.mode = key

    # --- KI-Chat (v0.63): the assistant can look at everything; v0.69.0: with permission it acts ------
    CHAT_EXAMPLES = (tr("Was steht diese Woche an?"), tr("Wie entwickeln sich meine Zahlen?"),
                     tr("Starte 25 Minuten Fokus"))
    CHAT_EXAMPLE_READ = tr("Wie viel Fokus hatte ich diese Woche?")

    def _build_chat(self, page):
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        card = Card(tr("Frag Compago"))
        # the permission sits where you talk to the assistant, not hidden in the settings
        self.act_box = QCheckBox(tr("Darf handeln"))
        self.act_box.setChecked(ai_agent.may_act(self._db))
        self.act_box.toggled.connect(self.set_acting)
        card.header.addWidget(self.act_box)
        self.chat_rights = label("", "rowMeta", wrap=True)
        card.body.addWidget(self.chat_rights)
        area, self.chat_rows = scroll_list()
        card.body.addWidget(area, 1)
        self.chat_area = area
        examples = QHBoxLayout()
        examples.setSpacing(6)
        self.chat_examples = []
        for text in self.CHAT_EXAMPLES:
            b = button(text, "chip")
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(text) + 40)
            b.clicked.connect(lambda checked=False, x=b: self.send_chat(x.text()))
            examples.addWidget(b)
            self.chat_examples.append(b)
        examples.addStretch()
        card.body.addLayout(examples)
        line = QHBoxLayout()
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText(tr("Nachricht an den Assistenten …"))
        self.chat_input.returnPressed.connect(lambda: self.send_chat())
        line.addWidget(self.chat_input, 1)
        self.chat_send = button(tr("Senden"), "")
        self.chat_send.setMinimumWidth(self.chat_send.fontMetrics().horizontalAdvance(self.chat_send.text()) + 44)
        self.chat_send.clicked.connect(lambda: self.send_chat())
        line.addWidget(self.chat_send)
        fresh = button(tr("Neuer Chat"), "ghostButton")
        fresh.setMinimumWidth(fresh.fontMetrics().horizontalAdvance(fresh.text()) + 34)
        fresh.clicked.connect(self.new_chat)
        line.addWidget(fresh)
        card.body.addLayout(line)
        self.chat_status = label("", "dim", wrap=True)
        card.body.addWidget(self.chat_status)
        col.addWidget(card, 1)
        self.chat = ai_agent.Chat(self._db)
        self._chat_job = None
        self._chat_poll = QTimer(self)
        self._chat_poll.setInterval(150)
        self._chat_poll.timeout.connect(self._check_chat)
        self.update_rights()

    def update_rights(self):
        """The line under the title says what the assistant may do; the switch only works with Claude."""
        local = claude_ai.provider(self._db) == "local"
        acting = not local and ai_agent.may_act(self._db)
        self.act_box.blockSignals(True)
        self.act_box.setChecked(ai_agent.may_act(self._db))
        self.act_box.blockSignals(False)
        self.act_box.setEnabled(not local)
        self.act_box.setToolTip(tr("Handeln geht nur mit Claude.") if local else "")
        if local:
            text = tr("Ein lokales Modell schaut nur in deine Daten. Handeln kann der Assistent nur mit Claude.")
        elif acting:
            text = tr("Der Assistent darf handeln: Projekte, Aufgaben, Termine, Notizen, Beiträge und Ziele anlegen "
                      "oder ändern, den Fokus-Timer starten, Seiten und Dateien aus der Mediathek öffnen. Löschen "
                      "fragt immer erst dich.")
        else:
            text = tr("Der Assistent schaut nur: Kalender, Aufgaben, Projekte, Content-Plan, Ideen, Notizen, "
                      "Mediathek, Fokus und deine Zahlen. Mit „Darf handeln“ erledigt er Dinge für dich.")
        self.chat_rights.setText(text)
        last = self.chat_examples[-1]
        last.setText(self.CHAT_EXAMPLES[-1] if acting else self.CHAT_EXAMPLE_READ)
        last.setMinimumWidth(last.fontMetrics().horizontalAdvance(last.text()) + 40)

    def set_acting(self, on):
        """The creator gave or took back the permission. A fresh chat, so the old one's tools don't linger."""
        if self._chat_job is not None:                 # not in the middle of a turn
            self.act_box.blockSignals(True)
            self.act_box.setChecked(not on)
            self.act_box.blockSignals(False)
            return
        ai_agent.set_may_act(on, self._db)
        had_chat = bool(self.chat.claude_messages or self.chat.local_messages)
        self.new_chat()
        self.update_rights()
        if had_chat:
            self.chat_status.setText(tr("Neuer Chat – der Assistent darf jetzt handeln.") if on else
                                     tr("Neuer Chat – der Assistent schaut jetzt nur."))

    def new_chat(self):
        if self._chat_job is not None:
            return
        self.chat = ai_agent.Chat(self._db)
        clear_list(self.chat_rows)
        self.chat_status.setText("")
        self.chat_input.setFocus()

    def _chat_line(self, text, name, align=Qt.AlignLeft):
        item = label(text, name, wrap=True)
        item.setTextInteractionFlags(Qt.TextSelectableByMouse)
        item.setAlignment(align)
        self.chat_rows.insertWidget(self.chat_rows.count() - 1, item)
        bar = self.chat_area.verticalScrollBar()
        QTimer.singleShot(0, bar, lambda: bar.setValue(bar.maximum()))     # after the layout grew
        return item

    def send_chat(self, text=None):
        """Send one message; the turn (with all tool calls) runs in the background."""
        text = (self.chat_input.text() if text is None else text).strip()
        if not text or self._chat_job is not None:
            return
        if not self.ai_ready() and not self.ask_ai_setup():
            return
        self.chat_input.clear()
        self._chat_line(text, "chatUser", Qt.AlignRight)
        self.chat_send.setEnabled(False)
        self.chat_status.setText(tr("Der Assistent denkt nach und schaut in deine Daten …"))
        self._chat_job = self._pool.submit(self.chat.send, text)
        self._chat_poll.start()

    def _check_chat(self):
        if self._chat_job is None or not self._chat_job.done():
            return
        self._chat_poll.stop()
        job, self._chat_job = self._chat_job, None
        self.chat_send.setEnabled(True)
        try:
            answer, actions = job.result()
        except claude_ai.AIError as error:
            self.chat_status.setText(tr("Hat nicht geklappt: {why}").format(why=str(error)))
            return
        except Exception as error:                        # noqa: BLE001 - the chat must stay usable
            self.chat_status.setText(tr("Hat nicht geklappt: {why}").format(why=str(error)))
            return
        self.chat_status.setText("")
        self._chat_line(answer, "chatAnswer")
        for action in actions:
            self._chat_line("✓ " + action, "chatAction")
        for request in self.chat.requests:
            if request.kind == "confirm":
                self._confirm_line(request)
            else:
                self.assistant_request.emit(request)
        self.chat_input.setFocus()

    def _confirm_line(self, request):
        """A delete the assistant asked for: nothing happens until the creator clicks."""
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(2, 0, 60, 0)
        box.setSpacing(8)
        box.addWidget(label(request.line, "rowWarn"))
        delete = button(tr("Löschen"), "ghostButton")
        keep = button(tr("Behalten"), "ghostButton")
        for b in (delete, keep):                         # right next to the question, not at the far edge
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(b.text()) + 34)
            box.addWidget(b)
        box.addStretch(1)

        def answer(confirmed):
            done = ai_agent.confirm(request, self._db) if confirmed else None
            delete.hide()
            keep.hide()
            text = ("✓ " + done) if done else (tr("Nicht gefunden – schon weg.") if confirmed else
                                               tr("Behalten: {title}").format(title=request.data["title"]))
            shown = box.itemAt(0).widget()
            shown.setText(text)
            shown.setObjectName("chatAction" if done else "rowMeta")
            shown.style().unpolish(shown)                       # re-read the style for the new name
            shown.style().polish(shown)
        delete.clicked.connect(lambda: answer(True))
        keep.clicked.connect(lambda: answer(False))
        self.chat_rows.insertWidget(self.chat_rows.count() - 1, row)
        bar = self.chat_area.verticalScrollBar()
        QTimer.singleShot(0, bar, lambda: bar.setValue(bar.maximum()))
        return row

    # --- KI-Assistent (Phase 56) -----------------------------------------------------------
    def _build_assistant(self, page):
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        left = Card(tr("Was soll die KI schreiben?"))
        tasks = QHBoxLayout()
        tasks.setSpacing(6)
        self.task_group = QButtonGroup(self)
        self.task_buttons = {}
        for key, (text, _, _) in AI_TASKS.items():
            b = button(text, "chip")
            b.setCheckable(True)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(text) + 30)
            b.clicked.connect(lambda checked=False, k=key: self.show_task(k))
            self.task_group.addButton(b)
            self.task_buttons[key] = b
            tasks.addWidget(b)
        tasks.addStretch()
        left.body.addLayout(tasks)
        self.ai_topic = QLineEdit()
        self.ai_notes = editor("", 150)
        left.body.addWidget(label(tr("THEMA"), "sectionLabel"))
        left.body.addWidget(self.ai_topic)
        left.body.addWidget(label(tr("NOTIZEN (OPTIONAL)"), "sectionLabel"))
        left.body.addWidget(self.ai_notes)
        self.ai_topic.returnPressed.connect(self.run_ai)
        go = QHBoxLayout()
        self.ai_button = button("", "")
        self.ai_button.clicked.connect(self.run_ai)
        go.addWidget(self.ai_button)
        self.ai_status = label("", "dim", wrap=True)
        go.addWidget(self.ai_status, 1)
        left.body.addLayout(go)
        left.body.addStretch()
        self.ai_privacy = label("", "rowMeta", wrap=True)
        left.body.addWidget(self.ai_privacy)
        engine = QHBoxLayout()
        engine.setSpacing(8)
        engine.addWidget(label(tr("KI:"), "rowMeta"))
        self.ai_engine = QComboBox()
        self.ai_engine.addItem(tr("Claude (Anthropic-Schlüssel)"), "claude")
        self.ai_engine.addItem(tr("Lokal auf diesem PC (Ollama)"), "local")
        self.ai_engine.setCurrentIndex(1 if claude_ai.provider(self._db) == "local" else 0)
        self.ai_engine.currentIndexChanged.connect(self.change_engine)
        engine.addWidget(self.ai_engine)
        self.ai_key_button = button(tr("Schlüssel ändern …"), "ghostButton")
        self.ai_key_button.clicked.connect(self.ask_ai_setup)
        engine.addWidget(self.ai_key_button)
        engine.addStretch()
        left.body.addLayout(engine)
        row.addWidget(left, 1)
        right = Card(tr("Vorschlag"))
        self.ai_results = QStackedWidget()
        area, self.ai_rows = scroll_list()
        self.ai_results.addWidget(area)
        text_page = QWidget()
        col = QVBoxLayout(text_page)
        col.setContentsMargins(0, 0, 0, 0)
        self.ai_text = QPlainTextEdit()                   # editable: it is a draft
        col.addWidget(self.ai_text, 1)
        foot = QHBoxLayout()
        self.ai_count = label("", "dim")
        foot.addWidget(self.ai_count)
        foot.addStretch()
        b = button(tr("Kopieren"), "ghostButton")    # P4: one accent per view
        b.setMinimumWidth(b.fontMetrics().horizontalAdvance(b.text()) + 44)
        b.clicked.connect(lambda: copy(self.ai_text.toPlainText()))
        foot.addWidget(b)
        col.addLayout(foot)
        self.ai_results.addWidget(text_page)
        self.ai_text.textChanged.connect(lambda: self.ai_count.setText(
            tr("{n} Zeichen").format(n=len(self.ai_text.toPlainText()))))
        right.body.addWidget(self.ai_results, 1)
        row.addWidget(right, 1)
        self.show_task("titles")
        self.update_ai_key()

    def show_task(self, key):
        self.task = key
        self.task_buttons[key].setChecked(True)
        _, topic_hint, notes_hint = AI_TASKS[key]
        self.ai_topic.setPlaceholderText(topic_hint)
        self.ai_notes.setPlaceholderText(notes_hint)
        self.ai_results.setCurrentIndex(0 if key in claude_ai.LIST_TASKS else 1)
        self.show_ai_answer(self.ai_answers.get(key, "") if hasattr(self, "ai_answers") else "")

    def change_engine(self, _index=None):
        claude_ai.set_provider(self.ai_engine.currentData(), self._db)
        self.update_ai_key()
        if hasattr(self, "act_box"):
            self.new_chat()
            self.update_rights()

    def ai_ready(self):
        """Claude: a key is there. Local: Ollama runs and the chosen model is loaded."""
        if claude_ai.provider(self._db) == "local":
            installed = local_ai.models() or []
            return claude_ai.local_model(self._db) in installed
        return bool(claude_ai.api_key(self._db))

    def update_ai_key(self):
        local = claude_ai.provider(self._db) == "local"
        ready = self.ai_ready()
        self.ai_button.setText(tr("Erstellen") if ready else
                               tr("Lokale KI einrichten …") if local else tr("KI einrichten …"))
        self.ai_button.setMinimumWidth(self.ai_button.fontMetrics().horizontalAdvance(self.ai_button.text()) + 44)
        self.ai_key_button.setText(tr("Modell wählen …") if local else tr("Schlüssel ändern …"))
        self.ai_key_button.setMinimumWidth(self.ai_key_button.fontMetrics().horizontalAdvance(
            self.ai_key_button.text()) + 34)
        self.ai_key_button.setVisible(ready)
        if local:
            text = (tr("Lokal mit {model}: alles bleibt auf diesem PC, kostenlos. Die Entwürfe sind einfacher als "
                       "mit Claude.").format(model=claude_ai.local_model(self._db)) if ready else
                    tr("Ein offenes KI-Modell läuft mit Ollama auf deinem PC – kostenlos und privat. Einmal "
                       "einrichten: Ollama installieren und ein Modell laden."))
        else:
            text = (tr("Was du hier eingibst, geht an Anthropic (Claude). Die Kosten laufen über dein "
                       "eigenes Anthropic-Konto, meist wenige Cent pro Vorschlag.") if ready else
                    tr("Claude schreibt Entwürfe für dich. Dafür brauchst du einen eigenen Schlüssel von "
                       "Anthropic – einmal einrichten, dann ein Klick pro Vorschlag."))
        self.ai_privacy.setText(text)

    def ask_ai_setup(self):
        dialog = LocalAiDialog if claude_ai.provider(self._db) == "local" else AiKeyDialog
        if dialog(self._db, self).exec():
            self.update_ai_key()
            return True
        return False

    ask_ai_key = ask_ai_setup

    def run_ai(self):
        """Ask the AI in the background; the right card shows the answer."""
        if not self.ai_ready() and not self.ask_ai_setup():
            return
        if self._job is not None:
            return
        fields = {"topic": self.ai_topic.text(), "notes": self.ai_notes.toPlainText()}
        if self.task != "ideas" and not (fields["topic"].strip() or fields["notes"].strip()):
            self.ai_topic.setFocus()
            self.ai_status.setText(tr("Erst oben ein Thema eintragen."))
            return
        self.ai_button.setEnabled(False)
        self.ai_status.setText(tr("Die KI schreibt … beim ersten Mal lädt das lokale Modell, bis zu einer Minute.")
                               if claude_ai.provider(self._db) == "local" else tr("Die KI schreibt …"))
        self._job_task = self.task
        self._job = self._pool.submit(claude_ai.generate, self.task, fields, self._db)
        self._poll.start()

    def _check_job(self):
        if self._job is None or not self._job.done():
            return
        self._poll.stop()
        job, self._job = self._job, None
        self.ai_button.setEnabled(True)
        try:
            text = job.result()
        except claude_ai.AIError as error:
            self.ai_status.setText(tr("Hat nicht geklappt: {why}").format(why=str(error)))
            return
        self.ai_status.setText(tr("Fertig – ein Entwurf, den du anpassen kannst."))
        if not hasattr(self, "ai_answers"):
            self.ai_answers = {}
        self.ai_answers[self._job_task] = text
        if self._job_task == self.task:
            self.show_ai_answer(text)

    def show_ai_answer(self, text):
        if self.task not in claude_ai.LIST_TASKS:
            self.ai_text.setPlainText(text)
            return
        clear_list(self.ai_rows)
        items = claude_ai.lines(text)
        for item in items[:10] if self.task == "titles" else items:   # small local models write 11
            line = QWidget()
            box = QHBoxLayout(line)
            box.setContentsMargins(2, 2, 2, 2)
            box.addWidget(label(item, "rowTitle", wrap=True), 1)
            if self.task == "titles":
                box.addWidget(label(tr("{n} Zeichen").format(n=len(item)), "rowMeta" if len(item) <= 100 else "rowWarn"))
            else:
                keep = button(tr("Als Idee speichern"), "ghostButton")
                keep.clicked.connect(lambda checked=False, t=item, b=keep: self.save_idea(t, b))
                box.addWidget(keep)
            b = button(tr("Kopieren"), "ghostButton")
            b.clicked.connect(lambda checked=False, t=item: copy(t))
            box.addWidget(b)
            self.ai_rows.insertWidget(self.ai_rows.count() - 1, line)
        if not text:
            self.ai_rows.insertWidget(0, label(AI_EMPTY[self.task], "dim", wrap=True))

    def save_idea(self, item, source_button):
        title, _, why = item.partition(" – ")
        content_store.add_idea(self._db, title=title.strip(), description=why.strip())
        source_button.setText(tr("Gespeichert ✓"))
        source_button.setEnabled(False)

    def closeEvent(self, event):
        self._pool.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(event)

    # --- Text-Check ----------------------------------------------------------------------
    def _build_check(self, page):
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        left = Card(tr("Dein Text"))
        self.check_title = QLineEdit()
        self.check_title.setPlaceholderText(tr("Titel (für YouTube, Twitch, Pinterest)"))
        self.check_text = editor(tr("Text / Caption mit #hashtags …"))
        left.body.addWidget(self.check_title)
        left.body.addWidget(self.check_text, 1)
        self.check_count = label("", "dim")
        left.body.addWidget(self.check_count)
        row.addWidget(left, 3)
        right = Card(tr("Passt es?"))
        area, self.check_rows = scroll_list()
        right.body.addWidget(area, 1)
        row.addWidget(right, 2)
        self.check_title.textChanged.connect(self.update_check)
        self.check_text.textChanged.connect(self.update_check)
        self.update_check()

    def update_check(self):
        title, text = self.check_title.text(), self.check_text.toPlainText()
        tags = tools.extract_hashtags(text)
        words = len(text.split())
        self.check_count.setText(tr("{c} Zeichen · {w} Wörter · {h} Hashtags").format(c=len(text), w=words, h=len(tags)))
        clear_list(self.check_rows)
        self.fits = {}
        for plat, rows in tools.fit_report(title, text, tags):
            ok = all(r[3] for r in rows)
            self.fits[plat.id] = ok
            line = QWidget()
            box = QHBoxLayout(line)
            box.setContentsMargins(2, 2, 2, 2)
            box.addWidget(PlatformDot(plat.id), alignment=Qt.AlignVCenter)
            box.addWidget(label(plat.name, "rowTitle"))
            box.addStretch()
            detail = " · ".join(f"{what} {used}/{limit}" for what, used, limit, _ in rows)
            box.addWidget(label(detail, "rowMeta" if ok else "rowWarn"))
            box.addWidget(label("✓" if ok else "✕", "rowMeta" if ok else "rowWarn"))
            self.check_rows.insertWidget(self.check_rows.count() - 1, line)

    # --- Titel ---------------------------------------------------------------------------
    def _build_titles(self, page):
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        card = Card(tr("Titel-Vorlagen"))
        self.topic = QLineEdit()
        self.topic.setPlaceholderText(tr("Thema, z. B. Licht für YouTube"))
        self.topic.textChanged.connect(self.update_titles)
        card.body.addWidget(self.topic)
        card.body.addWidget(label(tr("Feste Muster, die oft funktionieren – Ausgangspunkte, keine Garantie. "
                                     "Klick auf „Kopieren“ und schreib sie in deinen Worten weiter."), "dim", wrap=True))
        area, self.title_rows = scroll_list()
        card.body.addWidget(area, 1)
        col.addWidget(card, 1)
        self.update_titles()

    def update_titles(self):
        clear_list(self.title_rows)
        ideas = tools.title_ideas(self.topic.text())
        for idea in ideas:
            line = QWidget()
            box = QHBoxLayout(line)
            box.setContentsMargins(2, 2, 2, 2)
            box.addWidget(label(idea, "rowTitle", wrap=True), 1)
            box.addWidget(label(tr("{n} Zeichen").format(n=len(idea)), "rowMeta" if len(idea) <= 100 else "rowWarn"))
            b = button(tr("Kopieren"), "ghostButton")
            b.clicked.connect(lambda checked=False, t=idea: copy(t))
            box.addWidget(b)
            self.title_rows.insertWidget(self.title_rows.count() - 1, line)
        if not ideas:
            self.title_rows.insertWidget(0, label(tr("Gib oben ein Thema ein."), "dim"))

    # --- Beschreibung --------------------------------------------------------------------
    def _build_description(self, page):
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        left = Card(tr("Bausteine"))
        self.d_hook = editor(tr("Erster Satz – der, den man ohne „mehr“ sieht"), 60)
        self.d_body = editor(tr("Worum geht's?"), 90)
        self.d_chapters = editor(tr("Kapitel, je Zeile: 0:00 Intro"), 104)
        self.d_links = editor(tr("Links, je Zeile"), 60)
        self.d_tags = QLineEdit()
        self.d_tags.setPlaceholderText(tr("Hashtags: licht, setup, #youtube"))
        left.body.setSpacing(6)
        for name, w in ((tr("EINSTIEG"), self.d_hook), (tr("TEXT"), self.d_body), (tr("KAPITEL"), self.d_chapters),
                        (tr("LINKS"), self.d_links), (tr("HASHTAGS"), self.d_tags)):
            left.body.addWidget(label(name, "sectionLabel"))
            left.body.addWidget(w)
            w.textChanged.connect(self.update_description)
        self.d_problems = label("", "rowWarn", wrap=True)
        left.body.addWidget(self.d_problems)
        left.body.addStretch()
        row.addWidget(left, 1)
        right = Card(tr("Fertige Beschreibung"))
        self.d_result = QPlainTextEdit()
        self.d_result.setReadOnly(True)
        right.body.addWidget(self.d_result, 1)
        foot = QHBoxLayout()
        self.d_count = label("", "dim")
        foot.addWidget(self.d_count)
        foot.addStretch()
        b = button(tr("Kopieren"), "ghostButton")    # P4: one accent per view
        b.setMinimumWidth(b.fontMetrics().horizontalAdvance(b.text()) + 44)
        b.clicked.connect(lambda: copy(self.d_result.toPlainText()))
        foot.addWidget(b)
        right.body.addLayout(foot)
        row.addWidget(right, 1)
        self.update_description()

    def update_description(self):
        text = tools.build_description(self.d_hook.toPlainText(), self.d_body.toPlainText(),
                                       self.d_chapters.toPlainText(), self.d_links.toPlainText(), self.d_tags.text())
        self.d_result.setPlainText(text)
        self.d_count.setText(tr("{n} von 5.000 Zeichen (YouTube)").format(n=len(text)))
        self.d_problems.setText("\n".join(tools.chapter_problems(tools.parse_chapters(self.d_chapters.toPlainText()))))

    # --- Hashtags ------------------------------------------------------------------------
    def _build_hashtags(self, page):
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        left = Card(tr("Set speichern"))
        self.set_name = QLineEdit()
        self.set_name.setPlaceholderText(tr("Name, z. B. Setup-Videos"))
        self.set_tags = editor(tr("#setup #desk #homeoffice …"), 120)
        left.body.addWidget(self.set_name)
        left.body.addWidget(self.set_tags)
        save = button(tr("Speichern"), "")
        save.setMinimumWidth(save.fontMetrics().horizontalAdvance(save.text()) + 44)
        save.clicked.connect(self.save_set)
        left.body.addWidget(save, alignment=Qt.AlignLeft)
        left.body.addWidget(label(tr("Leeres Set speichern löscht es."), "dim"))
        left.body.addStretch()
        row.addWidget(left, 2)
        right = Card(tr("Deine Sets"))
        area, self.set_rows = scroll_list()
        right.body.addWidget(area, 1)
        row.addWidget(right, 3)
        self.refresh_sets()

    def save_set(self):
        try:
            tools.save_set(self.set_name.text(), self.set_tags.toPlainText(), self._db)
        except ValueError:
            self.set_name.setFocus()
            return
        self.refresh_sets()

    def refresh_sets(self):
        clear_list(self.set_rows)
        sets = tools.load_sets(self._db)
        for name, tags in sorted(sets.items(), key=lambda kv: kv[0].lower()):
            line = QWidget()
            box = QVBoxLayout(line)
            box.setContentsMargins(2, 4, 2, 4)
            box.setSpacing(2)
            head = QHBoxLayout()
            head.addWidget(label(name, "rowTitle"))
            head.addWidget(label(tr("{n} Hashtags").format(n=len(tags.split())), "rowMeta"))
            head.addStretch()
            edit = button(tr("Bearbeiten"), "ghostButton")
            edit.clicked.connect(lambda checked=False, n=name, t=tags: (self.set_name.setText(n),
                                                                        self.set_tags.setPlainText(t)))
            head.addWidget(edit)
            b = button(tr("Kopieren"), "ghostButton")
            b.clicked.connect(lambda checked=False, t=tags: copy(t))
            head.addWidget(b)
            box.addLayout(head)
            box.addWidget(label(tags, "rowMeta", wrap=True))
            self.set_rows.insertWidget(self.set_rows.count() - 1, line)
        if not sets:
            self.set_rows.insertWidget(0, label(tr("Noch keine Sets. Speichere links deine Standard-Hashtags je "
                                                   "Format, dann sind sie mit einem Klick kopiert."), "dim", wrap=True))
        self.info_label.setText(tr("{n} Hashtag-Sets").format(n=len(sets)))
