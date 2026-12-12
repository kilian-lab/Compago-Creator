"""Creator Studio: the YouTube channel – optional. Without a connection nothing goes online.

Not connected: the steps for the app key from Google, then "Mit YouTube verbinden" (Google's
page opens in the browser). Connected: Übersicht, Analysen, Videos, Planung. Numbers come
from the last sync ("Stand: …"); syncing runs in the background, the page never waits.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QMessageBox, QStackedWidget, QVBoxLayout, QWidget)

from ...integrations import youtube
from ...integrations.google import GoogleError
from ...storage import content_store, project_store, template_store
from ...storage import youtube_store as store
from ...ui import motion
from ...ui.widgets.common import Card, FeaturePage, button, de_number, label
from ...ui.widgets.forms import DateField, project_combo
from ...ui.widgets.thumbs import load_pixmap
from ...ui.widgets.chart import Chart
from .video_dialog import VideoDialog
from compago.i18n import tr

TABS = [("overview", tr("Übersicht")), ("analytics", tr("Analysen")), ("videos", tr("Videos")), ("plan", tr("Planung"))]
RANGES = [(7, tr("7 Tage")), (28, tr("28 Tage")), (90, tr("90 Tage")), (365, tr("1 Jahr")), (None, tr("Eigener Zeitraum"))]
METRICS = [("views", tr("Aufrufe")), ("minutes", tr("Wiedergabezeit (Std.)")), ("net_subs", tr("Abonnenten (netto)")),
           ("engagement", tr("Interaktionen (%)")), ("uploads", tr("Uploads pro Woche"))]
STEPS = tr("So bekommst du den App-Schlüssel (einmalig, kostenlos):\n"
           "1. console.cloud.google.com öffnen und ein neues Projekt anlegen (Name egal).\n"
           "2. „YouTube Data API v3“ und „YouTube Analytics API“ aktivieren.\n"
           "3. OAuth-Zustimmungsbildschirm: „Extern“, deine eigene Google-Adresse als Testnutzer eintragen.\n"
           "4. Anmeldedaten → Erstellen → OAuth-Client-ID → Typ „Desktop-App“.\n"
           "5. Client-ID und Clientschlüssel hier eintragen und speichern.\n\n"
           "Compago darf deinen Kanal nur lesen, nichts hochladen oder ändern. Dein Passwort gibst du nur bei Google "
           "ein. Der Zugang wird verschlüsselt auf diesem PC gespeichert.")
SIGNING_IN = tr("Im Browser bei Google anmelden und den Zugriff erlauben …")
PRIVACY = {"public": tr("öffentlich"), "unlisted": tr("nicht gelistet"), "private": tr("privat")}


def number(value, digits=0):
    return "–" if value is None else de_number(value, digits)


def duration(seconds):
    if seconds is None:
        return "–"
    seconds = int(round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def change(now, before):
    if now is None or not before:
        return ""
    diff = (now - before) / abs(before) * 100
    return tr("{sign}{n} % zum Zeitraum davor", sign="+" if diff >= 0 else "–", n=de_number(abs(diff), 0))


def series(rows, metric):
    out = []
    for r in rows:
        if metric == "minutes":
            value = None if r["minutes"] is None else r["minutes"] / 60
        elif metric == "net_subs":
            value = None if r["subs_gained"] is None else r["subs_gained"] - (r["subs_lost"] or 0)
        elif metric == "engagement":
            inter = [r[k] for k in ("likes", "comments", "shares") if r[k] is not None]
            value = sum(inter) / r["views"] * 100 if inter and r["views"] else None
        else:
            value = r[metric]
        if value is not None:
            out.append((r["day"], value))
    return out


class Tile(QWidget):
    def __init__(self, title):
        super().__init__()
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        col.addWidget(label(title, "sectionLabel"))
        self.value = label("–", "bigName")
        self.detail = label("", "dim", wrap=True)
        col.addWidget(self.value)
        col.addWidget(self.detail)

    def show(self, value, detail=""):
        motion.count_to(self.value, value)
        self.detail.setText(detail)


class CreatorView(FeaturePage):
    def __init__(self, db_path=None):
        super().__init__(tr("YouTube-Studio"), tr("Dein YouTube-Kanal: Zahlen, Videos und Planung. Optional – ohne "
                                                  "Verbindung bleibt Compago komplett offline."))
        self._db = db_path
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="compago-youtube")
        self._job, self._job_done, self._sign_in = None, None, None
        self._poll = QTimer(self)
        self._poll.setInterval(200)
        self._poll.timeout.connect(self._check_job)
        self.range_days, self.chart_metric = 28, "views"
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_setup())
        self.stack.addWidget(self._build_connected())
        self.body.addWidget(self.stack, 1)
        self.refresh()

    # ------------------------------------------------------------------ not connected
    def _build_setup(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        card = Card(tr("YouTube verbinden"))
        card.setMaximumWidth(760)
        card.body.addWidget(label(STEPS, "bodyText", wrap=True))
        self.client_id = QLineEdit()
        self.client_id.setPlaceholderText(tr("Client-ID (…apps.googleusercontent.com)"))
        self.client_secret = QLineEdit()
        self.client_secret.setPlaceholderText(tr("Clientschlüssel"))
        self.client_secret.setEchoMode(QLineEdit.Password)
        for w in (self.client_id, self.client_secret):
            w.setObjectName("inlineEdit")
            card.body.addWidget(w)
        line = QHBoxLayout()
        save = button(tr("Schlüssel speichern"), "ghostButton")
        save.clicked.connect(lambda: self.save_key())
        self.connect_button = button(tr("Mit YouTube verbinden"), "ghostButton")
        self.connect_button.clicked.connect(lambda: self.connect_channel())
        line.addWidget(save)
        line.addWidget(self.connect_button)
        line.addStretch()
        card.body.addLayout(line)
        self.setup_status = label("", "rowMeta", wrap=True)
        card.body.addWidget(self.setup_status)
        card.body.addStretch()
        row.addWidget(card, 3)
        row.addStretch(1)
        return page

    def save_key(self, client_id=None, secret=None):
        try:
            youtube.set_app_key(client_id or self.client_id.text(), secret or self.client_secret.text(), self._db)
        except ValueError as error:
            self.setup_status.setText(str(error))
            return False
        self.client_secret.clear()
        self.setup_status.setText(tr("Schlüssel gespeichert (verschlüsselt). Jetzt „Mit YouTube verbinden“."))
        self._fill_setup()
        return True

    def connect_channel(self, open_browser=True):
        """Google's page opens; Compago waits in the background for the answer."""
        if self._sign_in is not None:
            return self._sign_in
        if self._job is not None:                    # v0.65.3: a running sync would swallow the sign-in's answer
            self._say(tr("Moment – gerade wird aktualisiert. Danach noch einmal versuchen."))
            return None
        try:
            self._sign_in = youtube.start_sign_in(self._db)
        except ValueError as error:
            self._say(str(error))
            return None
        if open_browser:
            QDesktopServices.openUrl(QUrl(self._sign_in.url))
        self._say(SIGNING_IN)
        self._run(lambda: youtube.finish_sign_in(self._sign_in, self._db), self._connected)
        return self._sign_in

    def _connected(self, result, error):
        self._sign_in = None
        if error:
            self._say(str(error))
        else:
            self._say(tr("Verbunden und aktualisiert."))
        self.refresh()

    # ------------------------------------------------------------------ connected
    def _build_connected(self):
        page = QWidget()
        col = QVBoxLayout(page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        head = QHBoxLayout()
        self.avatar = label("")
        self.avatar.setFixedSize(56, 56)
        head.addWidget(self.avatar)
        names = QVBoxLayout()
        self.channel_name = label("", "bigName")
        self.channel_meta = label("", "rowMeta")
        names.addWidget(self.channel_name)
        names.addWidget(self.channel_meta)
        head.addLayout(names, 1)
        self.channel_box = QComboBox()
        self.channel_box.activated.connect(lambda _: self._choose_channel(self.channel_box.currentData()))
        head.addWidget(self.channel_box)
        self.sync_button = button(tr("Jetzt aktualisieren"), "ghostButton")
        self.sync_button.clicked.connect(lambda: self.sync_now())
        add = button(tr("+ Kanal"), "ghostButton", tr("Einen weiteren Kanal verbinden"))
        add.clicked.connect(lambda: self.connect_channel())
        off = button(tr("Trennen …"), "ghostButton", tr("Zugriff bei Google widerrufen und alle Kanaldaten hier löschen"))
        off.clicked.connect(lambda: self.disconnect())
        for b in (self.sync_button, add, off):
            head.addWidget(b)
        col.addLayout(head)
        self.status = label("", "rowMeta", wrap=True)
        col.addWidget(self.status)

        tabs = QHBoxLayout()
        group = QButtonGroup(self)
        self.tab_buttons = {}
        for key, text in TABS:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(len(text) * 8 + 28)
            chip.clicked.connect(lambda checked=False, k=key: self.show_tab(k))
            group.addButton(chip)
            tabs.addWidget(chip)
            self.tab_buttons[key] = chip
        tabs.addStretch()
        col.addLayout(tabs)
        self.tabs = QStackedWidget()
        self.tabs.addWidget(self._build_overview())
        self.tabs.addWidget(self._build_analytics())
        self.tabs.addWidget(self._build_videos())
        self.tabs.addWidget(self._build_plan())
        col.addWidget(self.tabs, 1)
        self.tab_buttons["overview"].setChecked(True)
        return page

    def _build_overview(self):
        card = Card(tr("Letzte 28 Tage"))
        grid = QGridLayout()
        self.tiles = {}
        for n, (key, title) in enumerate((("subscribers", tr("Abonnenten")), ("views", tr("Aufrufe")),
                                          ("hours", tr("Wiedergabezeit")), ("net_subs", tr("Neue Abonnenten")),
                                          ("avg", tr("Ø Wiedergabedauer")), ("engagement", tr("Interaktionen")))):
            self.tiles[key] = Tile(title)
            grid.addWidget(self.tiles[key], n // 3, n % 3)
        card.body.addLayout(grid)
        self.overview_chart = Chart()
        card.body.addWidget(label(tr("Aufrufe pro Tag"), "muted"))
        card.body.addWidget(self.overview_chart, 1)
        return card

    def _build_analytics(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        card = Card(tr("Analysen"))
        bar = QHBoxLayout()
        group = QButtonGroup(self)
        self.range_buttons = {}
        for days, text in RANGES:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(len(text) * 8 + 24)
            chip.clicked.connect(lambda checked=False, d=days: self.set_range(d))
            group.addButton(chip)
            bar.addWidget(chip)
            self.range_buttons[days] = chip
        bar.addStretch()
        card.body.addLayout(bar)
        custom = QHBoxLayout()
        self.date_from, self.date_to = DateField(tr("Von")), DateField(tr("Bis"))
        for field in (self.date_from, self.date_to):
            field.enabled.setChecked(True)
            field.edit.dateChanged.connect(lambda _: self.range_days is None and self.fill_analytics())
            custom.addWidget(field)
        self.custom_row = QWidget()
        self.custom_row.setLayout(custom)
        card.body.addWidget(self.custom_row)
        line = QHBoxLayout()
        self.metric_box = QComboBox()
        for key, text in METRICS:
            self.metric_box.addItem(text, key)
        self.metric_box.currentIndexChanged.connect(lambda _: self.fill_analytics())
        self.compare = QCheckBox(tr("Mit dem Zeitraum davor vergleichen"))
        self.compare.toggled.connect(lambda _: self.fill_analytics())
        line.addWidget(self.metric_box)
        line.addWidget(self.compare)
        line.addStretch()
        card.body.addLayout(line)
        self.analytics_chart = Chart()
        card.body.addWidget(self.analytics_chart, 1)
        self.analytics_totals = label("", "bodyText", wrap=True)
        card.body.addWidget(self.analytics_totals)
        row.addWidget(card, 3)
        side = QVBoxLayout()
        self.top_card, self.low_card = Card(tr("Am besten")), Card(tr("Am schwächsten"))
        self.top_list, self.low_list = QListWidget(), QListWidget()
        for c, lst in ((self.top_card, self.top_list), (self.low_card, self.low_list)):
            lst.setObjectName("itemList")
            lst.itemDoubleClicked.connect(lambda item: self.open_video(item.data(Qt.UserRole)))
            c.body.addWidget(lst, 1)
            side.addWidget(c, 1)
        row.addLayout(side, 2)
        self.range_buttons[28].setChecked(True)
        return page

    def _build_videos(self):
        card = Card(tr("Videos"))
        tools = QHBoxLayout()
        self.video_search = QLineEdit()
        self.video_search.setObjectName("inlineEdit")
        self.video_search.setPlaceholderText(tr("Suchen …"))
        self.video_search.textChanged.connect(lambda _: self.fill_videos())
        self.category_box = QComboBox()
        self.category_box.currentIndexChanged.connect(lambda _: self.fill_videos())
        tools.addWidget(self.video_search, 1)
        tools.addWidget(self.category_box)
        card.body.addLayout(tools)
        self.video_list = QListWidget()
        self.video_list.setObjectName("itemList")
        self.video_list.setIconSize(QSize(128, 72))
        self.video_list.itemDoubleClicked.connect(lambda item: self.open_video(item.data(Qt.UserRole)))
        card.body.addWidget(self.video_list, 1)
        return card

    def _build_plan(self):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        upcoming = Card(tr("Geplant und noch nicht öffentlich"))
        self.upcoming = QListWidget()
        self.upcoming.setObjectName("itemList")
        self.upcoming.itemDoubleClicked.connect(lambda item: self.open_video(item.data(Qt.UserRole)))
        upcoming.body.addWidget(self.upcoming, 1)
        row.addWidget(upcoming, 1)
        work = Card(tr("In Arbeit"))
        self.pipeline_text = label("", "bodyText", wrap=True)
        work.body.addWidget(self.pipeline_text)
        for text, slot, tip in ((tr("Content-Planer öffnen"), lambda: self.open_requested.emit("feature:planner", 0), ""),
                                (tr("Video vorbereiten …"), lambda: self.prepare_video(),
                                 tr("Ein Projekt mit Produktions-Checkliste"))):
            b = button(text, "ghostButton", tip)
            b.clicked.connect(slot)
            work.body.addWidget(b, alignment=Qt.AlignLeft)
        work.body.addWidget(label(tr("Upload-Rhythmus (Videos pro Woche)"), "muted"))
        self.upload_chart = Chart()
        work.body.addWidget(self.upload_chart, 1)
        row.addWidget(work, 1)
        return page

    # ------------------------------------------------------------------ data
    def refresh(self):
        now = youtube.state(self._db)                # the same answer Integrationen gets (v0.65.3)
        self.channel_id, self.channel = now["channel_id"], now["channel"]
        self.stack.setCurrentIndex(1 if self.channel_id else 0)
        if not self.channel_id:
            self._fill_setup()
            self.info_label.setText(tr("Nicht verbunden"))
            return
        if self._job is None and now["error"]:
            self.status.setText(tr("Letzte Aktualisierung fehlgeschlagen: {why}", why=now["error"]))
        elif self._job is None and self._sign_in is None and self.status.text() == SIGNING_IN:
            self.status.setText("")                  # no sign-in is waiting any more
        if self.channel is None:                     # signed in, the channel itself is not stored yet
            self.channel_name.setText(tr("Kanal wird geladen …"))
            self.channel_meta.setText("")
            self.info_label.setText(tr("Verbunden"))
        else:
            self._fill_head()
            self.fill_overview()
            self.fill_analytics()
            self.fill_videos()
            self.fill_plan()
        if youtube.due(self.channel_id, self._db) and self._job is None and self.isVisible():
            self.sync_now()

    def _fill_setup(self):
        has_key = youtube.app_key(self._db) is not None
        self.connect_button.setEnabled(has_key)
        if has_key and not self.setup_status.text():
            self.setup_status.setText(tr("Schlüssel ist gespeichert. Mit „Mit YouTube verbinden“ geht es weiter."))

    def _fill_head(self):
        c = self.channel
        pix = load_pixmap(c["avatar_path"], 56, 56) if c["avatar_path"] else None
        self.avatar.setPixmap(pix) if pix else self.avatar.setText("")
        self.channel_name.setText(c["title"] or "–")
        subs = tr("verborgen") if c["hidden_subscribers"] else number(c["subscribers"])
        self.channel_meta.setText(
            f"{c['custom_url'] or ''}   ·   "
            + tr("{subs} Abonnenten   ·   {views} Aufrufe   ·   {videos} Videos", subs=subs, views=number(c["views"]),
                 videos=number(c["videos"]))
            + (f"   ·   {c['country']}" if c["country"] else ""))
        last = youtube.last_sync(self.channel_id, self._db)
        self.info_label.setText(tr("Stand: {when}", when=f"{datetime.fromtimestamp(last):%d.%m. %H:%M}") if last
                                else tr("Verbunden"))
        self.channel_box.clear()
        for cid in youtube.connected(self._db):
            row = store.channel(cid, self._db)
            self.channel_box.addItem(row["title"] if row else cid, cid)
        self.channel_box.setCurrentIndex(max(0, self.channel_box.findData(self.channel_id)))
        self.channel_box.setVisible(self.channel_box.count() > 1)

    def fill_overview(self):
        start, end = store.period(28)
        rows = store.days(self.channel_id, start, end, self._db)
        before = store.totals(store.days(self.channel_id, *store.previous(start, end), self._db))
        t = store.totals(rows)
        c = self.channel
        self.tiles["subscribers"].show(tr("verborgen") if c["hidden_subscribers"] else number(c["subscribers"]),
                                       tr("gesamt"))
        self.tiles["views"].show(number(t["views"]), change(t["views"], before["views"]))
        hours = None if t["minutes"] is None else t["minutes"] / 60
        self.tiles["hours"].show(tr("{n} Std.", n=number(hours)), change(t["minutes"], before["minutes"]))
        self.tiles["net_subs"].show(number(t["net_subs"]), change(t["net_subs"], before["net_subs"]))
        self.tiles["avg"].show(duration(t["avg_duration_s"]), tr("Minuten:Sekunden"))
        self.tiles["engagement"].show(f"{number(t['engagement'], 1)} %", tr("Likes, Kommentare, Teilen je Aufruf"))
        self.overview_chart.set_data([series(rows, "views")] if rows else [], [tr("Aufrufe")])

    def current_range(self):
        if self.range_days is None:
            start, end = date.fromisoformat(self.date_from.value()), date.fromisoformat(self.date_to.value())
            return (start, end) if start <= end else (end, start)
        return store.period(self.range_days)

    def set_range(self, days):
        self.range_days = days
        self.range_buttons[days].setChecked(True)
        self.custom_row.setVisible(days is None)
        self.fill_analytics()

    def fill_analytics(self):
        if not getattr(self, "channel_id", None):
            return
        self.custom_row.setVisible(self.range_days is None)
        start, end = self.current_range()
        metric = self.metric_box.currentData()
        rows = store.days(self.channel_id, start, end, self._db)
        if metric == "uploads":
            weeks = max(4, ((end - start).days + 7) // 7)
            data = [store.uploads_per_week(store.videos(self.channel_id, self._db), weeks, end)]
            names = [tr("Uploads")]
        else:
            data, names = [series(rows, metric)], [dict(METRICS)[metric]]
            if self.compare.isChecked():                 # the period before, laid over day by day
                p_start, p_end = store.previous(start, end)
                old = series(store.days(self.channel_id, p_start, p_end, self._db), metric)
                shift = (start - p_start).days
                data.append([((date.fromisoformat(d) + timedelta(days=shift)).isoformat(), v) for d, v in old])
                names.append(tr("Zeitraum davor"))
        self.analytics_chart.set_data([s for s in data if s], names, "bar" if metric == "uploads" else "line")
        t = store.totals(rows)
        self.analytics_totals.setText(
            f"{start:%d.%m.%Y} – {end:%d.%m.%Y}:  "
            + tr("{views} Aufrufe · {hours} Std. Wiedergabezeit · Ø {avg} · {subs} Abonnenten netto · {likes} Likes · "
                 "{comments} Kommentare · {shares} Mal geteilt", views=number(t["views"]),
                 hours=number(None if t["minutes"] is None else t["minutes"] / 60), avg=duration(t["avg_duration_s"]),
                 subs=number(t["net_subs"]), likes=number(t["likes"]), comments=number(t["comments"]),
                 shares=number(t["shares"]))
            + ("" if rows else "\n" + tr("Für diesen Zeitraum sind noch keine Zahlen geladen.")))
        ranking = store.ranking(self.channel_id, str(start), str(end), self._db)
        if not ranking and self._job is None and self.range_days is None and youtube.connected(self._db):
            self._run(lambda: youtube.sync_ranking(self.channel_id, start, end, self._db), lambda *_: self.fill_analytics())
        for lst, rows_ in ((self.top_list, ranking[:10]), (self.low_list, list(reversed(ranking))[:10])):
            lst.clear()
            for r in rows_:
                item = QListWidgetItem(f"{r['title'] or r['video_id']}\n"
                                       + tr("{views} Aufrufe · Ø {avg} · {likes} Likes", views=number(r["views"]),
                                            avg=duration(r["avg_duration_s"]), likes=number(r["likes"])))
                item.setData(Qt.UserRole, r["video_id"])
                lst.addItem(item)
            if not rows_:
                lst.addItem(tr("Noch keine Zahlen für diesen Zeitraum."))

    def fill_videos(self):
        if not getattr(self, "channel_id", None):
            return
        current = self.category_box.currentData()
        self.category_box.blockSignals(True)
        self.category_box.clear()
        self.category_box.addItem(tr("Alle Kategorien"), None)
        for c in store.categories(self.channel_id, self._db):
            self.category_box.addItem(c, c)
        self.category_box.setCurrentIndex(max(0, self.category_box.findData(current)))
        self.category_box.blockSignals(False)
        self.video_list.clear()
        status = PRIVACY
        for v in store.videos(self.channel_id, self._db, self.video_search.text().strip() or None,
                               self.category_box.currentData()):
            when = v["published_at"][:10] if v["published_at"] else ""
            day = f"{date.fromisoformat(when):%d.%m.%Y}" if when else "–"
            item = QListWidgetItem(f"{v['title']}\n{day} · {status.get(v['privacy'], v['privacy'] or '–')} · "
                                   + tr("{views} Aufrufe · {likes} Likes · {comments} Kommentare", views=number(v["views"]),
                                        likes=number(v["likes"]), comments=number(v["comments"]))
                                   + (f" · {v['category']}" if v["category"] else ""))
            pix = load_pixmap(v["thumb_path"], 128, 72) if v["thumb_path"] else None
            if pix:
                item.setIcon(QIcon(pix))
            item.setData(Qt.UserRole, v["id"])
            self.video_list.addItem(item)

    def fill_plan(self):
        self.upcoming.clear()
        for v in store.videos(self.channel_id, self._db):
            if v["privacy"] != "public" or v["publish_at"]:
                when = tr("geplant für {when}", when=f"{datetime.fromisoformat(v['publish_at'].replace('Z', '+00:00')).astimezone():%d.%m. %H:%M}") \
                    if v["publish_at"] else {k: PRIVACY[k] for k in ("private", "unlisted")}.get(v["privacy"], "")
                item = QListWidgetItem(f"{v['title']}\n{when}")
                item.setData(Qt.UserRole, v["id"])
                self.upcoming.addItem(item)
        if not self.upcoming.count():
            self.upcoming.addItem(tr("Nichts geplant."))
        counts = {}
        for i in content_store.list_items(self._db):
            counts[i["stage"]] = counts.get(i["stage"], 0) + 1
        self.pipeline_text.setText(tr("In der YouTube-Pipeline:") + " " + (", ".join(f"{k}: {v}" for k, v in counts.items())
                                                                          or tr("noch nichts.")))
        self.upload_chart.set_data([store.uploads_per_week(store.videos(self.channel_id, self._db))], [tr("Uploads")], "bar")

    # ------------------------------------------------------------------ actions
    def show_tab(self, key):
        self.tab_buttons[key].setChecked(True)
        self.tabs.setCurrentIndex([k for k, _ in TABS].index(key))
        motion.reveal(self.tabs.currentWidget())

    def sync_now(self):
        if self._job is not None or not self.channel_id:
            return False
        self.sync_button.setEnabled(False)
        self._say(tr("Wird aktualisiert …"))
        self._run(lambda: youtube.sync(self.channel_id, self._db), self._synced)
        return True

    def _synced(self, result, error):
        self.sync_button.setEnabled(True)
        if error:
            self._say(str(error) + ("" if getattr(error, "kind", "") != "expired" else " " + tr("(oben: „+ Kanal“)")))
        else:
            self._say(tr("Aktualisiert: {videos} Videos, {days} Tage Statistik.", videos=result["videos"],
                         days=result["days"]))
        self.refresh()

    def _choose_channel(self, channel_id):
        youtube.set_active(channel_id, self._db)
        self.refresh()

    def disconnect(self, confirm=True):
        if confirm and QMessageBox.question(
                self, tr("Trennen"), tr("„{name}“ trennen? Der Zugriff wird bei Google widerrufen und alle Kanaldaten in "
                                        "Compago gelöscht. Dein Kanal selbst bleibt unverändert.",
                                        name=self.channel["title"])) != QMessageBox.Yes:
            return
        youtube.disconnect(self.channel_id, self._db)
        self.refresh()

    def open_video(self, video_id):
        if video_id:
            dialog = VideoDialog(self.channel_id, video_id, self._db, self)
            dialog.open_requested.connect(self.open_requested.emit)
            dialog.exec()
            self.fill_videos()

    def prepare_video(self, title=None):
        made = template_store.apply(template_store.all_templates(self._db)["Creator"], self._db)
        pid = made["projects"][0]
        if title:
            project_store.rename_project(pid, title, self._db)
        self.open_requested.emit("project", pid)
        return pid

    def open_item(self, item_id):
        self.show_tab("videos")

    # ------------------------------------------------------------------ background work
    def _run(self, work, done):
        self._job, self._job_done = self._pool.submit(work), done
        self._poll.start()

    def _check_job(self):
        if self._sign_in is not None and self._sign_in.result.get("code") and self.status.text() == SIGNING_IN:
            self._say(tr("Google hat den Zugriff erlaubt – Kanal und Zahlen werden geladen …"))
        if self._job is None or not self._job.done():
            return
        job, done = self._job, self._job_done
        self._job = self._job_done = None
        self._poll.stop()
        error = job.exception()
        done(None if error else job.result(), error)

    def wait_for_job(self, seconds=30):
        """Tests: finish the background job now."""
        if self._job is not None:
            self._job.result(seconds) if not self._job.exception(seconds) else None
            self._check_job()

    def _say(self, text):
        self.setup_status.setText(text)
        self.status.setText(text)

    def hideEvent(self, event):
        if self._sign_in is not None and self._job is None:
            self._sign_in.cancel()
        super().hideEvent(event)
