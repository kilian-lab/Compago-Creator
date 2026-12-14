"""Einstellungen (Phase 38): one place for the profile, security, your balance and the
usual app settings – opened from the name icon in the rail (or Ctrl+,).

Layout like macOS / Discord / Notion settings: the sections on the left, their content on the
right. Most sections only show and change what already exists elsewhere (password dialog,
Darstellung, Sicherung, rail); new are the balance, auto lock, autostart, start page,
close-to-tray and quiet hours (core/user_settings.py).
"""

from datetime import date

from PySide6.QtCore import Qt, QTime, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QBoxLayout, QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLineEdit,
                               QScrollArea, QStackedWidget, QTimeEdit, QVBoxLayout, QWidget)

from ... import i18n
from ...core import achievements, stats, user_settings
from ...storage import auth_store, backup, notification_store, profile_store
from ...system import autostart
from ...ui import appearance, brand, motion
from ...ui.widgets.charts import BarChart
from ...ui.widgets.common import Card, FeaturePage, FlowRow, button, de_number, label
from compago import APP_NAME, version_label
from compago.i18n import tr

SECTIONS = [("profile", tr("Profil")), ("security", tr("Sicherheit")), ("stats", tr("Deine Bilanz")),
            ("general", tr("Allgemein")), ("notifications", tr("Mitteilungen")), ("look", tr("Darstellung & Leiste")),
            ("data", tr("Daten & Sicherung")), ("about", tr("Über Compago")), ("legal", tr("Rechtliches"))]
# v0.54.2 (developer, 06.12.2026: his legal notice, "in jeder sprache mit einem neuen legal tab")
LEGAL = ["© 2026 Compago. Alle Rechte vorbehalten.",
         "Compago ist proprietäre Software. Alle Rechte, einschließlich der Rechte an der Software, dem Quellcode, "
         "dem Design, der Benutzeroberfläche, dem Markenauftritt, den Grafiken und der Dokumentation, liegen bei "
         "den jeweiligen Rechteinhabern.",
         "Unerlaubtes Kopieren, Vervielfältigen, Verändern, Verbreiten oder die kommerzielle Nutzung dieser Software "
         "oder ihrer Bestandteile ohne vorherige schriftliche Genehmigung ist untersagt, soweit nicht das geltende "
         "Recht dies erlaubt.",
         "Compago ist ein unabhängiges Softwareprojekt. Alle Marken, Dienste und Komponenten Dritter bleiben "
         "Eigentum ihrer jeweiligen Inhaber."]
# v0.67.2: what Compago does, in plain words (Settings → About)
ABOUT_WHAT = [
    "Compago bündelt deine Arbeit als Creator an einem Ort, von der ersten Idee bis zu den Zahlen danach.",
    "Erstellen: Ideen sammeln, Beiträge vom Einfall bis zur Veröffentlichung planen und Titel, Beschreibungen "
    "und Hashtags schreiben, auf Wunsch mit KI-Hilfe.",
    "Organisieren: Projekte, Aufgaben, Kalender und Fokus-Timer an einem Platz. OBS und dein Schnittprogramm "
    "steuerst du direkt aus Compago.",
    "Wachsen: Follower, Aufrufe und Likes je Plattform verfolgen, Ziele setzen und sehen, wann du am besten "
    "postest.",
    "Deine Daten bleiben auf deinem PC. Nur wenn du selbst einen Dienst verbindest, geht etwas dorthin."]
SHORTCUTS = [(tr("Strg + K"), tr("Suchen oder starten")), (tr("Strg + I"), tr("Kurz in die Inbox")), (tr("Strg + L"), tr("Sperren")),
             (tr("Strg + ,"), tr("Einstellungen")), (tr("Strg + 1 … 9"), tr("Seiten der Leiste")), ("Alt + ← / →", tr("Zurück / vor")),
             (tr("Strg + Z"), tr("Gelöschtes zurückholen")), ("F1", tr("Alle Tastenkürzel")),
             ("F11", tr("Vollbild an / aus"))]
NOTIFY_LABELS = [("toast", tr("Hinweise in Compago (unten rechts)")), ("desktop", tr("Windows-Mitteilungen")),
                 ("aufgabe", tr("Aufgaben")), ("erinnerung", tr("Termine und Erinnerungen")), ("projekt", tr("Projekte")),
                 ("system", tr("System (Speicher, RAM, CPU)")), ("workflow", tr("Workflows")),
                 ("erfolg", tr("Erfolge und Serie"))]


