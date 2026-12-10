"""Phase 34 Home widgets for the daily work: Jetzt dran, Kurz notiert, Tagesplan,
Wochenbilanz, Weitermachen. All of them show and change real data only.
"""

import math
from datetime import date, datetime, timedelta

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QButtonGroup, QGridLayout, QHBoxLayout, QLineEdit, QSizePolicy, QVBoxLayout, QWidget

from ...core import calendar as cal
from ...core import dates, first_steps, next_up
from ...storage import (activity_store, content_store, event_store, settings_store, task_store,
                        time_store)
from ...storage.entities import LABEL
from .. import theme
from ..widgets.common import Card, button, label
from .overview_cards import ListCard, RowButton
from .workspace_card import day_text, duration_text
from compago.i18n import tr

FOCUS_MINUTES = 25
SKIP_KEY = "next_up_skipped"            # {"day": "YYYY-MM-DD", "ids": [...]} – "Später" for today
BLITZ_KIND_KEY = "blitz_kind"
BLITZ_RECENT_KEY = "blitz_recent"       # [[kind, id, text], …] newest first
BLITZ_KINDS = (("idea", tr("Idee")), ("task", tr("Aufgabe")))      # Phase 55: no notes / inbox any more
BLITZ_RECENT = 4


# ==================================================================== Jetzt dran
class NextUpCard(Card):
    """The one task to do next, with Erledigt / Fokus / Später."""
    open_requested = Signal(str, int)
    create_requested = Signal(str)
    focus_requested = Signal(object, int)          # project id (or None), minutes
    changed = Signal()

    def __init__(self):
        super().__init__(tr("Jetzt dran"))
        self.title_label.setObjectName("sectionLabel")
        self.count_label = label("", "dim")
        self.header.addWidget(self.count_label)
        self.task = None
        self._db = None
        self.task_button = button("", "nextTask", tr("Aufgabe öffnen"))
        self.task_button.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.task_button.clicked.connect(lambda: self.task and self.open_requested.emit("task", self.task["id"]))
        self.body.addWidget(self.task_button)
        self.meta = label("", "muted", wrap=True)
        self.body.addWidget(self.meta)
        self.body.addStretch()
        row = QHBoxLayout()
        row.setSpacing(6)
        self.done_button = button(tr("✓ Erledigt"), "ghostButton", tr("Abhaken"))
        self.done_button.clicked.connect(self.finish)
        self.focus_button = button(tr("Fokus {n} min", n=FOCUS_MINUTES), "ghostButton",
                                   tr("Eine Fokus-Session für diese Aufgabe starten"))
        self.focus_button.clicked.connect(self.focus)
        self.later_button = button(tr("Später"), "ghostButton", tr("Für heute überspringen – die nächste Aufgabe zeigen"))
        self.later_button.clicked.connect(self.later)
        self.add_button = button(tr("+ Aufgabe"), "ghostButton", tr("Neue Aufgabe für heute"))
        self.add_button.clicked.connect(lambda: self.create_requested.emit("task"))
        for b in (self.done_button, self.focus_button, self.later_button, self.add_button):
            row.addWidget(b)
        row.addStretch()
        self.body.addLayout(row)

    def _skipped(self):
        stored = settings_store.get(SKIP_KEY, {}, self._db) or {}
        return set(stored.get("ids", [])) if stored.get("day") == dates.today() else set()

    def load(self, db_path=None):
        self._db = db_path
        tasks = task_store.list_tasks(db_path)
        today = dates.today()
        self.task = next_up.next_task(tasks, today, self._skipped())
        open_today = sum(1 for t in tasks if not t["done"] and t.get("due_date") and t["due_date"] <= today)
        self.count_label.setText(tr("{n} heute fällig", n=open_today) if open_today else "")
        has = self.task is not None
        for b in (self.done_button, self.focus_button, self.later_button):
            b.setVisible(has)
        self.add_button.setVisible(not has)
        if not has:
            self.task_button.setText(tr("Nichts offen."))
            self.task_button.setEnabled(False)
            self.meta.setText(tr("Alles erledigt – oder neue Aufgaben anlegen."))
            return
        t = self.task
        self.task_button.setEnabled(True)
        self.task_button.setText(t["text"])
        self.task_button.setToolTip(t["text"])
        parts = []
        if t.get("project_name"):
            parts.append(t["project_name"])
        if t.get("due_date"):
            parts.append((tr("überfällig seit ") if t["due_date"] < today else tr("fällig ")) + day_text(t["due_date"]))
        if t.get("priority"):
            parts.append(tr("Priorität {level}", level=task_store.PRIORITY_LABEL[t["priority"]].lower()))
        if t.get("stage") == "arbeit":
            parts.append(tr("in Arbeit"))
        self.meta.setText(" · ".join(parts))
        self.meta.setProperty("warn", bool(t.get("due_date") and t["due_date"] < today))

    def finish(self):
        if self.task:
            task_store.set_done(self.task["id"], True, self._db)
            self.changed.emit()

    def focus(self):
        if self.task:
            self.focus_requested.emit(self.task.get("project_id"), FOCUS_MINUTES)

    def later(self):
        if self.task:
            ids = sorted(self._skipped() | {self.task["id"]})
            settings_store.set(SKIP_KEY, {"day": dates.today(), "ids": ids}, self._db)
            self.load(self._db)


