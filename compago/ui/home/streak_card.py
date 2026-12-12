"""Home widget "Serie & Erfolge" (Phase 47): the task streak and the next milestones."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QVBoxLayout

from ...core import achievements
from .. import motion
from ..widgets.common import Card, button, label
from compago.i18n import tr


def days_text(n):
    return tr("1 Tag") if n == 1 else tr("{n} Tage", n=n)


class StreakCard(Card):
    feature_requested = Signal(str)

    def __init__(self):
        super().__init__(tr("Serie & Erfolge"))
        top = QHBoxLayout()
        top.setSpacing(14)
        self.number = label("0", "statValue")
        top.addWidget(self.number, alignment=Qt.AlignTop)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.streak_line = label("", "rowTitle", wrap=True)
        self.today_line = label("", "rowMeta", wrap=True)
        text.addWidget(self.streak_line)
        text.addWidget(self.today_line)
        top.addLayout(text, 1)
        self.body.addLayout(top)
        self.goals = QVBoxLayout()
        self.goals.setSpacing(6)
        self.body.addLayout(self.goals)
        self.body.addStretch()
        row = QHBoxLayout()
        self.count = label("", "rowMeta")
        row.addWidget(self.count)
        row.addStretch()
        more = button(tr("Alle Erfolge"), "ghostButton", tr("Einstellungen → Deine Bilanz"))
        more.clicked.connect(lambda: self.feature_requested.emit("settings"))
        row.addWidget(more)
        self.body.addLayout(row)
        self.goal_rows = []

    def load(self, db_path=None):
        values = achievements.facts(db_path)
        reached = achievements.reached(db_path)
        current = values["current_streak"]
        motion.count_to(self.number, str(current))
        self.streak_line.setText(tr("{days} in Folge mit erledigter Aufgabe", days=days_text(current)))
        if values["done_today"]:
            self.today_line.setText(tr("Heute geschafft. Längste Serie: {days}", days=days_text(values["streak"])))
        elif current:
            self.today_line.setText(tr("Heute noch eine Aufgabe erledigen, dann geht die Serie weiter."))
        else:
            self.today_line.setText(tr("Erledige heute eine Aufgabe, um eine Serie zu starten."))
        while self.goals.count():
            item = self.goals.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.goal_rows = achievements.next_goals(values, reached, limit=2)
        for goal in self.goal_rows:
            line = label(f"{goal['title']}  ·  {min(goal['value'], goal['n'])}/{goal['n']}", "rowMeta")
            bar = QProgressBar()
            bar.setTextVisible(False)
            bar.setFixedHeight(6)
            bar.setRange(0, goal["n"])
            bar.setValue(min(goal["value"], goal["n"]))
            self.goals.addWidget(line)
            self.goals.addWidget(bar)
        total = sum(len(v) for v in achievements.LEVELS.values())
        self.count.setText(tr("{n} von {total} Erfolgen", n=len(reached), total=total))
