"""Feature registry: the list of features Compago has besides Home.

Deliberately simple (no plugin framework): one `Feature` entry per feature.
The rail shows one icon per entry, the command bar finds them by title/keywords,
and the app shell creates each page with `factory(db_path)`.

Add a feature in 3 steps:
  1. create compago/features/<name>/ with a view (a QWidget, ideally a FeaturePage)
  2. add a draw function for its rail icon below (or reuse one)
  3. append a Feature(...) to FEATURES
"""

from dataclasses import dataclass, field
from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPainter, QPen, QPolygonF
from compago.i18n import tr


@dataclass(frozen=True)
class Feature:
    id: str                       # stable key, e.g. "youtube_pipeline"
    title: str                    # shown as tooltip, page title and in the command bar
    keywords: tuple = ()          # extra words the command bar understands
    draw_icon: Callable = None    # draw_icon(painter, size, color) for the rail
    factory: Callable = field(default=None, compare=False)   # factory(db_path) -> QWidget
    rail: bool = True             # False: no rail icon (Einstellungen opens from the name icon)
    pillar: str = ""              # Phase 55: "create", "manage" or "grow" (groups in the rail)


# --- rail icons (drawn, no image files) -------------------------------------------
def draw_play(p: QPainter, s, color):
    """Rounded rectangle with a play triangle cut out (video)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(s * 0.04, s * 0.18, s * 0.92, s * 0.64), s * 0.16, s * 0.16)
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.drawPolygon(QPolygonF([QPointF(s * 0.42, s * 0.36), QPointF(s * 0.66, s * 0.5),
                             QPointF(s * 0.42, s * 0.64)]))
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


def draw_check(p: QPainter, s, color):
    """Rounded square outline with a check mark (tasks)."""
    pen = QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(s * 0.1, s * 0.1, s * 0.8, s * 0.8), s * 0.18, s * 0.18)
    p.drawPolyline(QPolygonF([QPointF(s * 0.3, s * 0.52), QPointF(s * 0.45, s * 0.66),
                              QPointF(s * 0.71, s * 0.36)]))


def draw_bolt(p: QPainter, s, color):
    """Lightning bolt (quick start)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(s * 0.58, s * 0.04), QPointF(s * 0.18, s * 0.56),
                             QPointF(s * 0.46, s * 0.56), QPointF(s * 0.38, s * 0.96),
                             QPointF(s * 0.82, s * 0.42), QPointF(s * 0.54, s * 0.42)]))


def draw_folder(p: QPainter, s, color):
    """Folder with a tab (projects)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(s * 0.06, s * 0.18, s * 0.4, s * 0.2), s * 0.06, s * 0.06)
    p.drawRoundedRect(QRectF(s * 0.06, s * 0.28, s * 0.88, s * 0.56), s * 0.1, s * 0.1)


def draw_lines(p: QPainter, s, color):
    """Three bullet lines (lists)."""
    p.setPen(QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap))
    for y in (0.26, 0.5, 0.74):
        p.drawPoint(QPointF(s * 0.14, s * y))
        p.drawLine(QPointF(s * 0.34, s * y), QPointF(s * 0.88, s * y))


def draw_note(p: QPainter, s, color):
    """A page with a folded corner and two text lines (notes)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(s * 0.16, s * 0.06), QPointF(s * 0.62, s * 0.06),
                             QPointF(s * 0.86, s * 0.3), QPointF(s * 0.86, s * 0.94),
                             QPointF(s * 0.16, s * 0.94)]))
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.setPen(QPen(color, s * 0.07, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.3, s * 0.56), QPointF(s * 0.72, s * 0.56))
    p.drawLine(QPointF(s * 0.3, s * 0.74), QPointF(s * 0.6, s * 0.74))
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


def draw_graph(p: QPainter, s, color):
    """Three connected dots (graph)."""
    p.setPen(QPen(color, s * 0.07))
    pts = [QPointF(s * 0.22, s * 0.3), QPointF(s * 0.78, s * 0.22), QPointF(s * 0.5, s * 0.8)]
    for i in range(3):
        p.drawLine(pts[i], pts[(i + 1) % 3])
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    for pt, r in zip(pts, (0.14, 0.11, 0.16)):
        p.drawEllipse(pt, s * r, s * r)