def _size(n):
    return f"{de_number(n / 1e6, 1)} MB" if n >= 1e5 else f"{de_number(n / 1e3, 0)} KB"


def _days(n):
    return tr("1 Tag") if n == 1 else tr("{n} Tage", n=n)


def _date(d):
    return f"{d:%d.%m.%Y}" if d else "–"


class DayChart(BarChart):
    """Hours per day (the last 30 days), today in the accent – the shared BarChart (v0.64.0)."""

    def __init__(self):
        super().__init__(empty="", min_height=150)
        self.days = []

    def set_days(self, days):
        self.days = days
        self.set_bars([(d.isoformat(), s / 3600) for d, s in days], highlight="today", fmt=_hours)


def _hours(value):
    return f"{value:.0f} h" if float(value).is_integer() or value >= 10 else f"{value:.1f} h".replace(".", ",")


def _stat_line(text, meta, reached):
    box = QWidget()
    line = QHBoxLayout(box)
    line.setContentsMargins(0, 0, 0, 0)
    line.addWidget(label(text, "rowTitle" if reached else "rowMeta"), 1)
    line.addWidget(label(meta, "rowMeta"))
    return box


def de_date(iso):
    """'2026-12-05' -> '05.12.2026'."""
    y, m, d = iso.split("-")
    return f"{d}.{m}.{y}"


def _stat(value, text):
    box = QWidget()
    col = QVBoxLayout(box)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(2)
    number = label(value, "statValue")
    col.addWidget(number)
    col.addWidget(label(text, "rowMeta"))
    box.value_label = number
    return box


