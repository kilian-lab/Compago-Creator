"""Content-Planer (Phase 55): every post for every platform, from the idea to online.

Two views of the same posts: the board (one column per status) and the schedule (by date:
overdue, today, this week, later, without a date). A post is edited in one dialog that checks the
text against the platform's limits and copies caption + hashtags for posting.
Compago does not post anything itself.
"""

from datetime import date, timedelta

from PySide6.QtCore import QRegularExpression, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen, QRegularExpressionValidator
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialogButtonBox, QFrame, QHBoxLayout, QLineEdit, QMenu, QMessageBox,
                               QPlainTextEdit, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from ...core import best_time, platforms
from ...features.analytics.best_time_card import headline
from ...storage import post_store
from ...ui import theme
from ...ui.glass import GlassFrame
from ...ui.widgets.common import FeaturePage, button, clear_list, label, scroll_list
from ...ui.widgets.forms import DateField, FormDialog, project_combo
from compago.i18n import tr


def _day_text(iso, today=None):
    if not iso:
        return ""
    today = today or date.today()
    d = date.fromisoformat(iso)
    if d == today:
        return tr("Heute")
    if d == today + timedelta(days=1):
        return tr("Morgen")
    if d == today - timedelta(days=1):
        return tr("Gestern")
    return f"{d:%d.%m.}"


class PlatformDot(QWidget):
    """A small dot in the platform's colour."""

    def __init__(self, platform_id, size=9, parent=None):
        super().__init__(parent)
        self.color = QColor(platforms.get(platform_id).color)
        self.setFixedSize(size, size)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(self.color)
        p.drawEllipse(self.rect().adjusted(0, 0, -1, -1))


class PostCard(QFrame):
    """One post: title, platform, format and date. Click = edit, right click = menu."""

    clicked = Signal(int)
    menu_requested = Signal(int)

    def __init__(self, post, show_status=False, parent=None):
        super().__init__(parent)
        self.post_id = post["id"]
        self.setObjectName("itemRow")
        self.setCursor(Qt.PointingHandCursor)
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 9, 12, 9)
        box.setSpacing(3)
        title = label(post["title"], "rowTitle", wrap=True)
        box.addWidget(title)
        meta = QHBoxLayout()
        meta.setSpacing(6)
        meta.addWidget(PlatformDot(post["platform"]), alignment=Qt.AlignVCenter)
        parts = [platforms.get(post["platform"]).name, platforms.FORMAT_NAME.get(post["format"], "")]
        if show_status:
            parts.append(platforms.STATUS_NAME.get(post["status"], ""))
        when = _day_text(post["publish_date"])
        if when:
            parts.append(when + (f" {post['publish_time']}" if post["publish_time"] else ""))
        overdue = (post["publish_date"] and post["publish_date"] < date.today().isoformat()
                   and post["status"] != "published")
        info = label(" · ".join(p for p in parts if p), "rowWarn" if overdue else "rowMeta")
        info.setWordWrap(True)                    # narrow board columns: wrap instead of cutting the date
        meta.addWidget(info, 1)
        box.addLayout(meta)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.post_id)
        elif event.button() == Qt.RightButton:
            self.menu_requested.emit(self.post_id)
        super().mouseReleaseEvent(event)


class StatusColumn(GlassFrame):
    """One stage of the board. v0.68 "Charakter": a lane, not a tub – no surface of its own, only a
    hairline under its name and a faint rule on the right, like the bins of an editing program. The
    posts are the only surfaces on the board."""

    def __init__(self, key, name, parent=None):
        super().__init__(parent=parent)
        self.setObjectName("stageColumn")
        self.key = key
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(10)
        head = QHBoxLayout()
        head.setContentsMargins(2, 0, 0, 0)
        head.addWidget(label(name, "stageTitle"))
        self.count_label = label("0", "stageCount")
        head.addWidget(self.count_label)
        head.addStretch()
        layout.addLayout(head)
        area, self.list = scroll_list()
        layout.addWidget(area, 1)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setPen(QPen(theme.ink(22), 1))
        y = self.layout().itemAt(0).geometry().bottom() + 6
        p.drawLine(0, y, self.width(), y)
        p.end()


