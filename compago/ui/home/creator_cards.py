"""Creator widgets for Home (Phase 55): this week's posts, what comes next, growth per platform.

All numbers come from the Content-Planer and Analytics; a platform without entered numbers
simply does not appear.
"""

from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QVBoxLayout

from ...core import platforms
from ...storage import post_store, stats_store
from .. import motion
from ..widgets.common import Card, button, label
from .extra_cards import _Linked
from compago.i18n import tr


def _number(value):
    return "–" if value is None else f"{value:,}".replace(",", ".")


def _day(iso, today):
    d = date.fromisoformat(iso)
    if d == today:
        return tr("Heute")
    if (d - today).days == 1:
        return tr("Morgen")
    return f"{d:%d.%m.}"


class CreatorWeekCard(Card):
    """Four numbers: published and planned this week, ideas waiting, overdue."""

    feature_requested = Signal(str)
    PARTS = (("published", tr("Veröffentlicht")), ("planned", tr("Geplant")), ("ideas", tr("Ideen")),
             ("overdue", tr("Überfällig")))

    def __init__(self):
        super().__init__(tr("Diese Woche"))
        go = button("→", "iconButton", tr("Content-Planer öffnen"))
        go.setFixedSize(24, 24)
        go.clicked.connect(lambda: self.feature_requested.emit("planner"))
        self.header.addWidget(go)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        self.values = {}
        for i, (key, text) in enumerate(self.PARTS):
            box = QVBoxLayout()
            box.setSpacing(0)
            value = label("0", "bigName")
            box.addWidget(value)
            box.addWidget(label(text, "rowMeta"))
            grid.addLayout(box, 0, i)
            self.values[key] = value
        self.body.addLayout(grid)
        self.hint = label("", "dim", wrap=True)
        self.body.addWidget(self.hint)
        self.body.addStretch()

    def load(self, db_path=None):
        stats = post_store.week_stats(db_path)
        for key, value in self.values.items():
            motion.count_to(value, str(stats[key]))
            value.setProperty("warn", key == "overdue" and stats[key] > 0)
            value.style().unpolish(value)
            value.style().polish(value)
        if not post_store.list_posts(db_path):
            self.hint.setText(tr("Noch keine Beiträge. Plane den ersten im Content-Planer."))
        elif stats["planned"] == 0:
            self.hint.setText(tr("Für diese Woche ist nichts geplant."))
        else:
            self.hint.setText("")


class UpcomingPostsCard(_Linked):
    TITLE, FEATURE, EMPTY = tr("Als Nächstes"), "planner", tr("In den nächsten 7 Tagen ist nichts geplant.")
    timeline = True

    def collect(self, db):
        today = date.today()
        posts = post_store.upcoming(db, days=7, today=today)
        rows = []
        for p in posts:
            overdue = p["publish_date"] < today.isoformat()
            meta = " · ".join(x for x in (platforms.get(p["platform"]).name,
                                           tr("überfällig") if overdue else _day(p["publish_date"], today),
                                           p.get("publish_time") or "") if x)
            rows.append((p["title"], meta, "post", p["id"], overdue))
        return rows, f"{len(rows)}" if rows else ""


class GrowthCard(_Linked):
    TITLE, FEATURE = tr("Wachstum"), "analytics"
    EMPTY = tr("Noch keine Zahlen. Trag sie unter Analytics ein oder verbinde YouTube.")

    def collect(self, db):
        rows = []
        for pid in stats_store.platforms_with_numbers(db):
            summary = stats_store.summary(pid, db, days=30)
            followers, change = summary["followers"]
            if followers is None:
                views = summary["views"][0]
                if views is None:
                    continue
                meta = tr("{n} Aufrufe").format(n=_number(views))
            else:
                meta = tr("{n} Follower").format(n=_number(followers))
                if change:
                    meta += f" · {'+' if change > 0 else '−'}{_number(abs(change))} " + tr("in 30 Tagen")
            rows.append((platforms.get(pid).name, meta, None, None, bool(change and change < 0)))
        return rows, ""


TYPES = {"creator_week": CreatorWeekCard, "upcoming_posts": UpcomingPostsCard, "growth": GrowthCard}
