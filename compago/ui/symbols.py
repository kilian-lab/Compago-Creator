"""App symbols (v0.65.3): Phosphor Icons, bundled as SVG (MIT, compago/assets/symbols).

Like SF Symbols on Apple systems: one consistent line style everywhere, and the filled version
for the thing that is selected. Kilian (12.12.2026): "wie bei Apple".
"""

from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF
from PySide6.QtSvg import QSvgRenderer

FOLDER = Path(__file__).resolve().parent.parent / "assets" / "symbols"

# page id -> Phosphor name
FEATURES = {"home": "house", "ideas": "lightbulb", "planner": "kanban", "files": "film-strip",
            "tools": "magic-wand", "projects": "folder-simple", "tasks": "check-square",
            "calendar": "calendar-dots", "focus": "target", "analytics": "trend-up", "integrations": "plug",
            "youtube": "play-circle", "time": "timer", "notifications": "bell", "system": "pulse",
            "quickstart": "lightning", "appearance": "palette", "history": "clock-counter-clockwise",
            "backup": "shield-check", "settings": "gear-six"}

# v0.65.5: a workspace gets a symbol from what its name says (letter as before when nothing fits)
WORKSPACE_WORDS = (("aufnahm", "video-camera"), ("record", "video-camera"), ("dreh", "video-camera"),
                   ("schnitt", "scissors"), ("edit", "scissors"), ("cut", "scissors"),
                   ("upload", "upload-simple"), ("hochlad", "upload-simple"), ("fokus", "target"),
                   ("focus", "target"), ("podcast", "microphone"), ("audio", "microphone"),
                   ("stream", "broadcast"), ("live", "broadcast"), ("schreib", "pencil-simple"),
                   ("skript", "pencil-simple"), ("script", "pencil-simple"), ("gaming", "game-controller"),
                   ("spiel", "game-controller"), ("code", "code"), ("dev", "code"))


SYMBOL_COLORS = {"video-camera": "#FF453A", "scissors": "#BF5AF2", "upload-simple": "#0A84FF",
                 "target": "#5E5CE6", "microphone": "#FF9F0A", "broadcast": "#FF375F",
                 "pencil-simple": "#FFD60A", "game-controller": "#30D158", "code": "#64D2FF"}


def for_workspace(name):
    low = (name or "").lower()
    return next((symbol for word, symbol in WORKSPACE_WORDS if word in low), None)


_svg = {}


def _source(name, filled):
    key = (name, filled)
    if key not in _svg:
        path = FOLDER / (f"{name}-fill.svg" if filled else f"{name}.svg")
        _svg[key] = path.read_text(encoding="utf-8") if path.exists() else None
    return _svg[key]


def paint(painter, rect, name, color, filled=False):
    """Draw symbol `name` into `rect` in `color`. False when the symbol is missing."""
    text = _source(name, filled) or _source(name, False)
    if text is None:
        return False
    renderer = QSvgRenderer(QByteArray(text.replace("currentColor", color.name()).encode("utf-8")))
    renderer.render(painter, QRectF(rect))
    return True


def drawer(name):
    """A draw(painter, size, color) function for the rail's icon builder; `.filled` draws the
    selected look."""
    def draw(p, s, color):
        paint(p, QRectF(s * 0.06, s * 0.06, s * 0.88, s * 0.88), name, color)

    def filled(p, s, color):
        paint(p, QRectF(s * 0.06, s * 0.06, s * 0.88, s * 0.88), name, color, filled=True)
    draw.filled = filled
    return draw


def for_feature(key):
    name = FEATURES.get(key)
    return drawer(name) if name and (FOLDER / f"{name}.svg").exists() else None


def pixmap(name, px, color, filled=False):
    """The symbol as a sharp QPixmap of `px` logical pixels."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QPainter, QPixmap
    dpr = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    pix = QPixmap(round(px * dpr), round(px * dpr))
    pix.setDevicePixelRatio(dpr)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    paint(p, QRectF(0, 0, px, px), name, color, filled)
    p.end()
    return pix


def empty_state(view, name, title, text=""):
    """v0.65.3: an empty list shows a calm symbol, a title and one line (Apple's ContentUnavailableView)
    instead of a big empty box. Follows the list's model by itself."""
    from PySide6.QtCore import QObject, QEvent, Qt
    from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget
    from . import theme
    box = QWidget(view.viewport())
    box.setAttribute(Qt.WA_TransparentForMouseEvents)
    col = QVBoxLayout(box)
    col.setSpacing(8)
    col.addStretch()
    icon = QLabel()
    icon.setPixmap(pixmap(name, 44, theme.MUTED))
    icon.setAlignment(Qt.AlignCenter)
    col.addWidget(icon)
    head = QLabel(title)
    head.setObjectName("emptyTitle")
    head.setAlignment(Qt.AlignCenter)
    col.addWidget(head)
    if text:
        line = QLabel(text)
        line.setObjectName("emptyText")
        line.setAlignment(Qt.AlignCenter)
        line.setWordWrap(True)
        col.addWidget(line)
    col.addStretch()

    from shiboken6 import isValid

    def sync(*_):
        if not (isValid(view) and isValid(box)):
            return
        box.setGeometry(view.viewport().rect())
        box.setVisible(view.model().rowCount() == 0)

    class _Follow(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Resize:
                sync()
            return False
    follow = _Follow(box)
    view.viewport().installEventFilter(follow)
    model = view.model()
    for signal in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.layoutChanged):
        signal.connect(sync)
    sync()
    return box
