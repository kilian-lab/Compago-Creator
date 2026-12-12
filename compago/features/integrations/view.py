"""Integrationen (Phase 55): the creator's accounts on every platform, and what is really connected.

Each platform gets a card: the handle (opens the profile in the browser), a follower goal for
Analytics and an honest status. Only YouTube has a real connection (Google sign-in, read-only,
see docs/decisions/0002-youtube.md); it needs the user's own app key from Google. Every other
platform is "manuell": the numbers are entered under Analytics. Nothing is posted anywhere.
"""

from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLineEdit, QMessageBox, QSpinBox, QWidget

from ...core import platforms
from ...integrations import youtube, youtube_public
from ...storage import stats_store
from ...ui.widgets.common import Card, FeaturePage, button, label, scroll_list
from ...ui.widgets.forms import FormDialog
from ..planner.view import PlatformDot
from .editor_card import EditorCard
from .obs_card import ObsSettingsCard
from compago.i18n import tr


class PlatformCard(Card):
    """Handle + goal of one platform. Saved as soon as a field is left."""

    changed = Signal()

    def __init__(self, platform, profile, db_path=None, parent=None):
        super().__init__(platform.name, parent)
        self.platform = platform
        self._db = db_path
        self.header.insertWidget(0, PlatformDot(platform.id))
        self.status = label("", "dim")
        self.header.addWidget(self.status)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.handle = QLineEdit(profile.get("handle") or "")
        self.handle.setPlaceholderText(tr("@name oder Link zum Profil"))
        self.handle.editingFinished.connect(self.save)
        # 06.12.2026 ("this doesnt work"): the button follows the typing, not only leaving the field –
        # a disabled button takes no click and no focus, so the profile never opened
        self.handle.textChanged.connect(lambda _: self.update_status())
        row.addWidget(self.handle, 3)
        self.goal = QSpinBox()
        self.goal.setRange(0, 2_000_000_000)
        self.goal.setGroupSeparatorShown(True)
        self.goal.setSpecialValueText(tr("kein Ziel"))
        self.goal.setPrefix(tr("Ziel: "))
        self.goal.setSingleStep(100)                  # follower goals: 1 per click was useless
        self.goal.setValue(profile.get("goal") or 0)
        self.goal.editingFinished.connect(self.save)
        row.addWidget(self.goal, 2)
        self.open_button = button(tr("Profil öffnen"), "ghostButton")
        self.open_button.clicked.connect(self.open_profile)
        row.addWidget(self.open_button)
        self.body.addLayout(row)
        self.extra = QHBoxLayout()                    # YouTube puts its connection here
        self.extra.setSpacing(8)
        self.body.addLayout(self.extra)
        self.update_status()

    def link(self):
        return platforms.profile_link(self.platform.id, self.handle.text())

    def save(self):
        stats_store.save_profile(self.platform.id, self.handle.text(), self.goal.value(), self._db)
        self.update_status()
        self.changed.emit()

    def open_profile(self):
        if self.link():
            self.save()                               # what is typed is kept, even without Tab
            QDesktopServices.openUrl(QUrl(self.link()))

    def update_status(self, text=None):
        self.fixed_status = text or getattr(self, "fixed_status", None)    # a real connection wins
        self.open_button.setEnabled(bool(self.link()))
        self.open_button.setToolTip("" if self.link() else tr("Erst Name oder Link eintragen"))
        self.status.setText(self.fixed_status or (tr("manuell · Zahlen unter Analytics") if self.handle.text().strip()
                                     else tr("nicht eingerichtet")))


KEY_STEPS = tr("So bekommst du den Schlüssel (einmalig, kostenlos, etwa 2 Minuten):\n"
               "1. console.cloud.google.com öffnen und ein Projekt anlegen (Name egal).\n"
               "2. „APIs & Dienste“ → „YouTube Data API v3“ suchen und aktivieren.\n"
               "3. „Anmeldedaten“ → „Anmeldedaten erstellen“ → „API-Schlüssel“, kopieren und hier einfügen.\n\n"
               "Damit liest Compago nur, was jeder auf deinem Kanal sieht: Abonnenten, Aufrufe, Anzahl Videos. "
               "Der Schlüssel bleibt verschlüsselt auf diesem PC.")