# ================================================================== Kurz notiert
class BlitzCard(Card):
    """Write down what comes to mind in between – Enter saves it, you stay where you are."""
    open_requested = Signal(str, int)
    changed = Signal()

    def __init__(self):
        super().__init__(tr("Kurz notiert"))
        self.title_label.setObjectName("sectionLabel")
        self._db = None
        self.field = QLineEdit()
        self.field.setObjectName("blitzField")
        self.field.setPlaceholderText(tr("Was geht dir durch den Kopf? Enter speichert."))
        self.field.returnPressed.connect(self.save)
        self.body.addWidget(self.field)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.kinds = QButtonGroup(self)
        self.kinds.setExclusive(True)
        self.kind_buttons = {}
        for kind, text in BLITZ_KINDS:
            chip = button(text, "chip")
            chip.setCheckable(True)
            chip.setMinimumWidth(max(72, chip.fontMetrics().horizontalAdvance(text) + 28))   # longer words (other languages)
            chip.clicked.connect(lambda checked=False, k=kind: self._remember_kind(k))
            self.kinds.addButton(chip)
            self.kind_buttons[kind] = chip
            row.addWidget(chip)
        row.addStretch()
        self.feedback = label("", "dim")
        row.addWidget(self.feedback)
        self.body.addLayout(row)
        self._recent = QWidget()                    # the last few notes written here, clickable
        self._recent_rows = QVBoxLayout(self._recent)
        self._recent_rows.setContentsMargins(0, 0, 0, 0)
        self._recent_rows.setSpacing(2)
        self.body.addWidget(self._recent)
        self.body.addStretch()

    def kind(self):
        return next(k for k, b in self.kind_buttons.items() if b.isChecked())

    def _remember_kind(self, kind):
        settings_store.set(BLITZ_KIND_KEY, kind, self._db)
        self.field.setFocus()

    def load(self, db_path=None):
        self._db = db_path
        kind = settings_store.get(BLITZ_KIND_KEY, "idea", db_path)
        self.kind_buttons.get(kind, self.kind_buttons["idea"]).setChecked(True)
        self._fill_recent()

    def save(self, text=None):
        """Store the text as the chosen kind. Returns (kind, id) or None."""
        text = (self.field.text() if text is None else text).strip()
        if not text:
            return None
        kind, db = self.kind(), self._db
        if kind == "task":
            item_id = task_store.add_task(text, db, due_date=dates.today())
        else:
            first = text.splitlines()[0]
            title = first if len(first) <= 70 else first[:67].rstrip() + "…"
            item_id = content_store.add_idea(db, title=title, description=text if text != title else "")
        recent = [r for r in settings_store.get(BLITZ_RECENT_KEY, [], db) if isinstance(r, list) and len(r) == 3]
        recent.insert(0, [kind, item_id, text[:120]])
        settings_store.set(BLITZ_RECENT_KEY, recent[:12], db)
        self.field.clear()
        self.feedback.setText(tr("✓ {kind} gespeichert", kind=dict(BLITZ_KINDS)[kind]))
        self._fill_recent()
        self.changed.emit()
        return kind, item_id

    def _exists(self, kind, item_id):
        getter = {"idea": content_store.get_item, "task": task_store.get_task}[kind]
        return getter(item_id, self._db) is not None

    def _fill_recent(self):
        while self._recent_rows.count():
            w = self._recent_rows.takeAt(0).widget()
            if w:
                w.deleteLater()
        shown = 0
        for kind, item_id, text in settings_store.get(BLITZ_RECENT_KEY, [], self._db):
            if shown >= BLITZ_RECENT or kind not in dict(BLITZ_KINDS) or not self._exists(kind, item_id):
                continue
            row = RowButton(text, dict(BLITZ_KINDS)[kind])
            row.clicked.connect(lambda checked=False, k=kind, i=item_id: self.open_requested.emit(k, i))
            self._recent_rows.addWidget(row)
            shown += 1


