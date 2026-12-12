"""Own title bar (Phase 50): black and seamless, with the Compago mark, back / forward and
the window buttons – instead of the grey Windows bar.

Developer, 05.12.2026: "bitte änder das, es sieht nicht aus wie ich es möchte, kuck nach
Inspiration" with a picture: one black bar that melts into the app, the logo on the left,
‹ › next to it, – □ × on the right (as in Spotify, Arc, Linear, Discord on Windows 11).

How it stays a real Windows window (Snap, Snap layouts on the □ button, the shadow, the
minimise/maximise animation, resizing at the edges):
    - Qt draws no frame (FramelessWindowHint), so Qt's geometry has no hidden margins;
    - the native styles for a resizable captioned window are added back (WS_THICKFRAME, …),
      which gives Snap, the animations and the shadow;
    - WM_NCCALCSIZE makes the whole window client area (no grey caption is drawn);
    - WM_NCHITTEST tells Windows where the edges, the draggable bar and the □ button are.
Elsewhere (tests: the offscreen platform, other systems) the bar is a plain widget whose
buttons call showMinimized / showMaximized / close, and dragging uses startSystemMove().
"""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import QEvent, QObject, QPoint, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget

from . import brand, glass, theme
from compago.i18n import tr

HEIGHT = 38
EDGE = 6                                     # resize border inside the window (logical px)
BUTTON_W = 46                                # like Windows 11

WM_NCCALCSIZE, WM_NCHITTEST = 0x0083, 0x0084
WM_NCMOUSEMOVE, WM_NCLBUTTONDOWN, WM_NCLBUTTONUP, WM_NCMOUSELEAVE = 0x00A0, 0x00A1, 0x00A2, 0x02A2
HTCLIENT, HTCAPTION, HTMAXBUTTON = 1, 2, 9
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT, HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 10, 11, 12, 13, 14, 15, 16, 17
GWL_STYLE = -16
WS_CAPTION, WS_THICKFRAME, WS_MINIMIZEBOX, WS_MAXIMIZEBOX, WS_SYSMENU = 0x00C00000, 0x00040000, 0x00020000, 0x00010000, 0x00080000
SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0020          # NOSIZE | NOMOVE | NOZORDER | FRAMECHANGED


def _fullscreen(window):
    """F11 full screen (not a maximized frameless window, which Qt also calls full screen)."""
    check = getattr(window, "in_fullscreen", None)
    return check() if check else window.isFullScreen()


def native_frames():
    """True where the Windows frame tricks apply (a real Windows desktop, not offscreen)."""
    return sys.platform == "win32" and QGuiApplication.platformName() == "windows"


# Phase 53: round window corners (Windows 11) and the see-through Matt-Glas window
DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWA_SYSTEMBACKDROP_TYPE = 20, 33, 38
DWMWCP_ROUND, DWMSBT_TRANSIENTWINDOW = 2, 3                   # round corners, acrylic (frosted desktop)
# v0.54.1 (developer: "was sind das für ecken ?? fix das"): when Compago cuts its own round corners,
# Windows must not draw its small corner, grey border and shadow around the square window
DWMWCP_DONOTROUND, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE = 1, 34, 0xFFFFFFFE
SEE_THROUGH_BUILD = 22621                                    # Windows 11 22H2: system backdrops


def windows_build():
    try:
        return sys.getwindowsversion().build if sys.platform == "win32" else 0
    except AttributeError:
        return 0


def see_through_supported():
    """Can Windows blur the desktop behind our window (Matt-Glas)?"""
    return native_frames() and windows_build() >= SEE_THROUGH_BUILD


def _dwm_set(hwnd, attribute, value):
    data = ctypes.c_int(value)
    try:
        return ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(data),
                                                          ctypes.sizeof(data)) == 0
    except (AttributeError, OSError):
        return False


class _Margins(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]


