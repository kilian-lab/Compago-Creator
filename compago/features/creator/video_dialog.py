"""One video: thumbnail, text, status, numbers; its own graph, retention and a comparison."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date

from PySide6.QtCore import QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QTextBrowser

from ...integrations import youtube
from ...storage import youtube_store as store
from ...ui.widgets.common import button, label
from ...ui.widgets.forms import FormDialog, project_combo
from ...ui.widgets.thumbs import load_pixmap
from ...ui.widgets.chart import Chart
from ...i18n import tr


class VideoDialog(FormDialog):
    open_requested = Signal(str, int)

    def __init__(self, channel_id, video_id, db_path=None, parent=None):
        super().__init__(tr("Video"), parent, width=820)
        self._db, self.channel_id, self.video_id = db_path, channel_id, video_id
        self._pool, self._job = ThreadPoolExecutor(max_workers=1), None
        v = store.video(video_id, db_path)
        top = QHBoxLayout()
        thumb = label("")
        pix = load_pixmap(v["thumb_path"], 240, 135) if v["thumb_path"] else None
        if pix:
            thumb.setPixmap(pix)
        top.addWidget(thumb)
        text = QTextBrowser()
        text.setObjectName("notePreview")
        text.setMaximumHeight(150)
        text.setPlainText(f"{v['title']}\n\n{v['description'] or ''}")
        top.addWidget(text, 1)
        self.layout_.addLayout(top)
        published = f"{date.fromisoformat(v['published_at'][:10]):%d.%m.%Y}" if v["published_at"] else "–"
        self.add_row("", label(tr("Veröffentlicht {when} · {privacy} · {views} Aufrufe · {likes} Likes · {comments} Kommentare",
                                  when=published, privacy=v["privacy"] or "–", views=f"{v['views'] or 0:,}".replace(",", "."),
                                  likes=f"{v['likes'] or 0:,}".replace(",", "."),
                                  comments=f"{v['comments'] or 0:,}".replace(",", ".")), "rowMeta"))
        line = QHBoxLayout()
        self.category = QLineEdit(v["category"])
        self.category.setPlaceholderText(tr("Kategorie (deine eigene)"))
        self.category.editingFinished.connect(lambda: store.set_video(video_id, db_path, category=self.category.text()))
        self.project = project_combo(db_path, v["project_id"])
        self.project.activated.connect(lambda _: store.set_video(video_id, db_path, project_id=self.project.currentData()))
        go = button(tr("Projekt öffnen"), "ghostButton")
        go.clicked.connect(lambda: self.project.currentData() and (self.open_requested.emit("project", self.project.currentData()),
                                                                   self.accept()))
        web = button(tr("Auf YouTube ansehen"), "ghostButton")
        web.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(f"https://www.youtube.com/watch?v={video_id}")))
        for w in (self.category, self.project, go, web):
            line.addWidget(w)
        self.layout_.addLayout(line)
        tools = QHBoxLayout()
        self.compare = QComboBox()
        self.compare.addItem(tr("Mit keinem anderen Video vergleichen"), None)
        for other in store.videos(channel_id, db_path):
            if other["id"] != video_id:
                self.compare.addItem(tr("Vergleichen mit: {title}", title=other["title"]), other["id"])
        self.compare.currentIndexChanged.connect(lambda _: self.fill())
        self.load_button = button(tr("Zahlen laden"), "ghostButton", tr("Tageszahlen und Zuschauerbindung bei Google abfragen"))
        self.load_button.clicked.connect(lambda: self.load())
        tools.addWidget(self.compare, 1)
        tools.addWidget(self.load_button)
        self.layout_.addLayout(tools)
        self.status = label("", "rowMeta")
        self.add_row("", self.status)
        self.chart_days, self.chart_retention = Chart(), Chart()
        self.add_row(tr("AUFRUFE PRO TAG"), self.chart_days)
        self.add_row(tr("ZUSCHAUERBINDUNG (ANTEIL, DER AN DIESER STELLE NOCH SCHAUT)"), self.chart_retention)
        self._timer = QTimer(self)
        self._timer.setInterval(200)
        self._timer.timeout.connect(self._check)
        self.fill()

    def _days(self, video_id):
        return [(r["day"], r["views"]) for r in store.days(self.channel_id, "2000-01-01", "2999-12-31", self._db, video_id)
                if r["views"] is not None]

    def fill(self):
        own = self._days(self.video_id)
        data, names = [own], [tr("Dieses Video")]
        other = self.compare.currentData()
        if other:                                    # day 1, 2, 3 … after publishing, so both start together
            data = [[(i + 1, v) for i, (_, v) in enumerate(own)], [(i + 1, v) for i, (_, v) in enumerate(self._days(other))]]
            names.append(tr("Anderes Video"))
        self.chart_days.set_data([d for d in data if d], names)
        points = store.retention(self.video_id, self._db)
        self.chart_retention.set_data([[(f"{round(p * 100)} %", round(r * 100, 1)) for p, r in points]] if points else [],
                                      [tr("Prozent")])
        if not own:
            self.status.setText(tr("Für dieses Video sind noch keine Tageszahlen geladen: „Zahlen laden“."))

    def load(self):
        ids = [self.video_id] + ([self.compare.currentData()] if self.compare.currentData() else [])
        self.load_button.setEnabled(False)
        self.status.setText(tr("Wird geladen …"))
        self._job = self._pool.submit(lambda: [youtube.sync_video(self.channel_id, i, self._db) for i in ids])
        self._timer.start()

    def _check(self):
        if self._job is None or not self._job.done():
            return
        error, self._job = self._job.exception(), None
        self._timer.stop()
        self.load_button.setEnabled(True)
        self.status.setText(str(error) if error else tr("Geladen."))
        self.fill()

    def wait_for_job(self, seconds=30):
        if self._job is not None:
            self._job.exception(seconds)
            self._check()