def draw_tray(p: QPainter, s, color):
    """An in-tray with an arrow dropping in (inbox)."""
    pen = QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(s * 0.08, s * 0.56), QPointF(s * 0.32, s * 0.56),
                              QPointF(s * 0.4, s * 0.7), QPointF(s * 0.6, s * 0.7),
                              QPointF(s * 0.68, s * 0.56), QPointF(s * 0.92, s * 0.56)]))
    p.drawRoundedRect(QRectF(s * 0.08, s * 0.4, s * 0.84, s * 0.5), s * 0.1, s * 0.1)
    p.drawLine(QPointF(s * 0.5, s * 0.06), QPointF(s * 0.5, s * 0.4))
    p.drawPolyline(QPolygonF([QPointF(s * 0.38, s * 0.28), QPointF(s * 0.5, s * 0.4),
                              QPointF(s * 0.62, s * 0.28)]))


def draw_calendar(p: QPainter, s, color):
    """A calendar sheet with two rings and a grid of days."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(s * 0.1, s * 0.18, s * 0.8, s * 0.72), s * 0.12, s * 0.12)
    p.drawLine(QPointF(s * 0.1, s * 0.4), QPointF(s * 0.9, s * 0.4))
    p.drawLine(QPointF(s * 0.32, s * 0.08), QPointF(s * 0.32, s * 0.26))
    p.drawLine(QPointF(s * 0.68, s * 0.08), QPointF(s * 0.68, s * 0.26))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    for x in (0.3, 0.5, 0.7):
        for y in (0.56, 0.74):
            p.drawEllipse(QPointF(s * x, s * y), s * 0.05, s * 0.05)


def draw_bell(p: QPainter, s, color):
    """A bell (notifications)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(s * 0.5, s * 0.12), QPointF(s * 0.72, s * 0.24),
                             QPointF(s * 0.76, s * 0.62), QPointF(s * 0.9, s * 0.76),
                             QPointF(s * 0.1, s * 0.76), QPointF(s * 0.24, s * 0.62),
                             QPointF(s * 0.28, s * 0.24)]))
    p.drawEllipse(QPointF(s * 0.5, s * 0.86), s * 0.1, s * 0.08)


def draw_sun(p: QPainter, s, color):
    """A rising sun over a horizon (daily briefing)."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.08, s * 0.74), QPointF(s * 0.92, s * 0.74))
    for x1, y1, x2, y2 in ((0.5, 0.14, 0.5, 0.26), (0.18, 0.3, 0.26, 0.38), (0.82, 0.3, 0.74, 0.38)):
        p.drawLine(QPointF(s * x1, s * y1), QPointF(s * x2, s * y2))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPie(QRectF(s * 0.26, s * 0.42, s * 0.48, s * 0.48), 0, 180 * 16)


def draw_target(p: QPainter, s, color):
    """Concentric rings with a dot (focus)."""
    p.setPen(QPen(color, s * 0.08))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.4, s * 0.4)
    p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.22, s * 0.22)
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.08, s * 0.08)


def draw_pulse(p: QPainter, s, color):
    """A heartbeat line in a rounded frame (system monitor)."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(s * 0.06, s * 0.14, s * 0.88, s * 0.72), s * 0.14, s * 0.14)
    p.drawPolyline(QPolygonF([QPointF(s * 0.16, s * 0.52), QPointF(s * 0.34, s * 0.52),
                              QPointF(s * 0.44, s * 0.3), QPointF(s * 0.56, s * 0.72),
                              QPointF(s * 0.66, s * 0.5), QPointF(s * 0.84, s * 0.5)]))


def draw_drawer(p: QPainter, s, color):
    """A stack of two documents (files)."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(s * 0.3, s * 0.08, s * 0.56, s * 0.66), s * 0.08, s * 0.08)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(s * 0.14, s * 0.26, s * 0.56, s * 0.66), s * 0.08, s * 0.08)


def draw_flow(p: QPainter, s, color):
    """Two boxes joined by an arrow (workflows)."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(s * 0.06, s * 0.1, s * 0.36, s * 0.3), s * 0.06, s * 0.06)
    p.drawRoundedRect(QRectF(s * 0.58, s * 0.6, s * 0.36, s * 0.3), s * 0.06, s * 0.06)
    p.drawPolyline(QPolygonF([QPointF(s * 0.24, s * 0.4), QPointF(s * 0.24, s * 0.75),
                              QPointF(s * 0.56, s * 0.75)]))
    p.drawPolyline(QPolygonF([QPointF(s * 0.47, s * 0.66), QPointF(s * 0.56, s * 0.75),
                              QPointF(s * 0.47, s * 0.84)]))