class PostDialog(FormDialog):
    """New or existing post. `values()` gives the fields for post_store."""

    def __init__(self, db_path=None, post=None, parent=None):
        super().__init__(tr("Beitrag bearbeiten") if post else tr("Neuer Beitrag"), parent, width=560)
        post = post or {}
        self.title = self.add_row(tr("Titel"), QLineEdit(post.get("title", "")))
        self.title.setPlaceholderText(tr("Worum geht es?"))
        row = QHBoxLayout()
        self.platform = QComboBox()
        for p in platforms.PLATFORMS:
            self.platform.addItem(p.name, p.id)
        self.platform.setCurrentIndex(max(0, self.platform.findData(post.get("platform", "youtube"))))
        self.format = QComboBox()
        for key, name in platforms.FORMATS:
            self.format.addItem(name, key)
        self.format.setCurrentIndex(max(0, self.format.findData(post.get("format", "video"))))
        self.status = QComboBox()
        for key, name in platforms.STATUSES:
            self.status.addItem(name, key)
        self.status.setCurrentIndex(max(0, self.status.findData(post.get("status", "idea"))))
        for w in (self.platform, self.format, self.status):
            row.addWidget(w, 1)
        holder = QWidget()
        holder.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.add_row(tr("Plattform · Format · Status"), holder)
        when = QHBoxLayout()
        when.setContentsMargins(0, 0, 0, 0)
        self.date = DateField(tr("Datum"), post.get("publish_date"))
        self.time = QLineEdit(post.get("publish_time") or "")
        self.time.setPlaceholderText(tr("Uhrzeit, z. B. 18:00"))
        self.time.setFixedWidth(150)
        self._db = db_path
        self.best_button = button(tr("Beste Zeit"), "ghostButton",
                                  tr("Nächster guter Termin – gelernt aus deinen bisherigen Beiträgen"))
        self.best_button.clicked.connect(lambda: self.suggest_time())
        when.addWidget(self.date, 1)
        when.addWidget(self.time)
        when.addWidget(self.best_button)
        holder = QWidget()
        holder.setLayout(when)
        self.add_row(tr("Veröffentlichen am"), holder)
        self.best_label = label("", "rowMeta", wrap=True)
        self.layout_.addWidget(self.best_label)
        self.caption = QPlainTextEdit(post.get("caption", ""))
        self.caption.setPlaceholderText(tr("Beschreibung oder Text des Beitrags"))
        self.caption.setFixedHeight(120)
        self.add_row(tr("Text"), self.caption)
        self.hashtags = self.add_row(tr("Hashtags"), QLineEdit(post.get("hashtags", "")))
        self.hashtags.setPlaceholderText("#creator #setup")
        self.check_label = label("", "rowMeta", wrap=True)
        self.layout_.addWidget(self.check_label)
        self.link = self.add_row(tr("Link (wenn online)"), QLineEdit(post.get("link", "")))
        self.link.setPlaceholderText("https://…")
        views = post.get("views")
        self.views = self.add_row(tr("Aufrufe (wenn online)"), QLineEdit("" if views is None else str(views)))
        self.views.setPlaceholderText(tr("z. B. 12500 – daraus lernt „Beste Zeit“"))
        self.views.setValidator(QRegularExpressionValidator(QRegularExpression(r"[\d. ]{0,15}")))
        self.project = self.add_row(tr("Projekt"), project_combo(db_path, post.get("project_id")))
        copy = button(tr("Text + Hashtags kopieren"), "ghostButton")
        copy.clicked.connect(self.copy_text)
        self.layout_.addWidget(copy, alignment=Qt.AlignLeft)
        self.finish()
        for signal in (self.title.textChanged, self.caption.textChanged, self.hashtags.textChanged):
            signal.connect(self.check)
        self.platform.currentIndexChanged.connect(self.check)
        self.check()

    def check(self):
        tags = post_store.clean_hashtags(self.hashtags.text())
        text = self.caption.toPlainText()
        p = platforms.get(self.platform.currentData())
        problems = platforms.check_text(p.id, self.title.text(), text, tags)
        if problems:
            self.check_label.setObjectName("rowWarn")
            self.check_label.setText(tr("Zu lang für {name}: ", name=p.name) + " · ".join(m for _, m in problems))
        else:
            self.check_label.setObjectName("rowMeta")
            parts = [tr("{n} Zeichen", n=len(text))]
            if p.text_limit:
                parts[0] = tr("{n} von {max} Zeichen", n=len(text), max=p.text_limit)
            if tags:
                parts.append(tr("{n} Hashtags", n=len(tags)))
            self.check_label.setText(" · ".join(parts))
        self.check_label.style().unpolish(self.check_label)
        self.check_label.style().polish(self.check_label)
        save = self.buttons.button(QDialogButtonBox.Save) if hasattr(self, "buttons") else None
        if save is not None:
            save.setEnabled(bool(self.title.text().strip()))

    def suggest_time(self, now=None):
        """Phase 60: fill in the next good date and time for the chosen platform."""
        result = best_time.for_platform(self._db, self.platform.currentData())
        best = result.get("best")
        if not best:
            self.best_label.setText(headline(result))
            return None
        when = best_time.next_time(best, now)
        self.date.set_value(when.date().isoformat())
        self.time.setText(f"{when:%H:%M}")
        self.best_label.setText(headline(result))
        return when

    def copy_text(self):
        tags = " ".join(post_store.clean_hashtags(self.hashtags.text()))
        text = self.caption.toPlainText().rstrip()
        QGuiApplication.clipboard().setText(text + ("\n\n" + tags if tags else ""))

    def values(self):
        time_text = self.time.text().strip()
        if time_text and len(time_text) <= 2 and time_text.isdigit():
            time_text = f"{int(time_text):02d}:00"
        return {"title": self.title.text(), "platform": self.platform.currentData(),
                "format": self.format.currentData(), "status": self.status.currentData(),
                "publish_date": self.date.value(), "publish_time": time_text or None,
                "caption": self.caption.toPlainText(), "hashtags": self.hashtags.text(),
                "link": self.link.text().strip(), "project_id": self.project.currentData(),
                "views": int(digits) if (digits := "".join(c for c in self.views.text() if c.isdigit())) else None}