class WindowButton(QPushButton):
    """– □ × drawn by hand (thin lines, like Windows 11); the close button turns red on hover."""

    def __init__(self, kind, tooltip):
        super().__init__()
        self.kind = kind                         # "min", "max", "close"
        self.maximized = False
        self.native_hover = False                # □ under the mouse while Windows owns the mouse
        self.setFixedSize(BUTTON_W, HEIGHT)
        self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.ArrowCursor)
        self.setObjectName("titleButton")
        self.setAttribute(Qt.WA_Hover)

    def set_native_hover(self, on):
        if on != self.native_hover:
            self.native_hover = on
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hover = self.underMouse() or self.native_hover
        if hover:
            fill = QColor("#C42B1C") if self.kind == "close" else theme.ink(22)
            if self.isDown():
                fill = QColor("#B22A1C") if self.kind == "close" else theme.ink(14)
            radius = glass.window_radius(self) if self.kind == "close" else 0
            if radius:                           # the red follows the round window corner
                path = QPainterPath()
                r = QRectF(self.rect())
                path.moveTo(r.topLeft())
                path.lineTo(r.right() - radius, r.top())
                path.arcTo(QRectF(r.right() - 2 * radius, r.top(), 2 * radius, 2 * radius), 90, -90)
                path.lineTo(r.bottomRight())
                path.lineTo(r.bottomLeft())
                path.closeSubpath()
                p.fillPath(path, fill)
            else:
                p.fillRect(self.rect(), fill)
        color = QColor(255, 255, 255) if (hover and self.kind == "close") else QColor(theme.TEXT)
        if not hover:
            color.setAlpha(190)
        pen = QPen(color, 1.0)
        p.setPen(pen)
        c = QRectF(self.rect()).center()
        if self.kind == "min":
            p.drawLine(QRectF(c.x() - 5, c.y(), 10, 0).topLeft(), QRectF(c.x() - 5, c.y(), 10, 0).topRight())
        elif self.kind == "max" and not self.maximized:
            p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 5, 10, 10), 1.5, 1.5)
        elif self.kind == "max":                  # restore: two overlapping boxes
            p.drawRoundedRect(QRectF(c.x() - 5, c.y() - 3, 8, 8), 1.5, 1.5)
            p.drawLine(QPoint(int(c.x() - 3), int(c.y() - 5)), QPoint(int(c.x() + 4), int(c.y() - 5)))
            p.drawLine(QPoint(int(c.x() + 5), int(c.y() - 4)), QPoint(int(c.x() + 5), int(c.y() + 3)))
        else:
            p.drawLine(QPoint(int(c.x() - 5), int(c.y() - 5)), QPoint(int(c.x() + 5), int(c.y() + 5)))
            p.drawLine(QPoint(int(c.x() + 5), int(c.y() - 5)), QPoint(int(c.x() - 5), int(c.y() + 5)))