def draw_bars(p: QPainter, s, color):
    """Three bars of a chart (data center)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    for x, top in ((0.12, 0.5), (0.4, 0.22), (0.68, 0.38)):
        p.drawRoundedRect(QRectF(s * x, s * top, s * 0.2, s * (0.9 - top)), s * 0.05, s * 0.05)


def draw_flag(p: QPainter, s, color):
    """A flag on a pole (goals)."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.22, s * 0.08), QPointF(s * 0.22, s * 0.94))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(s * 0.26, s * 0.1), QPointF(s * 0.86, s * 0.24),
                             QPointF(s * 0.26, s * 0.5)]))


def draw_stopwatch(p: QPainter, s, color):
    """A stopwatch (time tracker)."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(s * 0.5, s * 0.56), s * 0.36, s * 0.36)
    p.drawLine(QPointF(s * 0.42, s * 0.08), QPointF(s * 0.58, s * 0.08))
    p.drawLine(QPointF(s * 0.5, s * 0.56), QPointF(s * 0.5, s * 0.34))
    p.drawLine(QPointF(s * 0.5, s * 0.56), QPointF(s * 0.66, s * 0.64))


def draw_scales(p: QPainter, s, color):
    """A balance (decisions)."""
    p.setPen(QPen(color, s * 0.08, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.5, s * 0.1), QPointF(s * 0.5, s * 0.88))
    p.drawLine(QPointF(s * 0.14, s * 0.24), QPointF(s * 0.86, s * 0.24))
    p.drawLine(QPointF(s * 0.3, s * 0.88), QPointF(s * 0.7, s * 0.88))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    for x in (0.2, 0.8):
        p.drawPie(QRectF(s * (x - 0.16), s * 0.3, s * 0.32, s * 0.3), 180 * 16, 180 * 16)


def draw_lens(p: QPainter, s, color):
    """A magnifying glass (research)."""
    p.setPen(QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(s * 0.42, s * 0.42), s * 0.27, s * 0.27)
    p.drawLine(QPointF(s * 0.62, s * 0.62), QPointF(s * 0.88, s * 0.88))


def draw_person(p: QPainter, s, color):
    """Head and shoulders (contacts)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(QPointF(s * 0.5, s * 0.32), s * 0.18, s * 0.18)
    p.drawPie(QRectF(s * 0.16, s * 0.56, s * 0.68, s * 0.7), 0, 180 * 16)


def draw_palette(p: QPainter, s, color):
    """A painter's palette (appearance)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(QRectF(s * 0.08, s * 0.14, s * 0.84, s * 0.72))
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    for x, y in ((0.32, 0.34), (0.54, 0.28), (0.72, 0.44), (0.3, 0.58)):
        p.drawEllipse(QPointF(s * x, s * y), s * 0.07, s * 0.07)
    p.drawEllipse(QPointF(s * 0.6, s * 0.7), s * 0.1, s * 0.1)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


def draw_shield(p: QPainter, s, color):
    """A shield with a check mark cut out (backups)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawPolygon(QPolygonF([QPointF(s * 0.5, s * 0.04), QPointF(s * 0.88, s * 0.18),
                             QPointF(s * 0.84, s * 0.56), QPointF(s * 0.5, s * 0.96),
                             QPointF(s * 0.16, s * 0.56), QPointF(s * 0.12, s * 0.18)]))
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.setPen(QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(s * 0.33, s * 0.5), QPointF(s * 0.46, s * 0.63),
                              QPointF(s * 0.68, s * 0.38)]))
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