class SettingsView(FeaturePage):
    security_requested = Signal()            # the password dialog (main window)
    lock_requested = Signal()
    reset_profile_requested = Signal()
    customize_rail_requested = Signal()
    feature_requested = Signal(str)          # e.g. "appearance", "backup"
    settings_changed = Signal(dict)          # user_settings after a change
    profile_changed = Signal()
    restart_requested = Signal()             # a new language: Compago starts again

    def __init__(self, db_path=None):
        super().__init__(tr("Einstellungen"), tr("Profil, Sicherheit, deine Bilanz und wie sich Compago verhält."))
        self._db = db_path
        self._nav_flow = None
        self.settings = user_settings.load(db_path)
        row = QHBoxLayout()
        row.setSpacing(16)

        nav = self.nav = Card(tr("Bereiche"))
        nav.setFixedWidth(232)
        self._row = row
        self.nav_buttons = {}
        group = QButtonGroup(self)
        for key, text in SECTIONS:
            b = button(text.replace("&", "&&"), "settingsNav")      # "&" would be a shortcut mark
            b.setCheckable(True)
            b.clicked.connect(lambda checked=False, k=key: self.show_section(k))
            group.addButton(b)
            nav.body.addWidget(b)
            self.nav_buttons[key] = b
        nav.body.addStretch()
        row.addWidget(nav, alignment=Qt.AlignTop)

        self.stack = QStackedWidget()
        self.sections = {}
        for key, _ in SECTIONS:
            content = QWidget()
            col = QVBoxLayout(content)
            col.setContentsMargins(0, 0, 8, 0)
            col.setSpacing(16)
            getattr(self, f"_build_{key}")(col)
            col.addStretch()
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QScrollArea.NoFrame)
            area.setObjectName("plain")
            area.setWidget(content)
            area.viewport().setAutoFillBackground(False)
            content.setAutoFillBackground(False)
            self.stack.addWidget(area)
            self.sections[key] = area
        row.addWidget(self.stack, 1)
        self.body.addLayout(row, 1)
        self.show_section("profile", animate=False)
        self.refresh()

    # --- narrow window: the sections become a wrapping row of chips above the content ---
    def _reflow(self):
        narrow = self._narrow
        if narrow != bool(self.property("nav_narrow")):
            self.setProperty("nav_narrow", narrow)
            if narrow:
                self._row.setDirection(QBoxLayout.TopToBottom)
                self.stack.setMinimumHeight(420)
                self.nav.setMinimumWidth(0)
                self.nav.setMaximumWidth(16777215)
                if self._nav_flow is None:
                    self._nav_flow = FlowRow(spacing=6)
                    first = self.nav.body.indexOf(next(iter(self.nav_buttons.values())))
                    self.nav.body.insertLayout(max(0, first), self._nav_flow)
                for b in self.nav_buttons.values():
                    self.nav.body.removeWidget(b)
                    self._nav_flow.addWidget(b)
                    b.setObjectName("chip")
                    b.style().unpolish(b)
                    b.style().polish(b)
            else:
                self._row.setDirection(QBoxLayout.LeftToRight)
                self.stack.setMinimumHeight(0)
                self.nav.setFixedWidth(232)
                at = self.nav.body.indexOf(self._nav_flow) + 1
                for n, b in enumerate(self.nav_buttons.values()):
                    self._nav_flow.removeWidget(b)
                    self.nav.body.insertWidget(at + n, b)
                    b.setObjectName("settingsNav")
                    b.style().unpolish(b)
                    b.style().polish(b)
        super()._reflow()

    # --- navigation ------------------------------------------------------------------
    def show_section(self, key, animate=True):
        self.nav_buttons[key].setChecked(True)
        self.stack.setCurrentWidget(self.sections[key])
        if key == "stats":
            self.refresh_stats()
        if animate:
            motion.reveal(self.sections[key])

    def current_section(self):
        return next(k for k, w in self.sections.items() if w is self.stack.currentWidget())

    def refresh(self):
        self.settings = user_settings.load(self._db)
        self.refresh_profile()
        self.refresh_security()
        self.refresh_general()
        self.refresh_data()
        if self.current_section() == "stats":
            self.refresh_stats()

    def _save(self, key, value):
        self.settings = user_settings.save(key, value, self._db)
        self.settings_changed.emit(dict(self.settings))

    # --- Profil ----------------------------------------------------------------------
    def _build_profile(self, col):
        card = Card(tr("Profil"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        self.name_field = QLineEdit()
        self.name_field.setPlaceholderText(tr("Dein Name"))
        self.occupation_field = QLineEdit()
        self.occupation_field.setPlaceholderText(tr("Was machst du? z. B. YouTube, Schule, Design"))
        self.goals_field = QLineEdit()
        self.goals_field.setPlaceholderText(tr("Was möchtest du erreichen?"))
        for r, (text, field) in enumerate([(tr("NAME"), self.name_field), (tr("WAS MACHST DU"), self.occupation_field),
                                           (tr("DEIN ZIEL"), self.goals_field)]):
            grid.addWidget(label(text, "sectionLabel"), r, 0)
            grid.addWidget(field, r, 1)
        card.body.addLayout(grid)
        actions = QHBoxLayout()
        self.save_profile_button = button(tr("Speichern"), "")
        self.save_profile_button.setMinimumWidth(140)
        self.save_profile_button.clicked.connect(self.save_profile)
        self.profile_status = label("", "rowMeta")
        actions.addWidget(self.save_profile_button)
        actions.addWidget(self.profile_status)
        actions.addStretch()
        card.body.addLayout(actions)
        col.addWidget(card)

        icon = Card(tr("Namenssymbol"))
        icon.body.addWidget(label(tr("Die Farbe deines Symbols unten in der Leiste."), "rowMeta"))
        dots = QHBoxLayout()
        self.avatar_buttons = {}
        group = QButtonGroup(self)
        for color in user_settings.AVATAR_COLORS:
            b = button("A" if not color else "", "colorDot", tr("Wie die Akzentfarbe") if not color else color)
            b.setCheckable(True)
            b.setFixedSize(30, 30)
            if color:
                b.setStyleSheet(f"QPushButton#colorDot {{ background: {color}; }}")
            b.clicked.connect(lambda checked=False, c=color: self._save("avatar_color", c))
            group.addButton(b)
            dots.addWidget(b)
            self.avatar_buttons[color] = b
        dots.addStretch()
        icon.body.addLayout(dots)
        col.addWidget(icon)

        account = Card(tr("Konto"))
        self.since_label = label("", "rowMeta")
        account.body.addWidget(self.since_label)
        account.body.addWidget(label(tr("Alles bleibt auf diesem PC – es gibt kein Online-Konto."), "rowMeta", wrap=True))
        again = button(tr("Profil neu einrichten …"), "ghostButton")
        again.clicked.connect(self.reset_profile_requested.emit)
        account.body.addWidget(again, alignment=Qt.AlignLeft)
        col.addWidget(account)

    def refresh_profile(self):
        profile = profile_store.load_profile(self._db) or {}
        self.name_field.setText(profile.get("name", ""))
        self.occupation_field.setText(profile.get("occupation", ""))
        self.goals_field.setText(profile.get("goals", ""))
        since = profile.get("created_at")
        try:
            since_day = stats._local(since).date() if since else None
        except ValueError:
            since_day = None
        days = (date.today() - since_day).days + 1 if since_day else None
        self.since_label.setText(tr("Dabei seit {date} · {days}", date=_date(since_day), days=_days(days)) if since_day else "")
        self.avatar_buttons.get(self.settings["avatar_color"], self.avatar_buttons[""]).setChecked(True)
        self.profile_status.setText("")

    def save_profile(self):
        name = self.name_field.text().strip()
        if not name:
            self.profile_status.setText(tr("Ein Name wird gebraucht."))
            return
        profile_store.save_profile(name, self.occupation_field.text().strip(), self.goals_field.text().strip(),
                                   self._db)
        self.profile_status.setText(tr("Gespeichert."))
        self.profile_changed.emit()

    # --- Sicherheit ------------------------------------------------------------------
    def _build_security(self, col):
        card = Card(tr("Passwort"))
        self.password_state = label("", "rowTitle")
        card.body.addWidget(self.password_state)
        card.body.addWidget(label(tr("Mit Passwort fragt Compago beim Start danach. Der Wiederherstellungsschlüssel "
                                  "hilft, wenn du es vergisst."), "rowMeta", wrap=True))
        row = QHBoxLayout()
        self.password_button = button("", "ghostButton")
        self.password_button.clicked.connect(self.security_requested.emit)
        self.lock_button = button(tr("Jetzt sperren"), "ghostButton")
        self.lock_button.clicked.connect(self.lock_requested.emit)
        row.addWidget(self.password_button)
        row.addWidget(self.lock_button)
        row.addStretch()
        card.body.addLayout(row)
        col.addWidget(card)

        auto = Card(tr("Automatisch sperren"))
        auto.body.addWidget(label(tr("Sperrt Compago, wenn du so lange nichts am PC gemacht hast. "
                                  "Braucht ein Passwort."), "rowMeta", wrap=True))
        self.auto_lock = QComboBox()
        for minutes in user_settings.AUTO_LOCK_CHOICES:
            self.auto_lock.addItem(tr("Nie") if not minutes else tr("Nach {n} Minuten", n=minutes), minutes)
        self.auto_lock.activated.connect(lambda i: self._save("auto_lock_min", self.auto_lock.itemData(i)))
        self.auto_lock.setFixedWidth(220)
        auto.body.addWidget(self.auto_lock)
        col.addWidget(auto)

    def refresh_security(self):
        has = auth_store.has_password(self._db)
        key = auth_store.has_recovery_key(self._db)
        self.password_state.setText((tr("Passwort ist gesetzt") + (tr(" · Wiederherstellungsschlüssel vorhanden") if key else ""))
                                    if has else tr("Kein Passwort gesetzt"))
        self.password_button.setText(tr("Passwort ändern oder entfernen …") if has else tr("Passwort setzen …"))
        self.lock_button.setEnabled(has)
        self.auto_lock.setEnabled(has)
        self.auto_lock.setCurrentIndex(max(0, self.auto_lock.findData(self.settings["auto_lock_min"])))

    # --- Deine Bilanz ----------------------------------------------------------------
    def _build_stats(self, col):
        time_card = Card(tr("Erfasste Zeit"))
        grid = QHBoxLayout()
        self.stat_boxes = {}
        for key, text in [("today", tr("Heute")), ("week", tr("Diese Woche")), ("month", tr("Dieser Monat")),
                          ("all", tr("Insgesamt"))]:
            box = _stat("–", text)
            self.stat_boxes[key] = box
            grid.addWidget(box)
        time_card.body.addLayout(grid)
        self.chart = DayChart()
        time_card.body.addWidget(label(tr("LETZTE 30 TAGE"), "sectionLabel"))
        time_card.body.addWidget(self.chart)
        self.chart_note = label("", "rowMeta")
        time_card.body.addWidget(self.chart_note)
        col.addWidget(time_card)

        done = Card(tr("Geschafft"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(14)
        items = [("streak", tr("Tage in Folge aktiv")), ("longest_streak", tr("Längste Serie")),
                 ("active_days", tr("Aktive Tage")), ("tasks_done", tr("Aufgaben erledigt")),
                 ("tasks_done_week", tr("… davon diese Woche")), ("focus_sessions", tr("Fokus-Sessions")),
                 ("notes", tr("Notizen")), ("ideas", tr("Ideen")), ("projects_done", tr("Projekte fertig"))]
        for i, (key, text) in enumerate(items):
            box = _stat("–", text)
            self.stat_boxes[key] = box
            grid.addWidget(box, i // 3, i % 3)
        done.body.addLayout(grid)
        col.addWidget(done)

        wins = Card(tr("Erfolge"))
        self.wins_count = label("", "dim")
        wins.header.addWidget(self.wins_count)
        self.wins_grid = QGridLayout()
        self.wins_grid.setHorizontalSpacing(18)
        self.wins_grid.setVerticalSpacing(6)
        wins.body.addLayout(self.wins_grid)
        col.addWidget(wins)

        top = Card(tr("Wofür deine Zeit ging (30 Tage)"))
        self.top_list = QVBoxLayout()
        self.top_list.setSpacing(6)
        top.body.addLayout(self.top_list)
        col.addWidget(top)

    def refresh_stats(self):
        s = stats.summary(self._db)
        for key in ("today", "week", "month", "all"):
            self.stat_boxes[key].value_label.setText(stats.hours_text(s[key]))
        for key in ("streak", "longest_streak", "active_days", "tasks_done", "tasks_done_week",
                    "focus_sessions", "notes", "ideas", "projects_done"):
            value = s[key]
            if key in ("streak", "longest_streak"):
                value = _days(value)
            self.stat_boxes[key].value_label.setText(str(value))
        self.chart.set_days(s["chart"])
        self.refresh_wins()
        busy = [sec for _, sec in s["chart"] if sec > 0]
        self.chart_note.setText(tr("Ø {time} an {n} Arbeitstagen", time=stats.hours_text(sum(busy) / len(busy)), n=len(busy))
                                if busy else tr("Noch keine Zeit erfasst – starte einen Workspace oder den Timer."))
        while self.top_list.count():
            item = self.top_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        total = sum(sec for _, sec in s["top_projects"]) or 1
        for name, seconds in s["top_projects"] or [(tr("Noch keine Projektzeit"), 0)]:
            line = QHBoxLayout()
            host = QWidget()
            host.setLayout(line)
            line.setContentsMargins(0, 0, 0, 0)
            line.addWidget(label(name, "rowTitle"), 1)
            if seconds:
                line.addWidget(label(f"{stats.hours_text(seconds)} · {de_number(100 * seconds / total, 0)} %",
                                     "rowMeta"))
            self.top_list.addWidget(host)
        self.stats = s

    def refresh_wins(self):
        """Phase 47: every milestone – reached ones with their date, open ones with progress."""
        achievements.check(self._db)
        reached = achievements.reached(self._db)
        items = achievements.all_milestones(achievements.facts(self._db), reached)
        while self.wins_grid.count():
            item = self.wins_grid.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for i, m in enumerate(items):
            if m["reached"]:
                text, meta = "✓  " + m["title"], de_date(m["reached"])
            else:
                text, meta = "○  " + m["title"], f"{m['value']}/{m['n']}"
            box = _stat_line(text, meta, bool(m["reached"]))
            self.wins_grid.addWidget(box, i // 2, i % 2)
        self.wins_count.setText(f"{len(reached)}/{len(items)}")

    # --- Allgemein -------------------------------------------------------------------
    def _build_general(self, col):
        start = Card(tr("Start"))
        start.body.addWidget(label(tr("Diese Seite erscheint nach dem Start."), "rowMeta"))
        self.start_page = QComboBox()
        self.start_page.setFixedWidth(260)
        from .. import command_features
        self.start_page.addItem("Home", "home")
        for f in command_features():
            if f.id != "settings":
                self.start_page.addItem(f.title, f.id)
        self.start_page.activated.connect(lambda i: self._save("start_page", self.start_page.itemData(i)))
        start.body.addWidget(self.start_page)
        self.greeting_box = QCheckBox(tr("Begrüßung und Spruch beim Entsperren zeigen"))
        self.greeting_box.toggled.connect(lambda on: self._save("greeting", on))
        start.body.addWidget(self.greeting_box)
        self.autostart_box = QCheckBox(tr("Mit Windows starten") if autostart.WINDOWS_LABEL else tr("Beim Anmelden starten"))
        self.autostart_box.setToolTip(tr("Trägt Compago in den Windows-Autostart ein (nur für dich, ohne Adminrechte)."))
        self.autostart_box.toggled.connect(self.set_autostart)
        self.autostart_box.setVisible(autostart.supported())
        start.body.addWidget(self.autostart_box)
        col.addWidget(start)

        lang = Card(tr("Sprache"))
        lang.body.addWidget(label(tr("Die Sprache von Compago. Deine eigenen Inhalte bleiben, wie du sie geschrieben hast."),
                                  "rowMeta", wrap=True))
        self.language_box = QComboBox()
        self.language_box.setFixedWidth(260)
        for code, name in i18n.LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.activated.connect(lambda i: self.choose_language(self.language_box.itemData(i)))
        lang.body.addWidget(self.language_box)
        self.language_note = label("", "rowMeta", wrap=True)
        self.restart_button = button("", "")
        self.restart_button.setMinimumWidth(180)
        self.restart_button.clicked.connect(self.restart_requested.emit)
        lang.body.addWidget(self.language_note)
        lang.body.addWidget(self.restart_button, alignment=Qt.AlignLeft)
        self.language_note.hide()
        self.restart_button.hide()
        col.addWidget(lang)

        window = Card(tr("Fenster"))
        self.tray_box = QCheckBox(tr("Beim Schließen im Infobereich weiterlaufen"))
        self.tray_box.setToolTip(tr("Das Fenster verschwindet, Erinnerungen und Timer laufen weiter. "
                                 "Ein Klick auf das Compago-Symbol unten rechts holt es zurück."))
        self.tray_box.toggled.connect(lambda on: self._save("close_to_tray", on))
        window.body.addWidget(self.tray_box)
        col.addWidget(window)

        helpers = Card(tr("Beim Arbeiten in anderen Programmen"))
        self.overlay_box = QCheckBox(tr("Desktop-Overlay zeigen (Aufgaben, Serie, CPU, RAM, GPU)"))
        self.overlay_box.setToolTip(tr("Ein kleines Fenster, das über allen Programmen bleibt. Dort abhaken oder "
                                    "neue Aufgaben eintippen. Mit der Maus verschieben."))
        self.overlay_box.toggled.connect(lambda on: self._save("overlay", on))
        helpers.body.addWidget(self.overlay_box)
        self.guard_box = QCheckBox(tr("Aufnahme-Wächter (Speicher, GPU-Hitze)"))
        self.guard_box.setToolTip(tr("Läuft OBS oder ein anderes Aufnahmeprogramm, warnt Compago bei wenig Platz "
                                  "im Aufnahme-Ordner oder einer heißen Grafikkarte."))
        self.guard_box.toggled.connect(lambda on: self._save("guard", on))
        helpers.body.addWidget(self.guard_box)
        row = QHBoxLayout()
        self.guard_free = QComboBox()
        for gb in user_settings.GUARD_FREE_CHOICES:
            self.guard_free.addItem(tr("unter {gb} GB frei", gb=gb), gb)
        self.guard_free.activated.connect(lambda i: self._save("guard_free_gb", self.guard_free.itemData(i)))
        self.guard_heat = QComboBox()
        for c in user_settings.GUARD_HEAT_CHOICES:
            self.guard_heat.addItem(tr("GPU ab {c} °C", c=c), c)
        self.guard_heat.activated.connect(lambda i: self._save("guard_gpu_c", self.guard_heat.itemData(i)))
        row.addWidget(label(tr("Warnen bei"), "rowMeta"))
        row.addWidget(self.guard_free)
        row.addWidget(self.guard_heat)
        row.addStretch()
        helpers.body.addLayout(row)
        col.addWidget(helpers)

    def refresh_general(self):
        for box, on in ((self.greeting_box, self.settings["greeting"]),
                        (self.tray_box, self.settings["close_to_tray"]),
                        (self.overlay_box, self.settings["overlay"]),
                        (self.guard_box, self.settings["guard"]),
                        (self.autostart_box, autostart.is_enabled())):
            box.blockSignals(True)
            box.setChecked(on)
            box.blockSignals(False)
        self.start_page.setCurrentIndex(max(0, self.start_page.findData(self.settings["start_page"])))
        self.guard_free.setCurrentIndex(max(0, self.guard_free.findData(self.settings["guard_free_gb"])))
        self.guard_heat.setCurrentIndex(max(0, self.guard_heat.findData(self.settings["guard_gpu_c"])))
        self.language_box.setCurrentIndex(max(0, self.language_box.findData(i18n.saved(self._db))))

    def choose_language(self, code):
        """Saved at once; the texts change when Compago starts again (in the new language)."""
        i18n.save(code, self._db)
        changed = code != i18n.language()
        self.language_note.setText(i18n.tr_in(code, "Compago startet neu, damit alle Texte in der neuen Sprache erscheinen."))
        self.restart_button.setText(i18n.tr_in(code, "Jetzt neu starten"))
        self.language_note.setVisible(changed)
        self.restart_button.setVisible(changed)

    def set_autostart(self, on):
        state = autostart.set_enabled(on)
        if state != on:
            self.autostart_box.blockSignals(True)
            self.autostart_box.setChecked(state)
            self.autostart_box.blockSignals(False)

    # --- Mitteilungen ----------------------------------------------------------------
    def _build_notifications(self, col):
        card = Card(tr("Was dich erreicht"))
        prefs = notification_store.prefs(self._db)
        self.notify_boxes = {}
        for key, text in NOTIFY_LABELS:
            box = QCheckBox(text)
            box.setChecked(prefs[key])
            box.toggled.connect(lambda on, k=key: notification_store.set_pref(k, on, self._db))
            card.body.addWidget(box)
            self.notify_boxes[key] = box
        col.addWidget(card)

        quiet = Card(tr("Ruhezeiten"))
        quiet.body.addWidget(label(tr("In dieser Zeit erscheinen keine Hinweise. Die Mitteilungen werden trotzdem "
                                   "gesammelt."), "rowMeta", wrap=True))
        self.quiet_box = QCheckBox(tr("Ruhezeiten an"))
        self.quiet_box.setChecked(self.settings["quiet_on"])
        self.quiet_box.toggled.connect(lambda on: self._save("quiet_on", on))
        quiet.body.addWidget(self.quiet_box)
        row = QHBoxLayout()
        self.quiet_from = QTimeEdit(QTime.fromString(self.settings["quiet_from"], "HH:mm"))
        self.quiet_to = QTimeEdit(QTime.fromString(self.settings["quiet_to"], "HH:mm"))
        for edit, key in ((self.quiet_from, "quiet_from"), (self.quiet_to, "quiet_to")):
            edit.setDisplayFormat("HH:mm")
            edit.setFixedWidth(100)
            edit.timeChanged.connect(lambda t, k=key: self._save(k, t.toString("HH:mm")))
        row.addWidget(label(tr("Von"), "rowMeta"))
        row.addWidget(self.quiet_from)
        row.addWidget(label(tr("bis"), "rowMeta"))
        row.addWidget(self.quiet_to)
        row.addStretch()
        quiet.body.addLayout(row)
        col.addWidget(quiet)

    # --- Darstellung & Leiste --------------------------------------------------------
    def _build_look(self, col):
        card = Card(tr("Darstellung"))
        self.look_label = label("", "rowMeta", wrap=True)
        card.body.addWidget(self.look_label)
        go = button(tr("Darstellung öffnen"), "ghostButton")
        go.clicked.connect(lambda: self.feature_requested.emit("appearance"))
        card.body.addWidget(go, alignment=Qt.AlignLeft)
        col.addWidget(card)
        rail = Card(tr("Leiste"))
        rail.body.addWidget(label(tr("Welche Seiten links in der Leiste stehen, in welcher Reihenfolge, und was "
                                  "oben angeheftet ist."), "rowMeta", wrap=True))
        custom = button(tr("Leiste anpassen …"), "ghostButton")
        custom.clicked.connect(self.customize_rail_requested.emit)
        rail.body.addWidget(custom, alignment=Qt.AlignLeft)
        col.addWidget(rail)

    # --- Daten & Sicherung -----------------------------------------------------------
    def _build_data(self, col):
        card = Card(tr("Deine Daten"))
        self.data_label = label("", "rowMeta", wrap=True)
        self.data_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        card.body.addWidget(self.data_label)
        row = QHBoxLayout()
        now = button(tr("Jetzt sichern"), "ghostButton")
        now.clicked.connect(self.backup_now)
        folder = button(tr("Ordner öffnen"), "ghostButton")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(backup.folder(self._db)))))
        more = button(tr("Sicherung öffnen"), "ghostButton")
        more.clicked.connect(lambda: self.feature_requested.emit("backup"))
        history = button(tr("Verlauf öffnen"), "ghostButton", tr("Was sich wann geändert hat – und zurückholen"))
        history.clicked.connect(lambda: self.feature_requested.emit("history"))
        self.history_button = history
        for b in (now, folder, more, history):
            row.addWidget(b)
        row.addStretch()
        card.body.addLayout(row)
        col.addWidget(card)

    def refresh_data(self):
        info = backup.summary(self._db)
        newest = info["newest"]
        last = f"{newest['created']:%d.%m.%Y %H:%M} ({tr(newest['kind_label'])})" if newest else tr("noch keine")
        self.data_label.setText("\n".join([
            tr("Speicherort: {path}", path=info["path"]),
            tr("Größe: {size} · {n} Sicherungen ({total})", size=_size(info["size"]), n=info["count"],
               total=_size(info["total_size"])),
            tr("Letzte Sicherung: {last}", last=last)]))
        look, _ = appearance.load(self._db)
        preset = appearance.PRESETS.get(look["preset"], {}).get("label") or look["preset"].removeprefix("custom:")
        self.look_label.setText(tr("Stil: {name}", name=tr(preset))
                                + (" · " + tr("Akzent {color}", color=look["accent"]) if look["accent"] else "")
                                + (tr(" · Weniger Bewegung") if look["reduced_motion"] else ""))

    def backup_now(self):
        backup.create(self._db, "manuell")
        self.refresh_data()

    # --- Über ------------------------------------------------------------------------
    def _build_about(self, col):
        card = Card(tr("Über"))
        head = QHBoxLayout()
        head.addWidget(brand.Wordmark(mark_size=56, vertical=False))
        head.addStretch()
        card.body.addLayout(head)
        card.body.addWidget(label(tr(brand.TAGLINE), "brandTagline"))
        card.body.addWidget(label(f"{APP_NAME} {version_label()} – " + tr("die Desktop-App für Content Creator. "
                                                         "Alles läuft lokal auf deinem PC."), "rowMeta", wrap=True))
        col.addWidget(card)
        # v0.67.2 (developer, 13.12.2026: "ein Text, der beschreibt, was Compago macht")
        what = Card(tr("Was Compago macht"))
        what.body.setSpacing(12)
        for text in ABOUT_WHAT:
            what.body.addWidget(label(tr(text), "bodyText", wrap=True))
        col.addWidget(what)
        # v0.67.14 (developer, 14.12.2026: "Bug or Idea?"): a report opens GitHub with the form chosen
        # and version, system and language filled in – nothing personal.
        from ...core import feedback
        report = Card(tr("Fehler oder Idee?"))
        report.body.setSpacing(12)
        report.body.addWidget(label(tr("Sag uns, was hakt oder was fehlt. Es öffnet sich GitHub, Version und System "
                                       "sind schon eingetragen."), "bodyText", wrap=True))
        row = QHBoxLayout()
        for kind, text in (("bug", tr("Fehler melden")), ("idea", tr("Idee vorschlagen"))):
            btn = button(text, "ghostButton", opens_window=True)
            btn.clicked.connect(lambda _=False, k=kind: QDesktopServices.openUrl(
                QUrl(feedback.issue_url(k, i18n.language()))))
            row.addWidget(btn)
            setattr(self, f"{kind}_button", btn)
        row.addStretch()
        report.body.addLayout(row)
        col.addWidget(report)
        from ...ui.update_panel import UpdatePanel        # Phase 59: update in place, no new Setup by hand
        self.update_panel = UpdatePanel(self._db)
        col.addWidget(self.update_panel)
        keys = Card(tr("Tastenkürzel"))
        grid = QGridLayout()
        grid.setVerticalSpacing(8)
        grid.setHorizontalSpacing(20)
        for r, (k, text) in enumerate(SHORTCUTS):
            grid.addWidget(label(k, "kbd"), r, 0)
            grid.addWidget(label(text, "rowMeta"), r, 1)
        grid.setColumnStretch(1, 1)
        keys.body.addLayout(grid)
        col.addWidget(keys)

    # --- Rechtliches ----------------------------------------------------------------
    def _build_legal(self, col):
        card = Card(tr("Rechtliches"))
        card.body.setSpacing(12)
        for n, text in enumerate(LEGAL):
            item = label(tr(text), "bodyText" if n else "rowTitle", wrap=True)
            item.setTextInteractionFlags(Qt.TextSelectableByMouse)
            card.body.addWidget(item)
        col.addWidget(card)