class NavButton(QPushButton):
    """‹ or › – dim when there is nowhere to go."""

    def __init__(self, direction, tooltip):
        super().__init__()
        self.direction = direction
        self.setFixedSize(32, 28)
        self.setToolTip(tooltip)
        self.setFocusPolicy(Qt.NoFocus)
        self.setObjectName("titleNav")
        self.setAttribute(Qt.WA_Hover)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.isEnabled() and self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(theme.ink(20))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 7, 7)
        color = QColor(theme.TEXT)
        color.setAlpha(200 if self.isEnabled() else 70)
        p.setPen(QPen(color, 1.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        c = QRectF(self.rect()).center()
        d = -1 if self.direction < 0 else 1
        p.drawLine(QPoint(int(c.x() + 2 * d * -1), int(c.y() - 5)), QPoint(int(c.x() + 3 * d), int(c.y())))
        p.drawLine(QPoint(int(c.x() + 3 * d), int(c.y())), QPoint(int(c.x() + 2 * d * -1), int(c.y() + 5)))


class Mark(QWidget):
    """The Compago mark, small, in the current accent."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(22, 22)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        brand.paint_mark(p, QRectF(self.rect()))


class TitleBar(QWidget):
    back_requested = Signal()
    forward_requested = Signal()

    def __init__(self, window):
        super().__init__(window)
        self._window = window
        self.setObjectName("titleBar")
        self.setFixedHeight(HEIGHT)
        self.setAttribute(Qt.WA_StyledBackground, False)
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 0, 0, 0)
        row.setSpacing(2)
        self.mark = Mark()
        row.addWidget(self.mark)
        row.addSpacing(14)
        self.back = NavButton(-1, tr("Zurück (Alt+←)"))
        self.forward = NavButton(1, tr("Vor (Alt+→)"))
        self.back.clicked.connect(self.back_requested.emit)
        self.forward.clicked.connect(self.forward_requested.emit)
        row.addWidget(self.back)
        row.addWidget(self.forward)
        row.addStretch()
        self.min_button = WindowButton("min", tr("Minimieren"))
        self.max_button = WindowButton("max", tr("Maximieren"))
        self.close_button = WindowButton("close", tr("Schließen"))
        self.min_button.clicked.connect(window.showMinimized)
        self.max_button.clicked.connect(self.toggle_maximized)
        self.close_button.clicked.connect(window.close)
        for b in (self.min_button, self.max_button, self.close_button):
            row.addWidget(b)
        self.set_history(False, False)

    def set_history(self, can_back, can_forward):
        self.back.setEnabled(can_back)
        self.forward.setEnabled(can_forward)

    def toggle_maximized(self):
        w = self._window
        w.showNormal() if w.isMaximized() else w.showMaximized()

    def window_state_changed(self):
        maximized = self._window.isMaximized()
        self.max_button.maximized = maximized
        self.max_button.setToolTip(tr("Wiederherstellen") if maximized else tr("Maximieren"))
        self.max_button.update()
        self.setVisible(not _fullscreen(self._window))

    # --- dragging without the native frame (offscreen, other systems) ------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not native_frames():
            handle = self._window.windowHandle()
            if handle is not None:
                handle.startSystemMove()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and not native_frames():
            self.toggle_maximized()

    def is_drag_area(self, pos):
        """pos in bar coordinates: True where dragging moves the window (not on a button)."""
        child = self.childAt(pos)
        return child is None or child is self.mark


# --- Linux and macOS: resizing at the edges (v0.65) ----------------------------------------
EDGE = 6                     # px along the window border that resize instead of click


def edges_at(rect, pos, margin=EDGE):
    """The Qt.Edges under `pos` (window coordinates) in a window of size `rect`, or 0."""
    edges = Qt.Edges()
    if pos.x() <= margin:
        edges |= Qt.LeftEdge
    elif pos.x() >= rect.width() - margin:
        edges |= Qt.RightEdge
    if pos.y() <= margin:
        edges |= Qt.TopEdge
    elif pos.y() >= rect.height() - margin:
        edges |= Qt.BottomEdge
    return edges


_CURSORS = {Qt.LeftEdge: Qt.SizeHorCursor, Qt.RightEdge: Qt.SizeHorCursor, Qt.TopEdge: Qt.SizeVerCursor,
            Qt.BottomEdge: Qt.SizeVerCursor}


def _cursor(edges):
    if edges in (Qt.LeftEdge | Qt.TopEdge, Qt.RightEdge | Qt.BottomEdge):
        return Qt.SizeFDiagCursor
    if edges in (Qt.RightEdge | Qt.TopEdge, Qt.LeftEdge | Qt.BottomEdge):
        return Qt.SizeBDiagCursor
    for edge, shape in _CURSORS.items():
        if edges == edge:
            return shape
    return None


class EdgeResizer(QObject):
    """Without the native Windows frame the window manager draws no border, so the frameless
    window could not be resized. This watches the mouse near the window's edge, shows the
    resize cursor and hands the drag to the window manager (startSystemResize – works on X11
    and Wayland)."""

    def __init__(self, window):
        super().__init__(window)
        self._window = window
        self._shaped = False
        QGuiApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind not in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.HoverMove):
            return False
        w = self._window
        if not w.isVisible() or w.isMaximized() or _fullscreen(w) or not hasattr(event, "globalPosition"):
            return False
        if not hasattr(obj, "window") or obj.window() is not w:
            return False
        pos = w.mapFromGlobal(event.globalPosition().toPoint())
        edges = edges_at(w.rect(), pos)
        if kind == QEvent.MouseButtonPress:
            if edges and event.button() == Qt.LeftButton and w.windowHandle() is not None:
                w.windowHandle().startSystemResize(edges)
                return True
            return False
        shape = _cursor(edges) if edges else None
        if shape is not None:
            w.setCursor(shape)
            self._shaped = True
        elif self._shaped:
            w.unsetCursor()
            self._shaped = False
        return False


# --- Windows: frame without a caption ------------------------------------------------------
def install_frame(window, see_through=False, own_corners=False):
    """Give the frameless window back its native styles (Snap, shadow, animations), round
    corners and – for Matt-Glas – the frosted desktop behind the whole window.
    Linux/macOS (a real desktop, not the offscreen test platform): resizing at the edges."""
    if not native_frames():
        if QGuiApplication.platformName() not in ("offscreen", "minimal", "windows"):
            window._edge_resizer = EdgeResizer(window)
        return
    hwnd = int(window.winId())
    user32 = ctypes.windll.user32
    get = user32.GetWindowLongPtrW if ctypes.sizeof(ctypes.c_void_p) == 8 else user32.GetWindowLongW
    put = user32.SetWindowLongPtrW if ctypes.sizeof(ctypes.c_void_p) == 8 else user32.SetWindowLongW
    get.restype = ctypes.c_ssize_t
    put.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    style = get(hwnd, GWL_STYLE)
    put(hwnd, GWL_STYLE, style | WS_CAPTION | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)
    # 1 px of DWM frame -> Windows keeps the shadow; see-through: the frame under all of it;
    # own round corners: no DWM frame at all (its square shadow and border would show)
    if see_through:
        margins = _Margins(-1, -1, -1, -1)
    elif own_corners:
        margins = _Margins(0, 0, 0, 0)
    else:
        margins = _Margins(0, 0, 1, 0)
    try:
        ctypes.windll.dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    except OSError:
        pass
    if own_corners:                                               # Compago draws the corners itself
        _dwm_set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DONOTROUND)
        _dwm_set(hwnd, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE)
    else:
        _dwm_set(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)  # ignored before Windows 11
    if see_through:
        _dwm_set(hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, 1)             # a dark frosted tint, not a light one
        _dwm_set(hwnd, DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_TRANSIENTWINDOW)
    user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FLAGS)


def _frame_size(hwnd):
    """Width of the invisible resize frame in physical pixels (for a maximized window)."""
    user32 = ctypes.windll.user32
    try:
        dpi = user32.GetDpiForWindow(hwnd)
        return (user32.GetSystemMetricsForDpi(32, dpi) + user32.GetSystemMetricsForDpi(92, dpi),
                user32.GetSystemMetricsForDpi(33, dpi) + user32.GetSystemMetricsForDpi(92, dpi))
    except (AttributeError, OSError):
        return user32.GetSystemMetrics(32) + user32.GetSystemMetrics(92), user32.GetSystemMetrics(33) + user32.GetSystemMetrics(92)


def native_event(window, bar, event_type, message):
    """MainWindow.nativeEvent: (handled, result) or None to let Qt go on."""
    if event_type != b"windows_generic_MSG" or not native_frames():
        return None
    msg = wintypes.MSG.from_address(int(message))
    kind = msg.message
    if kind == WM_NCCALCSIZE and msg.wParam:
        if window.isMaximized() and not _fullscreen(window):
            rect = wintypes.RECT.from_address(msg.lParam)      # first RECT of NCCALCSIZE_PARAMS
            fx, fy = _frame_size(msg.hWnd)
            rect.left += fx
            rect.top += fy
            rect.right -= fx
            rect.bottom -= fy
        return True, 0
    if kind == WM_NCHITTEST:
        pos = window.mapFromGlobal(QCursor.pos())
        x, y, w, h = pos.x(), pos.y(), window.width(), window.height()
        if not window.isMaximized() and not _fullscreen(window):
            left, right, top, bottom = x < EDGE, x >= w - EDGE, y < EDGE, y >= h - EDGE
            for hit, code in (((top and left), HTTOPLEFT), ((top and right), HTTOPRIGHT),
                              ((bottom and left), HTBOTTOMLEFT), ((bottom and right), HTBOTTOMRIGHT),
                              (left, HTLEFT), (right, HTRIGHT), (top, HTTOP), (bottom, HTBOTTOM)):
                if hit:
                    return True, code
        if bar.isVisible() and 0 <= y < bar.height():
            local = bar.mapFrom(window, pos)
            if bar.max_button.geometry().contains(local):
                return True, HTMAXBUTTON                 # Windows 11 shows the Snap layouts here
            if bar.is_drag_area(local):
                return True, HTCAPTION
        return True, HTCLIENT
    if kind == WM_NCMOUSEMOVE:
        bar.max_button.set_native_hover(msg.wParam == HTMAXBUTTON)
        return None
    if kind == WM_NCMOUSELEAVE:
        bar.max_button.set_native_hover(False)
        return None
    if kind == WM_NCLBUTTONDOWN and msg.wParam == HTMAXBUTTON:
        return True, 0
    if kind == WM_NCLBUTTONUP and msg.wParam == HTMAXBUTTON:
        bar.max_button.set_native_hover(False)
        bar.toggle_maximized()
        return True, 0
    return None