# ===================================================================== Tagesplan
class Timeline(QWidget):
    """Today from morning to evening: appointments above, tracked time below, a line for now."""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(86)
        self.events, self.work = [], []        # [(start h, end h, title)], [(start h, end h, focus)]
        self.first, self.last = 8, 20

    def set_data(self, events, work):
        self.events, self.work = events, work
        hours = [h for s, e, _ in events + work for h in (s, e)]
        now = _hour(datetime.now())
        self.first = int(min([8, now] + hours))
        self.last = min(24, math.ceil(max([20, now + 0.5] + hours)))
        self.update()

    def _x(self, hour, left, width):
        return left + (hour - self.first) / max(1, self.last - self.first) * width

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        left, width = 2.0, self.width() - 4.0
        top_track, low_track, h = 6.0, 38.0, 22.0
        line = theme.ink(26)
        text = QColor(theme.MUTED_HEX)
        font = p.font()
        font.setPixelSize(theme.font_px(10))
        p.setFont(font)
        for hour in range(self.first, self.last + 1):
            x = self._x(hour, left, width)
            p.setPen(QPen(line, 1))
            p.drawLine(int(x), int(top_track), int(x), int(low_track + h))
            if (hour - self.first) % 2 == 0 and hour < self.last:
                p.setPen(text)
                p.drawText(QRectF(x + 3, low_track + h + 2, 40, 14), Qt.AlignLeft | Qt.AlignTop, f"{hour}")
        for track_top in (top_track, low_track):
            p.fillRect(QRectF(left, track_top, width, h), theme.ink(10))
        accent = QColor(theme.ACCENT)
        for start, end, title in self.events:
            rect = QRectF(self._x(start, left, width), top_track, max(4.0, self._x(end, left, width)
                                                                      - self._x(start, left, width)), h)
            color = QColor(accent)
            color.setAlpha(70)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(rect, 5, 5)
            p.setPen(theme.ink(220))
            p.drawText(rect.adjusted(5, 0, -3, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(title, Qt.ElideRight, int(rect.width() - 8)))
        for start, end, focus in self.work:
            rect = QRectF(self._x(start, left, width), low_track, max(3.0, self._x(end, left, width)
                                                                      - self._x(start, left, width)), h)
            color = theme.with_alpha(theme.ACCENT_HEX, 150 if focus else 85)
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(rect, 5, 5)
        now = _hour(datetime.now())
        if self.first <= now <= self.last:
            x = self._x(now, left, width)
            p.setPen(QPen(theme.with_alpha(theme.BRIGHT_HEX, 230), 1.5))
            p.drawLine(int(x), int(top_track - 4), int(x), int(low_track + h + 2))


def _hour(dt):
    return dt.hour + dt.minute / 60 + dt.second / 3600


def _hm(text):
    hours, minutes = (int(x) for x in text.split(":")[:2])
    return hours + minutes / 60


class DayPlanCard(Card):
    """Appointments and the time you worked today on one line."""
    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Tagesplan"))
        self.title_label.setObjectName("sectionLabel")
        self.count_label = label("", "dim")
        self.header.addWidget(self.count_label)
        go = button("→", "iconButton", tr("Kalender öffnen"))
        go.setFixedSize(24, 24)
        go.clicked.connect(lambda: self.feature_requested.emit("calendar"))
        self.header.addWidget(go)
        self.timeline = Timeline()
        self.body.addWidget(self.timeline)
        legend = QHBoxLayout()
        legend.addWidget(label(tr("oben: Termine   ·   unten: gearbeitet (hell = Fokus)"), "dim"))
        legend.addStretch()
        self.body.addLayout(legend)
        self.next_label = label("", "muted", wrap=True)
        self.body.addWidget(self.next_label)
        self.body.addStretch()

    def load(self, db_path=None):
        today = date.today()
        days = cal.entries(today, today, event_store.list_events(db_path, today.isoformat(), today.isoformat()))
        events, upcoming = [], []
        now = _hour(datetime.now())
        for e in days.get(today, []):
            if e["kind"] != "event" or not e["time"]:
                continue
            start = _hm(e["time"])
            end = _hm(e["end_time"]) if e.get("end_time") else start + 0.5
            events.append((start, max(end, start + 0.25), e["title"]))
            if end >= now:
                upcoming.append(f"{e['time']} {e['title']}")
        midnight = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        work, seconds = [], 0
        for entry in time_store.entries(db_path, since=midnight):
            start = datetime.fromisoformat(entry["started_at"]).astimezone()
            end = start + timedelta(seconds=entry["seconds"])
            work.append((_hour(start), _hour(end) if end.date() == start.date() else 24, bool(entry.get("focus"))))
            seconds += entry["seconds"]
        self.timeline.set_data(events, work)
        self.count_label.setText(tr("{time} erfasst", time=duration_text(seconds)) if seconds >= 60 else "")
        all_day = [e["title"] for e in days.get(today, []) if e["kind"] == "event" and not e["time"]]
        lines = []
        if upcoming:
            lines.append(tr("Als Nächstes: ") + upcoming[0] + (f"  (+{len(upcoming) - 1})" if len(upcoming) > 1 else ""))
        if all_day:
            lines.append(tr("Ganztägig: ") + ", ".join(all_day))
        self.next_label.setText("\n".join(lines) or tr("Heute keine Termine mehr."))


# ================================================================= Wochenbilanz
class Bars(QWidget):
    """Horizontal bars: name, bar, duration."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.setMinimumHeight(40)

    def set_rows(self, rows):
        self.rows = rows
        self.setMinimumHeight(max(40, 22 * len(rows)))
        self.update()

    def paintEvent(self, event):
        if not self.rows:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        font = p.font()
        font.setPixelSize(theme.font_px(12))
        p.setFont(font)
        top = max(s for _, s in self.rows) or 1
        name_w, value_w = min(150, self.width() * 0.35), 78
        bar_w = max(20.0, self.width() - name_w - value_w - 12)
        for i, (name, seconds) in enumerate(self.rows):
            y = i * 22
            p.setPen(theme.ink(200))
            p.drawText(QRectF(0, y, name_w - 6, 20), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(name, Qt.ElideRight, int(name_w - 6)))
            p.setPen(Qt.NoPen)
            p.setBrush(theme.ink(14))
            p.drawRoundedRect(QRectF(name_w, y + 6, bar_w, 8), 4, 4)
            p.setBrush(theme.with_alpha(theme.ACCENT_HEX, 170))
            p.drawRoundedRect(QRectF(name_w, y + 6, max(4.0, bar_w * seconds / top), 8), 4, 4)
            p.setPen(theme.ink(150))
            p.drawText(QRectF(name_w + bar_w + 8, y, value_w, 20), Qt.AlignVCenter | Qt.AlignLeft,
                       duration_text(seconds))


class WeekCard(Card):
    """Where your time went this week."""
    feature_requested = Signal(str)
    max_rows = 5

    def __init__(self):
        super().__init__(tr("Wochenbilanz"))
        self.title_label.setObjectName("sectionLabel")
        self.count_label = label("", "dim")
        self.header.addWidget(self.count_label)
        go = button("→", "iconButton", tr("Zeiterfassung öffnen"))
        go.setFixedSize(24, 24)
        go.clicked.connect(lambda: self.feature_requested.emit("time"))
        self.header.addWidget(go)
        self.bars = Bars()
        self.body.addWidget(self.bars)
        self.empty = label(tr("Diese Woche noch keine Zeit erfasst. Ein Workspace mit „Starten“ erfasst sie "
                           "von selbst."), "dim", wrap=True)
        self.body.addWidget(self.empty)
        self.footer = label("", "muted")
        self.body.addWidget(self.footer)
        self.body.addStretch()

    def load(self, db_path=None):
        since = next_up.week_start()
        summary = next_up.week_summary(time_store.entries(db_path, since=since), task_store.list_tasks(db_path),
                                       since)
        self.summary = summary
        self.bars.set_rows(summary["projects"][:self.max_rows])
        self.bars.setVisible(bool(summary["projects"]))
        self.empty.setVisible(not summary["projects"])
        self.count_label.setText(duration_text(summary["total"]) if summary["total"] >= 60 else "")
        parts = []
        if summary["focus"] >= 60:
            parts.append(tr("Fokus {time}", time=duration_text(summary["focus"])))
        parts.append(tr("1 Aufgabe erledigt") if summary["done"] == 1 else
                     tr("{n} Aufgaben erledigt", n=summary["done"]))
        self.footer.setText("  ·  ".join(parts))


# ================================================================= Weitermachen
class ContinueCard(ListCard):
    """What you worked on last – one click and you are back in it."""

    def __init__(self):
        super().__init__(tr("Weitermachen"))

    def load(self, db_path=None):
        from ...features import ITEM_FEATURE
        items = next_up.continue_items(activity_store.recent(300, db_path=db_path), ITEM_FEATURE,
                                       limit=max(self.max_rows, 5))
        self.set_rows([(f"{LABEL.get(kind, kind)}: {title}", next_up.ago(at), kind, item_id, False)
                       for kind, item_id, title, at in items], tr("Noch nichts bearbeitet."))


# ================================================================ Erste Schritte
class FirstStepsCard(Card):
    """Phase 40: what a new user does first. Ticks itself off from real data; the board
    removes it on "Ausblenden", or at the next start once everything is done."""
    create_requested = Signal(str)
    feature_requested = Signal(str)
    dismiss_requested = Signal()

    # step -> ("create"/"feature", target); steps without one only explain themselves
    ACTIONS = {"language": ("feature", "settings"), "look": ("feature", "appearance"),
               "project": ("create", "project"), "task": ("create", "task"), "focus": ("feature", "focus")}

    def __init__(self):
        super().__init__(tr("Erste Schritte"))
        self.title_label.setObjectName("sectionLabel")
        self.count_label = label("", "dim")
        self.header.addWidget(self.count_label)
        self.intro = label("", "muted", wrap=True)
        self.body.addWidget(self.intro)
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(8)
        self.grid.setVerticalSpacing(4)
        self.body.addLayout(self.grid)
        self.buttons = {}
        for i, (key, _title, _hint) in enumerate(first_steps.STEPS):
            b = button("", "ghostButton")
            b.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            b.clicked.connect(lambda checked=False, k=key: self.run(k))
            self.grid.addWidget(b, i // 2, i % 2)
            self.buttons[key] = b
        self.body.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        self.hide_button = button(tr("Ausblenden"), "ghostButton", tr("Erste Schritte von der Startseite nehmen"))
        self.hide_button.clicked.connect(self.dismiss_requested.emit)
        row.addWidget(self.hide_button)
        self.body.addLayout(row)

    def load(self, db_path=None):
        steps = first_steps.status(db_path)
        done = sum(1 for *_rest, ok in steps if ok)
        self.count_label.setText(f"{done}/{len(steps)}")
        finished = done == len(steps)
        self.intro.setText(tr("Alles eingerichtet. Viel Erfolg!") if finished
                           else tr("Ein paar Dinge, die man am Anfang einmal macht. Sie haken sich selbst ab."))
        self.hide_button.setText(tr("Schließen") if finished else tr("Ausblenden"))
        for key, title, hint, ok in steps:
            b = self.buttons[key]
            b.setText(("✓  " if ok else "○  ") + title)
            b.setToolTip(hint)
            b.setProperty("done", ok)
            b.setEnabled(not ok)

    def run(self, key):
        kind, target = self.ACTIONS.get(key, (None, None))
        if kind == "create":
            self.create_requested.emit(target)
        elif kind == "feature":
            self.feature_requested.emit(target)
        else:                                       # workspace / Kurz notiert: they are right here on Home
            self.intro.setText(self.buttons[key].toolTip())


TYPES = {"next_up": NextUpCard, "blitz": BlitzCard, "dayplan": DayPlanCard, "week": WeekCard,
         "continue": ContinueCard, "start": FirstStepsCard}