def draw_bulb(p: QPainter, s, color):
    """A light bulb (ideas)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawEllipse(QRectF(s * 0.2, s * 0.04, s * 0.6, s * 0.6))
    p.drawRoundedRect(QRectF(s * 0.36, s * 0.56, s * 0.28, s * 0.2), s * 0.04, s * 0.04)
    p.drawRoundedRect(QRectF(s * 0.38, s * 0.82, s * 0.24, s * 0.1), s * 0.05, s * 0.05)


def draw_clock_back(p: QPainter, s, color):
    """A clock with an arrow going back (history)."""
    p.setPen(QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72), 200 * 16, -320 * 16)
    p.drawPolyline(QPolygonF([QPointF(s * 0.06, s * 0.5), QPointF(s * 0.16, s * 0.66), QPointF(s * 0.3, s * 0.54)]))
    p.drawPolyline(QPolygonF([QPointF(s * 0.5, s * 0.3), QPointF(s * 0.5, s * 0.52), QPointF(s * 0.64, s * 0.6)]))


# --- factories (imports inside, so the registry loads fast and without cycles) -----

def _tasks(db_path):
    from .tasks.view import TasksView
    return TasksView(db_path)


def _projects(db_path):
    from .projects.view import ProjectsView
    return ProjectsView(db_path)




def _calendar(db_path):
    from .calendar.view import CalendarView
    return CalendarView(db_path)


def _notifications(db_path):
    from .notifications.view import NotificationsView
    return NotificationsView(db_path)



def _focus(db_path):
    from .focus.view import FocusView
    return FocusView(db_path)


def _system(db_path):
    from .system_monitor.view import SystemView
    return SystemView(db_path)


def _files(db_path):
    from .files.view import FilesView
    return FilesView(db_path)





def _time(db_path):
    from .time_tracker.view import TimeView
    return TimeView(db_path)





def _appearance(db_path):
    from .appearance.view import AppearanceView
    return AppearanceView(db_path)




def _backup(db_path):
    from .backup.view import BackupView
    return BackupView(db_path)


def _ideas(db_path):
    from .ideas.view import IdeasView
    return IdeasView(db_path)


def _history(db_path):
    from .history.view import HistoryView
    return HistoryView(db_path)


def _settings(db_path):
    from .settings.view import SettingsView
    return SettingsView(db_path)


def draw_gear(p: QPainter, s, color):
    """A cog wheel with 8 teeth and a hole (settings)."""
    import math
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    points = []
    for i in range(8):
        centre = math.tau * i / 8
        for angle, r in ((centre - 0.30, 0.33), (centre - 0.17, 0.47), (centre + 0.17, 0.47), (centre + 0.30, 0.33)):
            points.append(QPointF(s / 2 + s * r * math.cos(angle), s / 2 + s * r * math.sin(angle)))
    p.drawPolygon(QPolygonF(points))
    p.setCompositionMode(QPainter.CompositionMode_Clear)
    p.drawEllipse(QPointF(s / 2, s / 2), s * 0.14, s * 0.14)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)


def _quickstart(db_path):
    from .quickstart.view import QuickStartView
    return QuickStartView(db_path)


def draw_board(p: QPainter, s, color):
    """Three columns of cards (Content-Planer)."""
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    for x, heights in ((0.08, (0.3, 0.22)), (0.39, (0.22, 0.3, 0.14)), (0.7, (0.38,))):
        y = 0.1
        for h in heights:
            p.drawRoundedRect(QRectF(s * x, s * y, s * 0.22, s * h), s * 0.06, s * 0.06)
            y += h + 0.08


def draw_trend(p: QPainter, s, color):
    """A rising line with an arrow tip (Analytics)."""
    p.setPen(QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPolyline(QPolygonF([QPointF(s * 0.1, s * 0.78), QPointF(s * 0.38, s * 0.5), QPointF(s * 0.56, s * 0.64),
                              QPointF(s * 0.88, s * 0.26)]))
    p.drawPolyline(QPolygonF([QPointF(s * 0.66, s * 0.24), QPointF(s * 0.88, s * 0.26), QPointF(s * 0.88, s * 0.48)]))


def _analytics(db_path):
    from .analytics.view import AnalyticsView
    return AnalyticsView(db_path)


def draw_plug(p: QPainter, s, color):
    """A plug with two pins and a cable (Integrationen)."""
    p.setPen(QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(QPointF(s * 0.38, s * 0.08), QPointF(s * 0.38, s * 0.28))
    p.drawLine(QPointF(s * 0.62, s * 0.08), QPointF(s * 0.62, s * 0.28))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(s * 0.22, s * 0.28, s * 0.56, s * 0.34), s * 0.1, s * 0.1)
    p.setPen(QPen(color, s * 0.09, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.5, s * 0.62), QPointF(s * 0.5, s * 0.92))


def _integrations(db_path):
    from .integrations.view import IntegrationsView
    return IntegrationsView(db_path)


def _youtube(db_path):
    from .creator.view import CreatorView
    return CreatorView(db_path)


def draw_wand(p: QPainter, s, color):
    """A wand with a four-point spark (Werkzeuge)."""
    p.setPen(QPen(color, s * 0.1, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(s * 0.14, s * 0.88), QPointF(s * 0.58, s * 0.44))
    p.setPen(Qt.NoPen)
    p.setBrush(color)
    cx, cy, r, k = s * 0.74, s * 0.26, s * 0.2, s * 0.05
    p.drawPolygon(QPolygonF([QPointF(cx, cy - r), QPointF(cx + k, cy - k), QPointF(cx + r, cy), QPointF(cx + k, cy + k),
                             QPointF(cx, cy + r), QPointF(cx - k, cy + k), QPointF(cx - r, cy), QPointF(cx - k, cy - k)]))


def _tools(db_path):
    from .writing.view import ToolsView
    return ToolsView(db_path)


def _planner(db_path):
    from .planner.view import PlannerView
    return PlannerView(db_path)


FEATURES = [
    # --- Erstellen (create) ---
    Feature("ideas", tr("Ideen"), ("ideen", "idee", "ideas", "einfall"), draw_bulb, _ideas, pillar="create"),
    Feature("planner", tr("Content-Planer"), ("planer", "planner", "content", "beiträge", "posts", "posten",
                                             "youtube", "tiktok", "instagram", "zeitplan", "redaktionsplan"),
            draw_board, _planner, pillar="create"),
    Feature("files", tr("Mediathek"), ("mediathek", "media", "medien", "dateien", "files", "ordner", "explorer", "sammlung"),
            draw_drawer, _files, pillar="create"),
    Feature("tools", tr("Werkzeuge"), ("werkzeuge", "tools", "ki", "ai", "titel", "beschreibung", "hashtags",
                                       "kapitel", "zeichen", "caption", "text-check"), draw_wand, _tools, pillar="create"),
    # --- Verwalten (manage) ---
    Feature("projects", tr("Projekte"), ("projekte", "projects", "projekt"), draw_folder, _projects, pillar="manage"),
    Feature("tasks", tr("Aufgaben"), ("aufgaben", "todo", "to-do", "tasks"), draw_check, _tasks, pillar="manage"),
    Feature("calendar", tr("Kalender"), ("kalender", "calendar", "termine", "termin", "woche"),
            draw_calendar, _calendar, pillar="manage"),
    Feature("focus", tr("Fokus"), ("fokus", "focus", "konzentration", "timer", "pomodoro"),
            draw_target, _focus, pillar="manage"),
    # --- Wachsen (grow) ---
    Feature("analytics", tr("Analytics"), ("analytics", "statistik", "zahlen", "follower", "aufrufe", "views",
                                          "wachstum", "reichweite"), draw_trend, _analytics, pillar="grow"),
    Feature("integrations", tr("Integrationen"), ("integrationen", "integrations", "verbinden", "konten", "kanäle",
                                                  "profile", "accounts", "plattformen"),
            draw_plug, _integrations, pillar="grow"),
    # --- no rail icon: from Home, the command bar (Ctrl+K) or Einstellungen ---
    Feature("youtube", tr("YouTube-Studio"), ("youtube", "studio", "kanal", "abonnenten", "creator studio"),
            draw_play, _youtube, rail=False),
    Feature("time", tr("Zeit"), ("zeit", "time", "timer", "stunden", "zeiterfassung"), draw_stopwatch, _time, rail=False),
    Feature("notifications", tr("Mitteilungen"), ("mitteilungen", "benachrichtigungen", "erinnerungen",
                                               "notifications"), draw_bell, _notifications, rail=False),
    Feature("system", tr("System"), ("system", "pc", "cpu", "gpu", "ram", "prozesse", "monitor",
                                 "leistung"), draw_pulse, _system, rail=False),
    Feature("quickstart", tr("Schnellstart"), ("schnellstart", "programme", "launcher"),
            draw_bolt, _quickstart, rail=False),
    Feature("appearance", tr("Darstellung"), ("darstellung", "design", "theme", "farbe", "aussehen", "appearance"),
            draw_palette, _appearance, rail=False),
    Feature("history", tr("Verlauf"), ("verlauf", "history", "zeitmaschine", "versionen", "aktivität"),
            draw_clock_back, _history, rail=False),
    Feature("backup", tr("Sicherung"), ("sicherung", "backup", "wiederherstellen", "restore", "datenbank"),
            draw_shield, _backup, rail=False),
    Feature("settings", tr("Einstellungen"), ("einstellungen", "settings", "optionen", "profil", "passwort",
                                          "konto", "bilanz", "statistik", "autostart"),
            draw_gear, _settings, rail=False),
]
# Phase 55 (developer, 06.12.2026): Compago is for creators and social media; three pillars
PILLARS = {"create": tr("Erstellen"), "manage": tr("Verwalten"), "grow": tr("Wachsen")}


def rail_features():
    """The features with a rail icon."""
    return [f for f in FEATURES if f.rail]


def command_features():
    """The features the command bar and the start-page choice offer."""
    return list(FEATURES)


RAIL_FEATURES = rail_features()


# which feature shows which item type (for "open this item" across modules)
# Phase 55: notes, lists, inbox, goals … are no longer shown anywhere (their rows stay in the database)
ITEM_FEATURE = {"project": "projects", "task": "tasks", "event": "calendar", "idea": "ideas",
                "file": "files", "post": "planner"}


def get_feature(feature_id):
    for feature in FEATURES:
        if feature.id == feature_id:
            return feature
    return None