class PlannerView(FeaturePage):
    def __init__(self, db_path=None, parent=None):
        super().__init__(tr("Content-Planer"), tr("Beiträge für alle Plattformen – von der Idee bis online."), parent)
        self._db = db_path
        self.platform_filter = None

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.view_buttons = QButtonGroup(self)
        self.mode_buttons = {}
        for key, text in (("board", tr("Board")), ("schedule", tr("Zeitplan"))):
            b = button(text, "chip")
            b.setCheckable(True)
            b.setMinimumWidth(b.fontMetrics().horizontalAdvance(text) + 34)
            b.clicked.connect(lambda checked=False, k=key: self.show_mode(k))
            self.view_buttons.addButton(b)
            self.mode_buttons[key] = b
            bar.addWidget(b)
        bar.addSpacing(12)
        self.platform_box = QComboBox()
        self.platform_box.addItem(tr("Alle Plattformen"), None)
        for p in platforms.PLATFORMS:
            self.platform_box.addItem(p.name, p.id)
        self.platform_box.activated.connect(lambda i: self.set_platform(self.platform_box.itemData(i)))
        bar.addWidget(self.platform_box)
        bar.addStretch()
        self.new_button = button(tr("+ Neuer Beitrag"), "", opens_window=True)
        self.new_button.setMinimumWidth(self.new_button.fontMetrics().horizontalAdvance(self.new_button.text()) + 44)
        self.new_button.clicked.connect(lambda: self.edit_post(None))
        bar.addWidget(self.new_button)
        self.body.addLayout(bar)

        # v0.68 "Charakter": the Takt – the same week track as on Home, so the week looks the same
        # wherever it appears
        from ...ui.widgets.charts import TaktTrack
        takt_row = QHBoxLayout()
        takt_row.setSpacing(16)
        self.takt_stamp = label("", "taktStamp")
        self.takt_stamp.setFixedWidth(64)
        takt_row.addWidget(self.takt_stamp, 0, Qt.AlignTop)
        self.takt = TaktTrack(compact=True)
        takt_row.addWidget(self.takt, 1)
        self.body.addLayout(takt_row)

        self.stack = QStackedWidget()
        board = QWidget()
        columns = QHBoxLayout(board)
        columns.setContentsMargins(0, 0, 0, 0)
        columns.setSpacing(10)
        self.columns = {}
        for key, name in platforms.STATUSES:
            col = StatusColumn(key, name)
            columns.addWidget(col, 1)
            self.columns[key] = col
        self.stack.addWidget(board)
        area, self.schedule = scroll_list()
        self.stack.addWidget(area)
        self.body.addWidget(self.stack, 1)
        self.show_mode("board")
        self.refresh()

    # --- data ----------------------------------------------------------------------------
    def posts(self):
        return post_store.list_posts(self._db, platform=self.platform_filter)

    def refresh(self):
        posts = self.posts()
        groups = post_store.by_status(posts)
        for key, col in self.columns.items():
            clear_list(col.list)
            for post in groups[key]:
                col.list.insertWidget(col.list.count() - 1, self._card(post))
            col.count_label.setText(str(len(groups[key])))
        self._fill_schedule(posts)
        stats = post_store.week_stats(self._db)
        self._fill_takt()
        self.info_label.setText(tr("{n} Beiträge · diese Woche {w} geplant", n=len(posts), w=stats["planned"]))

    def _fill_takt(self):
        from datetime import datetime
        from ...core import dates
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        days = post_store.week_track(self._db, today, platform=self.platform_filter)
        now = datetime.now()
        self.takt_stamp.setText(tr("KW {kw}").format(kw=today.isocalendar()[1]))
        self.takt.set_week(days, today.weekday(), now.hour * 60 + now.minute,
                           [f"{dates.WEEKDAYS_SHORT[i]} {(monday + timedelta(days=i)).day:02d}" for i in range(7)])

    def _card(self, post, show_status=False):
        card = PostCard(post, show_status)
        card.clicked.connect(self.edit_post)
        card.menu_requested.connect(self.post_menu)
        return card

    def _fill_schedule(self, posts):
        clear_list(self.schedule)
        today = date.today()
        week_end = (today + timedelta(days=6 - today.weekday())).isoformat()
        sections = [(tr("Überfällig"), []), (tr("Heute"), []), (tr("Diese Woche"), []), (tr("Später"), []),
                    (tr("Ohne Datum"), []), (tr("Veröffentlicht"), [])]
        for post in posts:
            d = post["publish_date"]
            if post["status"] == "published":
                sections[5][1].append(post)
            elif not d:
                sections[4][1].append(post)
            elif d < today.isoformat():
                sections[0][1].append(post)
            elif d == today.isoformat():
                sections[1][1].append(post)
            elif d <= week_end:
                sections[2][1].append(post)
            else:
                sections[3][1].append(post)
        sections[5] = (sections[5][0], list(reversed(sections[5][1]))[:20])     # newest first, a few
        index = 0
        for title, items in sections:
            if not items:
                continue
            self.schedule.insertWidget(index, label(f"{title}  ·  {len(items)}", "sectionLabel"))
            index += 1
            for post in items:
                self.schedule.insertWidget(index, self._card(post, show_status=True))
                index += 1
        if index == 0:
            self.schedule.insertWidget(0, label(tr("Noch keine Beiträge. Mit „+ Neuer Beitrag“ anfangen."), "muted"))

    # --- actions ---------------------------------------------------------------------------
    def show_mode(self, key):
        self.mode_buttons[key].setChecked(True)
        self.stack.setCurrentIndex(0 if key == "board" else 1)

    def set_platform(self, platform_id):
        self.platform_filter = platform_id
        self.platform_box.setCurrentIndex(max(0, self.platform_box.findData(platform_id)))
        self.refresh()

    def open_item(self, item_id):
        """From Home ("Als Nächstes"): open the post's dialog."""
        if post_store.get_post(item_id, self._db):
            self.edit_post(item_id)

    def edit_post(self, post_id):
        post = post_store.get_post(post_id, self._db) if post_id else None
        if post is None and self.platform_filter:
            post = None
        dialog = PostDialog(self._db, post, self)
        if post is None and self.platform_filter:
            dialog.platform.setCurrentIndex(dialog.platform.findData(self.platform_filter))
        if not dialog.exec():
            return None
        values = dialog.values()
        if not values["title"].strip():
            return None
        if post:
            post_store.update_post(post_id, self._db, **values)
        else:
            post_id = post_store.add_post(db_path=self._db, **values)
        self.refresh()
        return post_id

    def post_menu(self, post_id):
        menu = QMenu(self)
        forward = menu.addAction(tr("Weiter →"))
        back = menu.addAction(tr("← Zurück"))
        menu.addSeparator()
        edit = menu.addAction(tr("Bearbeiten …"))
        delete = menu.addAction(tr("Löschen"))
        chosen = menu.exec(self.cursor().pos())
        if chosen is forward:
            post_store.move(post_id, +1, self._db)
        elif chosen is back:
            post_store.move(post_id, -1, self._db)
        elif chosen is edit:
            self.edit_post(post_id)
            return
        elif chosen is delete:
            answer = QMessageBox.question(self, tr("Löschen"), tr("Diesen Beitrag löschen?"))
            if answer != QMessageBox.Yes:
                return
            post_store.delete_post(post_id, self._db)
        else:
            return
        self.refresh()