class ApiKeyDialog(FormDialog):
    """Paste the free YouTube API key (youtube_public)."""

    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("YouTube-Zahlen holen"), parent, width=520)
        self._db = db_path
        self.add_row("", label(KEY_STEPS, "bodyText", wrap=True))
        self.key = QLineEdit(youtube_public.api_key(db_path) or "")
        self.key.setEchoMode(QLineEdit.PasswordEchoOnEdit)
        self.key.setPlaceholderText("AIza…")
        self.add_row(tr("API-SCHLÜSSEL"), self.key)
        self.error = label("", "dim", wrap=True)
        self.layout_.addWidget(self.error)
        self.finish()

    def accept(self):
        try:
            youtube_public.set_api_key(self.key.text(), self._db)
        except ValueError:
            self.error.setText(tr("Ein API-Schlüssel von Google beginnt mit „AIza“ und ist 39 Zeichen lang."))
            return
        super().accept()


class IntegrationsView(FeaturePage):
    feature_requested = Signal(str)

    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("Integrationen"), tr("Deine Kanäle auf allen Plattformen – und was wirklich verbunden ist."),
                         parent)
        self._db = db_path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-yt-public")
        self._job = None
        self._poll = QTimer(self)
        self._poll.setInterval(150)
        self._poll.timeout.connect(self._check_job)
        self.body.addWidget(label(tr("Compago postet nichts und liest keine Daten ohne deine Anmeldung. Für die meisten "
                                     "Plattformen trägst du Name und Ziel ein und die Zahlen unter Analytics. YouTube "
                                     "lässt sich echt verbinden: dann kommen Abonnenten, Aufrufe und Videos von "
                                     "YouTube selbst."), "rowMeta", wrap=True))
        area, self.list = scroll_list()
        self.grid_host = QWidget()
        self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        tools = QHBoxLayout()                                    # creator tools first: OBS and editing
        tools.setContentsMargins(0, 0, 0, 0)
        tools.setSpacing(12)
        self.obs_card = ObsSettingsCard(db_path)                 # Phase 61
        self.editor_card = EditorCard(db_path)                   # Phase 62
        tools.addWidget(self.obs_card, 3, Qt.AlignTop)
        tools.addWidget(self.editor_card, 2, Qt.AlignTop)
        tools_host = QWidget()
        tools_host.setLayout(tools)
        self.list.insertWidget(0, tools_host)
        self.list.insertWidget(1, self.grid_host)
        self.body.addWidget(area, 1)
        self.cards = {}
        self.refresh()

    def refresh(self):
        profiles = stats_store.profiles(self._db)
        for card in self.cards.values():
            self.grid.removeWidget(card)
            card.deleteLater()
        self.cards = {}
        shown = [p for p in platforms.PLATFORMS if p.id != "other"]
        for i, plat in enumerate(shown):
            card = PlatformCard(plat, profiles.get(plat.id, {}), self._db)
            card.changed.connect(self._count)
            self.grid.addWidget(card, i // 2, i % 2, Qt.AlignTop)        # short cards keep their height
            self.cards[plat.id] = card
        self._youtube(self.cards["youtube"])
        self._count()
        if youtube_public.due(self._db) and not youtube.active_channel(self._db):
            self.fetch_youtube(quiet=True)                     # once a day on its own

    def _count(self):
        """"n von 9 eingerichtet" – updated as soon as a card is saved."""
        profiles = stats_store.profiles(self._db)
        done = sum(1 for pid in self.cards if profiles.get(pid, {}).get("handle"))
        self.info_label.setText(tr("{n} von {total} eingerichtet").format(n=done, total=len(self.cards)))

    def _youtube(self, card):
        now = youtube.state(self._db)                 # the same answer YouTube-Studio gets (v0.65.3)
        if now["channel_id"]:
            name = (now["channel"] or {}).get("title") or now["channel_id"]
            card.update_status(tr("verbunden · {name}").format(name=name) if not now["error"]
                               else tr("verbunden · {name} · Aktualisieren fehlgeschlagen").format(name=name))
            studio = button(tr("YouTube-Studio öffnen"), "ghostButton")
            studio.setMinimumWidth(studio.sizeHint().width())
            studio.clicked.connect(lambda: self.feature_requested.emit("youtube"))
            card.extra.addWidget(studio)
            card.extra.addWidget(label(tr("Nur Lesen: Compago lädt nichts hoch und ändert nichts an deinem Kanal."),
                                       "dim", wrap=True), 1)
            return
        # the short way: a free API key reads the public numbers (youtube_public)
        has_key = bool(youtube_public.api_key(self._db))
        if has_key and card.handle.text().strip():
            card.update_status(tr("öffentliche Zahlen · automatisch"))
        self.fetch_button = button(tr("Zahlen holen") if has_key else tr("Zahlen automatisch holen …"),
                                   "ghostButton", tr("Abonnenten und Aufrufe von YouTube in Analytics eintragen"))
        self.fetch_button.setMinimumWidth(self.fetch_button.sizeHint().width())
        self.fetch_button.clicked.connect(lambda: self.fetch_youtube() if youtube_public.api_key(self._db)
                                          else self.ask_key())
        card.extra.addWidget(self.fetch_button)
        self.fetch_note = label(tr("Mit einem kostenlosen Schlüssel von Google holt Compago deine öffentlichen Zahlen."
                                   ) if not has_key else "", "dim", wrap=True)
        card.extra.addWidget(self.fetch_note, 1)
        more = QHBoxLayout()
        more.setSpacing(8)
        if has_key:
            change = button(tr("Schlüssel ändern …"), "ghostButton")
            change.clicked.connect(self.ask_key)
            more.addWidget(change)
        studio = button(tr("Volle Anbindung (YouTube-Studio) …"), "ghostButton",
                        tr("Mit Google anmelden: auch Wiedergabezeit und Zahlen je Video – braucht mehr Einrichtung"))
        studio.clicked.connect(lambda: self.feature_requested.emit("youtube"))
        more.addWidget(studio)
        more.addStretch()
        card.body.addLayout(more)

    def ask_key(self):
        self.cards["youtube"].save()                           # refresh() rebuilds the cards: keep the typed name
        if ApiKeyDialog(self._db, self).exec():
            self.refresh()
            self.fetch_youtube()

    def fetch_youtube(self, quiet=False):
        """Read the public numbers in the background; the card shows the result."""
        card = self.cards["youtube"]
        card.save()                                            # the name as it is typed right now
        handle = card.handle.text()
        if not handle.strip():
            if not quiet:
                card.handle.setFocus()
                self.fetch_note.setText(tr("Erst oben deinen Kanalnamen eintragen, z. B. @YourChannel."))
            return
        if self._job is not None:
            return
        self.fetch_button.setEnabled(False)
        self.fetch_note.setText(tr("Frage YouTube …"))
        self._quiet = quiet
        self._job = self._pool.submit(youtube_public.sync, handle, self._db)
        self._poll.start()

    def _check_job(self):
        if self._job is None or not self._job.done():
            return
        self._poll.stop()
        job, self._job = self._job, None
        try:
            found = job.result()
        except (youtube_public.GoogleError, LookupError) as error:
            text = str(error)
            if hasattr(self, "fetch_button"):
                self.fetch_button.setEnabled(True)
                self.fetch_note.setText(tr("Hat nicht geklappt: {why}").format(why=text))
            return
        self.refresh()
        followers = "–" if found["followers"] is None else f"{found['followers']:,}".replace(",", ".")
        views = "–" if found["views"] is None else f"{found['views']:,}".replace(",", ".")
        self.fetch_note.setText(tr("{name}: {f} Abonnenten · {v} Aufrufe – steht jetzt in Analytics.").format(
            name=found["title"], f=followers, v=views))
        self.cards["youtube"].update_status(tr("öffentliche Zahlen · automatisch"))

    def closeEvent(self, event):
        self._pool.shutdown(wait=False, cancel_futures=True)
        super().closeEvent(event)
