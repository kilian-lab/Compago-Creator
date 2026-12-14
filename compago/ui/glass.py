"""Liquid Glass: one backdrop for the whole window, and glass panels on top of it.

How it works (and why it is cheap):
  1. `Backdrop` is the window's central widget. It paints a dark scene: soft light
     blobs drifting slowly (≤ 20 fps) plus a faint dot grid.
  2. Once per animation frame it renders the blobs at 1/10 size and scales that up
     smoothly – a strong blur for almost no cost. This ONE blurred pixmap is cached.
  3. Every glass panel (`GlassFrame`) cuts its own rectangle out of that cached
     pixmap, so what you see "through" the glass is the blurred scene behind it.
     Then it adds a white tint, a top highlight, a gradient edge and a soft shadow.
  Nothing is blurred per panel; the dot grid is never inside the blur, so glass
  looks frosted against the crisp dots around it.
"""

import math
import time
from collections import OrderedDict

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QCursor, QGuiApplication, QColor, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient, QTransform)
from PySide6.QtWidgets import QFrame, QWidget

from . import live, motion, theme

# Blob paths: centre (fraction of the window), amplitude, period in s, phase – per axis,
# and radius as a fraction of the larger window side. Different periods per axis give
# slow paths that never quite repeat.
_PATHS = [
    # cx    ax    px   phx   cy    ay    py   phy   radius
    (0.18, 0.14, 41.0, 0.0, 0.22, 0.12, 53.0, 1.0, 0.50),
    (0.80, 0.16, 47.0, 2.0, 0.30, 0.14, 37.0, 0.5, 0.48),
    (0.55, 0.20, 59.0, 4.0, 0.82, 0.10, 43.0, 3.0, 0.58),
    (0.35, 0.12, 31.0, 1.5, 0.62, 0.12, 61.0, 2.2, 0.36),
    (0.70, 0.10, 67.0, 3.3, 0.60, 0.10, 29.0, 4.4, 0.30),
]
WALLPAPER_SHADE = 120   # extra darkness of glass over a picture (0..255)
PULSE_DURATION = 1.2   # seconds
# v0.67.11: a drift step (one full window repaint) that costs more than DRIFT_SMOOTH_MS slows the
# drift down so it takes at most DRIFT_SHARE of the time; above DRIFT_STILL_MS (two 60 Hz frames)
# the scene stands still on that page. Measured per page, again after a resize.
DRIFT_SMOOTH_MS = 16
DRIFT_STILL_MS = 33
DRIFT_SHARE = 0.12


DEEP = QImage.Format_RGBA64_Premultiplied      # 16 bits per channel while scaling up
# Phase 53: True when the main window was created see-through (Matt-Glas on Windows 11).
# Only then the scene keeps holes: an opaque window would show garbage behind them.
WINDOW_SEE_THROUGH = False
# Phase 53c: True when the main window was created with a transparent background, so that
# the backdrop can cut its own round corners (with smooth edges).
WINDOW_ROUNDED = False


def window_radius(widget):
    """The corner radius of the window this widget is in (0 = square: maximized, full screen)."""
    if not WINDOW_ROUNDED or not theme.WINDOW_RADIUS:
        return 0
    top = widget.window()
    if top.isMaximized() or top.isFullScreen():
        return 0
    return theme.WINDOW_RADIUS


def see_through():
    return WINDOW_SEE_THROUGH and theme.SEE_THROUGH
SMOOTH = (Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def smooth_up(image, w, h):
    """A small picture scaled up to w × h as a QPixmap, without blocks.

    The blur is "paint small, scale up". With 8 bits per channel a dark, nearly flat scene
    has only a few brightness steps, and smooth scaling puts each step halfway between two
    small pixels – the small picture's grid shows as square blocks (03.12.2026:
    "verpixelt"). Scaled with 16 bits the steps follow the real gradient instead: soft
    curves, no grid.

    Speed: a 16-bit QImage.scaled straight to full size is ~2.5× slower than the old path. So
    the 16-bit step only goes to a quarter of the size (the gradient is already smooth
    there) and a QPainter draw does the last 4× – its 4-px steps are too small to see.
    Measured: about as fast as the old 8-bit path, and no grid.
    """
    if isinstance(image, QPixmap):
        image = image.toImage()
    ratio = image.devicePixelRatio()
    mid = image.convertToFormat(DEEP).scaled(max(1, w // 4), max(1, h // 4), *SMOOTH)
    mid = mid.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    out = QPixmap(w, h)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(QRectF(0, 0, w, h), mid)
    p.end()
    out.setDevicePixelRatio(ratio)
    return out


def dot_sprite(color):
    """One dot of the backdrop grid: a tiny soft point of light (5 × 5 px), not a hard
    pixel square. Drawn at whole pixels, so every dot looks exactly the same."""
    img = QImage(5, 5, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    glow = QRadialGradient(QPointF(2.5, 2.5), 2.5)
    centre, ring, edge = QColor(color), QColor(color), QColor(color)
    centre.setAlpha(min(255, round(color.alpha() * 1.3)))     # about as much light as the old
    ring.setAlpha(round(color.alpha() * 0.45))                # 2 × 2 square, just round and soft
    edge.setAlpha(0)
    glow.setColorAt(0.0, centre)
    glow.setColorAt(0.4, ring)
    glow.setColorAt(1.0, edge)
    p.setBrush(glow)
    p.drawEllipse(QRectF(0, 0, 5, 5))
    p.end()
    return QPixmap.fromImage(img)


def find_backdrop(widget):
    """The Backdrop of the widget's window (None for separate windows like dialogs)."""
    return getattr(widget.window(), "backdrop", None)


class Backdrop(QWidget):
    """The dark animated scene behind everything, plus the shared blurred copy."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._t = 0.0
        self._last = time.monotonic()
        self._pulse_start = None
        self._frame = 0                  # increases with every animation step
        self._cache = None               # full-size blurred scene for this frame
        self._cache_key = None
        self._soft = None                # its blurred copy behind the glass
        self._sharp = None               # the wallpaper at window size
        self._wall, self._wall_path = None, None
        self._dots = None                # static dot grid, rebuilt on resize
        self._still, self._still_key = None, None   # scene + dots in one picture (one blend per paint)
        self._app_active = True          # False while another program is in front
        app = QGuiApplication.instance()
        if app is not None:
            app.applicationStateChanged.connect(self._app_state_changed)
        self.blur_renders = 0            # how often the blur was computed (tests check it)
        self._animated = True            # False on pages without live content
        self._paused = False             # True while the window is minimized

        self._timer = QTimer(self)
        self._timer.setInterval(int(1000 / theme.BACKDROP_FPS))
        self._timer.timeout.connect(self._tick)
        # v0.67.11: every drift step repaints the whole window. Where that costs more than a
        # frame (a full page on a slow PC or a big screen) the drift slows down, and where it
        # costs more than two frames it stands still – the scene looks the same, nothing stutters.
        self._fps = theme.BACKDROP_FPS
        self._scene_key = None           # which page is on top (its measured cost is kept)
        self._costs = []                 # ms of the last drift steps on this page
        self._verdicts = {}              # page -> None (drifts as asked), ms interval, or "still"

    # --- public ------------------------------------------------------------------
    def pulse(self):
        """Briefly brighten the scene and speed up the drift (~1.2 s)."""
        self._pulse_start = time.monotonic()
        self._sync_timer()

    def set_animated(self, on):
        self._animated = on
        self._sync_timer()

    def set_fps(self, fps, scene=None):
        """Drift steps per second (start/lock screen faster than pages with work on them).
        `scene` names what is on top (a page key), so its measured cost is remembered."""
        self._fps, self._scene_key, self._costs = fps, scene, []
        verdict = self._verdicts.get(scene)
        interval = max(1, int(1000 / max(1, fps)))
        if isinstance(verdict, int):
            interval = max(interval, verdict)
        self._timer.setInterval(interval)
        self._sync_timer()

    def drift_verdict(self):
        """None (drifts at the asked speed), a slower interval in ms, or "still"."""
        return self._verdicts.get(self._scene_key)

    def _measured(self, ms):
        """Cost of one drift step (a full window repaint). Three in a row decide."""
        if self._scene_key in self._verdicts:
            return
        self._costs.append(ms)
        if len(self._costs) < 3:
            return
        cost = sorted(self._costs)[1]                       # the middle one: one hiccup is no verdict
        if cost > DRIFT_STILL_MS:
            self._verdicts[self._scene_key] = "still"
            self._sync_timer()
        elif cost > DRIFT_SMOOTH_MS:
            interval = int(cost / DRIFT_SHARE)              # the drift takes at most this share of the time
            self._verdicts[self._scene_key] = interval
            self._timer.setInterval(max(self._timer.interval(), interval))
        else:
            self._verdicts[self._scene_key] = None

    def pause(self):
        self._paused = True
        self._sync_timer()

    def resume(self):
        self._paused = False
        self._sync_timer()

    def refresh_theme(self):
        """After an appearance change: new colours, blur and animation setting."""
        self._cache = None
        self._sharp = self._soft = None
        self._dots = None
        self._still = None
        self._verdicts, self._costs = {}, []     # other colours/blur: measure again
        clear_surfaces()
        self._sync_timer()
        self.update()

    def is_running(self):
        return self._timer.isActive()

    def blurred(self):
        """The blurred scene for the current frame – computed at most once per frame."""
        key = (self._frame, self.width(), self.height())
        if self._cache is None or self._cache_key != key:
            w, h = max(self.width(), 1), max(self.height(), 1)
            f = theme.BLUR_FACTOR
            if self._wallpaper() is not None:
                self._cache = self._blurred_wallpaper(w, h, f)
                self._cache_key = key
                self.blur_renders += 1
                return self._cache
            small = QImage(max(1, w // f), max(1, h // f), DEEP)   # painted with 16 bits, too
            p = QPainter(small)
            p.scale(small.width() / w, small.height() / h)
            self._paint_scene(p, w, h)
            p.end()
            self._cache = smooth_up(small, w, h)
            self._cache_key = key
            self.blur_renders += 1
        return self._cache

    def _blurred_wallpaper(self, w, h, f):
        """The wallpaper behind glass: softened in two steps (no blocks) and darker, so that
        faint text stays readable on bright parts of a picture. It never moves: kept."""
        if self._soft is None or self._soft.size() != self.size():
            small = self.scene().toImage().convertToFormat(DEEP).scaled(max(1, w // f), max(1, h // f), *SMOOTH)
            tiny = small.scaled(max(1, w // (f * 3)), max(1, h // (f * 3)), *SMOOTH)
            soft = smooth_up(tiny.scaled(max(1, w // f), max(1, h // f), *SMOOTH), w, h)
            p = QPainter(soft)
            p.fillRect(soft.rect(), theme.with_alpha("#000000", WALLPAPER_SHADE))
            p.end()
            self._soft = soft
        return self._soft

    # --- animation -----------------------------------------------------------------
    def _sync_timer(self):
        still = self._verdicts.get(self._scene_key) == "still"
        run = self.isVisible() and not self._paused and self._app_active and \
            ((self._animated and not still and theme.BACKDROP_ANIMATED and self._wallpaper() is None)
             or self._pulse_start)
        if run and not self._timer.isActive():
            self._last = time.monotonic()
            self._timer.start()
        elif not run and self._timer.isActive():
            self._timer.stop()

    def _pulse_strength(self):
        if self._pulse_start is None:
            return 0.0
        p = (time.monotonic() - self._pulse_start) / PULSE_DURATION
        if p >= 1.0:
            self._pulse_start = None
            self._sync_timer()
            return 0.0
        return math.sin(p * math.pi)

    def _app_state_changed(self, state):
        """Another program in front: the drift stops (nobody watches it), back: it continues."""
        self._app_active = state == Qt.ApplicationActive
        self._sync_timer()

    def _tick(self):
        if (motion.busy() or live.scrolling()) and self._pulse_start is None:
            return                               # a transition is running: no full repaint now
        now = time.monotonic()
        dt = min(now - self._last, 0.2)          # a paused window doesn't jump
        self._last = now
        self._t += dt * (1.0 + 3.0 * self._pulse_strength())
        self._frame += 1
        if not self.isVisible() or self._pulse_start is not None:
            self.update()
            return
        start = time.perf_counter()
        self.repaint()                           # the scene and the glass on top, measured
        self._measured((time.perf_counter() - start) * 1000)

    # --- painting --------------------------------------------------------------------
    def _paint_scene(self, p, w, h):
        p.setRenderHint(QPainter.Antialiasing)
        if see_through():                        # the dark base only half: the desktop shimmers
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(QRectF(0, 0, w, h), theme.with_alpha(theme.BG, theme.SEE_THROUGH_ALPHA))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        else:
            p.fillRect(QRectF(0, 0, w, h), theme.BG)
        self._paint_gradient(p, w, h)
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        boost = self._pulse_strength()
        size = max(w, h)
        for color, (cx, ax, px, phx, cy, ay, py, phy, radius) in zip(theme.BACKDROP_BLOBS, _PATHS):
            x = (cx + ax * math.sin(2 * math.pi * self._t / px + phx)) * w
            y = (cy + ay * math.sin(2 * math.pi * self._t / py + phy)) * h
            grad = QRadialGradient(QPointF(x, y), radius * size)
            inner = QColor(color)
            inner.setAlpha(min(255, int(color.alpha() * (1.0 + 1.5 * boost))))
            outer = QColor(color)
            outer.setAlpha(0)
            grad.setColorAt(0.0, inner)
            grad.setColorAt(1.0, outer)
            p.fillRect(QRectF(0, 0, w, h), grad)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

    def _dot_grid(self):
        if self._dots is None or self._dots.size() != self.size():
            pix = QPixmap(self.size())
            pix.fill(Qt.transparent)
            if theme.BACKDROP_DOT.alpha() > 0:
                dot = dot_sprite(theme.BACKDROP_DOT)
                p = QPainter(pix)
                s = theme.BACKDROP_DOT_SPACING
                for y in range(s // 2, self.height(), s):
                    for x in range(s // 2, self.width(), s):
                        p.drawPixmap(x - 2, y - 2, dot)
                p.end()
            self._dots = pix
        return self._dots

    def scene(self):
        """What is painted behind everything: the soft scene, or the sharp wallpaper."""
        wall = self._wallpaper()
        if wall is None:
            return self.blurred()
        if self._sharp is None or self._sharp.size() != self.size():
            self._sharp = QPixmap(self.size())
            p = QPainter(self._sharp)
            p.fillRect(self._sharp.rect(), theme.BG)
            self._paint_wallpaper(p, self.width(), self.height(), wall)
            p.end()
        return self._sharp

    def _wallpaper(self):
        """The chosen picture (None = none, or the file is gone)."""
        path = theme.opt("wallpaper")
        if not path:
            return None
        if self._wall_path != path:
            from .widgets.thumbs import load_pixmap
            self._wall_path, self._wall = path, load_pixmap(path, 3840, 2160)
        return self._wall

    def _paint_wallpaper(self, p, w, h, pix):
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(theme.opt("wall_opacity"))
        fit, align = theme.opt("fit"), theme.opt("align")
        area = QRectF(0, 0, w, h)
        if fit == "tile":
            p.drawTiledPixmap(area, pix)
        else:
            scale = {"cover": max(w / pix.width(), h / pix.height()),
                     "contain": min(w / pix.width(), h / pix.height())}.get(fit, 1.0)
            pw, ph = pix.width() * scale, pix.height() * scale
            x = {"left": 0.0, "right": w - pw}.get(align, (w - pw) / 2)
            y = {"top": 0.0, "bottom": h - ph}.get(align, (h - ph) / 2)
            p.setClipRect(area)
            p.drawPixmap(QRectF(x, y, pw, ph), pix, QRectF(pix.rect()))
        p.setOpacity(1.0)
        p.fillRect(area, theme.with_alpha("#000000", round(255 * theme.opt("dim"))))
        if theme.opt("overlay"):
            p.fillRect(area, theme.with_alpha(theme.opt("overlay"), 60))
        p.restore()

    def _paint_gradient(self, p, w, h):
        a, b = theme.opt("grad_a"), theme.opt("grad_b")
        if not a and not b:
            return
        angle = math.radians(theme.opt("grad_angle"))
        cx, cy, reach = w / 2, h / 2, math.hypot(w, h) / 2
        dx, dy = math.sin(angle) * reach, -math.cos(angle) * reach
        grad = QLinearGradient(QPointF(cx - dx, cy - dy), QPointF(cx + dx, cy + dy))
        alpha = round(255 * theme.opt("grad_strength"))
        for at, color in ((0.0, a), (1.0, b)):
            grad.setColorAt(at, theme.with_alpha(color or a or b, alpha if color else 0))
        p.fillRect(QRectF(0, 0, w, h), grad)

    def still(self):
        """Scene and dot grid as one picture, made once per animation frame."""
        key = (self._frame, self.width(), self.height(), self._wallpaper() is None)
        if self._still is None or self._still_key != key:
            scene = self.scene()
            pix = QPixmap(scene.size())
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.drawPixmap(0, 0, scene)
            p.drawPixmap(0, 0, self._dot_grid())
            p.end()
            self._still, self._still_key = pix, key
        return self._still

    def paintEvent(self, event):
        p = QPainter(self)
        rect = event.rect()
        radius = window_radius(self)
        if radius:                               # Phase 53c: the window's own round corners
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillRect(rect, Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setClipRect(rect)
            p.setRenderHint(QPainter.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(QRectF(self.rect()), radius, radius)
            if see_through():
                p.setCompositionMode(QPainter.CompositionMode_Source)
            p.fillPath(path, QBrush(self.still()))
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            p.setPen(QPen(theme.ink(30), 1))        # a fine edge, like Windows draws
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
            return
        if see_through():
            p.setCompositionMode(QPainter.CompositionMode_Source)   # replace, do not stack up
        p.drawPixmap(rect, self.still(), rect)     # only the part that needs repainting

    def showEvent(self, event):
        self._sync_timer()

    def hideEvent(self, event):
        self._sync_timer()

    def resizeEvent(self, event):
        self._frame += 1                         # new size -> new blurred frame
        if self._verdicts:                       # bigger or smaller: every page costs differently
            self._verdicts, self._costs = {}, []
            self.set_fps(self._fps, self._scene_key)
        super().resizeEvent(event)


def blur_pixmap(pixmap, factor=None):
    """Cheap strong blur: shrink a lot, then scale back up smoothly."""
    factor = factor or theme.BLUR_FACTOR
    w, h = max(pixmap.width(), 1), max(pixmap.height(), 1)
    small = pixmap.toImage().convertToFormat(DEEP).scaled(max(1, w // factor), max(1, h // factor), *SMOOTH)
    return smooth_up(small, w, h)


# v0.67.0: lensing. Real glass bends light at its rim – content near the edge looks pulled in
# from further inside, the middle stays clear. No shader: the ONE blurred picture is drawn a
# few more times as thin bands along the edge, each sampled a little further inward.
LENS_RINGS = 5


def lens_zone(g):
    """Width of the bending rim: a quarter of the shorter side, at most 24 px."""
    return min(24.0, min(g.width(), g.height()) * 0.25)


def paint_lens(painter, g, pixmap, source, strength=1.0):
    """Draw `pixmap` (the part `source` of it maps onto rect `g`) with a bent rim.

    `source` is the pixmap rectangle that corresponds to `g` (same size in logical pixels).
    The middle is drawn straight; each band of the rim samples `shift` px further inward.
    """
    zone = lens_zone(g)
    if strength <= 0 or zone < 4:
        painter.drawPixmap(g, pixmap, source)
        return
    sx = source.width() / max(g.width(), 1.0)
    sy = source.height() / max(g.height(), 1.0)
    painter.drawPixmap(g, pixmap, source)
    step = zone / LENS_RINGS
    amp = zone * 0.6 * strength
    for k in range(LENS_RINGS):
        d0, d1 = k * step, (k + 1) * step
        t = 1.0 - (k + 0.5) / LENS_RINGS
        shift = amp * t * t                              # strongest at the very edge
        inner_w = g.width() - 2 * d0
        inner_h = g.height() - 2 * d0
        if inner_w <= 2 * step or inner_h <= 2 * step:
            break
        bands = (
            # target band                                                      sample offset
            (QRectF(g.left() + d0, g.top() + d0, inner_w, step), (0.0, shift)),            # top
            (QRectF(g.left() + d0, g.bottom() - d1, inner_w, step), (0.0, -shift)),        # bottom
            (QRectF(g.left() + d0, g.top() + d1, step, inner_h - 2 * step), (shift, 0.0)),     # left
            (QRectF(g.right() - d1, g.top() + d1, step, inner_h - 2 * step), (-shift, 0.0)),   # right
        )
        for band, (ox, oy) in bands:
            src = QRectF(source.left() + (band.left() - g.left() + ox) * sx,
                         source.top() + (band.top() - g.top() + oy) * sy,
                         band.width() * sx, band.height() * sy)
            painter.drawPixmap(band, pixmap, src)


def paint_glass(painter, widget, rect=None, radius=None, tint=None, glow=False, shadow=True,
                behind=None, matte=False, lens=1.0):
    """Paint one glass surface into `widget` (call from its paintEvent).

    `matte` (v0.66.0, P4): a content card – a calm solid surface instead of glass. Glass is kept
    for the navigation layer (sidebar, menus, popovers, floating cards), never glass on glass.

    `rect` defaults to the widget's rect minus a small margin for the outer shadow.
    `behind` (optional): a pre-blurred pixmap of what is under the widget, used by
    floating glass (greeting card, dropdown) instead of the backdrop.
    """
    radius = theme.GLASS_RADIUS if radius is None else radius
    tint = tint or theme.GLASS_TINT
    m = theme.GLASS_SHADOW_PX if shadow or glow else 0
    g = QRectF(rect) if rect is not None else QRectF(widget.rect()).adjusted(m, m, -m, -m)
    painter.setRenderHint(QPainter.Antialiasing)
    if behind is None and find_backdrop(widget) is not None:
        # The scene behind changes, the glass on top does not: shadow, tint, shine and edge
        # come from a cached picture (measured: ~1 ms per panel without, ~0.1 ms with it).
        # The blurred backdrop is drawn as a plain RECTANGLE: an antialiased clip mask made one
        # full window paint 65 ms, a texture brush 220 ms, and the corners look the same.
        backdrop = find_backdrop(widget)
        offset = widget.mapToGlobal(QPoint(0, 0)) - backdrop.mapToGlobal(QPoint(0, 0))
        inner = g.adjusted(radius * 0.3, radius * 0.3, -radius * 0.3, -radius * 0.3)
        source = QRectF(inner.x() + offset.x(), inner.y() + offset.y(), inner.width(), inner.height())
        if theme.GLASS_FLAT or matte:
            path = QPainterPath()
            path.addRoundedRect(g, radius, radius)
            painter.fillPath(path, theme.MATTE if matte and not theme.GLASS_FLAT else theme.PANEL)
        elif backdrop._wallpaper() is not None:
            # glass over a picture differs from the picture: exact rounded corners (a brush
            # fills antialiased; a picture does not move, so this is painted rarely)
            path = QPainterPath()
            path.addRoundedRect(g, radius, radius)
            brush = QBrush(backdrop.blurred())
            brush.setTransform(QTransform.fromTranslate(-offset.x(), -offset.y()))
            painter.fillPath(path, brush)
        else:
            paint_lens(painter, inner, backdrop.blurred(), source, lens)
        painter.drawPixmap(0, 0, _surface(widget, g, radius, tint, glow, m, matte))
        return
    _paint_shadow(painter, g, radius, glow, m)
    path = QPainterPath()
    path.addRoundedRect(g, radius, radius)
    if behind is not None:
        painter.save()
        painter.setClipPath(path)
        full = QRectF(widget.rect())
        scale = behind.width() / behind.devicePixelRatioF() / max(full.width(), 1.0)
        src = QRectF(g.x() * scale, g.y() * scale, g.width() * scale, g.height() * scale)
        painter.drawPixmap(full, behind, QRectF(behind.rect()))
        if lens > 0 and not theme.GLASS_FLAT:
            dpr = behind.devicePixelRatioF()
            paint_lens(painter, g, behind, QRectF(src.x() * dpr, src.y() * dpr, src.width() * dpr,
                                                  src.height() * dpr), lens)
        painter.restore()
    else:
        painter.fillPath(path, theme.PANEL)     # separate windows: no scene to blur
    _paint_surface(painter, path, g, radius, tint, glow, matte)


def paint_wash(painter, rect, radius, color, strength=1.0):
    """A soft light in `color`: strong in the top-left corner, gone by two thirds of the card, a faint
    echo from the bottom right and an edge that is brightest on top. Kilian (12.12.2026): "mehr
    Farbverlauf" – the colour lives in the cards, the background stays neutral graphite."""
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    wash = QLinearGradient(rect.topLeft(), rect.bottomRight())
    for at, alpha in ((0.0, 64), (0.35, 22), (0.7, 0)):
        c = QColor(color)
        c.setAlpha(round(alpha * strength))
        wash.setColorAt(at, c)
    painter.fillPath(path, wash)
    glow = QRadialGradient(rect.bottomRight(), max(rect.width(), rect.height()) * 0.6)
    for at, alpha in ((0.0, 26), (1.0, 0)):
        c = QColor(color)
        c.setAlpha(round(alpha * strength))
        glow.setColorAt(at, c)
    painter.fillPath(path, glow)
    edge = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    top = QColor(color)
    top.setAlpha(round(90 * strength))
    end = QColor(color)
    end.setAlpha(0)
    edge.setColorAt(0.0, top)
    edge.setColorAt(0.5, end)
    painter.setPen(QPen(QBrush(edge), 1))
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
    painter.restore()


_surfaces = OrderedDict()       # key -> QPixmap, oldest first
_surface_bytes = 0
SURFACE_BUDGET = 64 * 1024 * 1024


def clear_surfaces():
    """After an appearance change."""
    global _surface_bytes
    _surfaces.clear()
    _surface_bytes = 0


def _surface(widget, g, radius, tint, glow, m, matte=False):
    global _surface_bytes
    dpr = widget.devicePixelRatioF()
    key = (widget.width(), widget.height(), g.x(), g.y(), g.width(), g.height(), radius, tint.rgba(), glow, m, dpr,
           matte)
    pix = _surfaces.get(key)
    if pix is not None:
        _surfaces.move_to_end(key)
        return pix
    pix = QPixmap(max(1, math.ceil(widget.width() * dpr)), max(1, math.ceil(widget.height() * dpr)))
    pix.setDevicePixelRatio(dpr)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    _paint_shadow(p, g, radius, glow, m)
    path = QPainterPath()
    path.addRoundedRect(g, radius, radius)
    _paint_surface(p, path, g, radius, tint, glow, matte)
    p.end()
    _surfaces[key] = pix
    _surface_bytes += pix.width() * pix.height() * 4
    while _surface_bytes > SURFACE_BUDGET and len(_surfaces) > 1:
        _, old = _surfaces.popitem(last=False)
        _surface_bytes -= old.width() * old.height() * 4
    return pix


def _paint_shadow(painter, g, radius, glow, m):
    # 1) soft outer shadow – or a white glow for active things – in the small margin
    if m:
        edge = theme.GLASS_GLOW if glow else theme.GLASS_SHADOW
        for i in range(m, 0, -1):
            c = QColor(edge)
            c.setAlpha(int(edge.alpha() * (1 - i / (m + 1)) ** 2))
            painter.setPen(QPen(c, 1))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(g.adjusted(-i, -i + (0 if glow else 1), i, i + (0 if glow else 1)),
                                    radius + i, radius + i)


def _paint_surface(painter, path, g, radius, tint, glow, matte=False):
    # 3) white tint and 4) a specular highlight along the top inner edge
    painter.fillPath(path, tint)
    if theme.GLASS_FLAT or matte:
        painter.setPen(QPen(theme.GLASS_EDGE_BOTTOM, theme.opt("line")))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(g.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)
        return
    shine = QLinearGradient(g.topLeft(), QPointF(g.left(), g.top() + min(26.0, g.height() * 0.25)))
    shine.setColorAt(0.0, theme.GLASS_SPECULAR)
    shine.setColorAt(1.0, theme.with_alpha("#FFFFFF", 0))
    painter.fillPath(path, QBrush(shine))

    # 5) 1px gradient edge: bright top-left -> faint bottom-right
    edge = QLinearGradient(g.topLeft(), g.bottomRight())
    edge.setColorAt(0.0, theme.ACCENT if glow else theme.GLASS_EDGE_TOP)
    edge.setColorAt(1.0, theme.ink(60) if glow else theme.GLASS_EDGE_BOTTOM)
    painter.setPen(QPen(edge, theme.opt("line")))
    painter.setBrush(Qt.NoBrush)
    painter.drawRoundedRect(g.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    # 6) v0.67.0: Fresnel rim – light caught inside the thickness of the glass, bright where the
    # light comes from (top left), a faint echo on the opposite side, nothing in between
    rim = QLinearGradient(g.topLeft(), g.bottomRight())
    rim.setColorAt(0.0, theme.with_alpha("#FFFFFF", round(70 * theme.opt("highlight"))))
    rim.setColorAt(0.35, theme.with_alpha("#FFFFFF", 0))
    rim.setColorAt(0.75, theme.with_alpha("#FFFFFF", 0))
    rim.setColorAt(1.0, theme.with_alpha("#FFFFFF", round(26 * theme.opt("highlight"))))
    painter.setPen(QPen(QBrush(rim), 1.5))
    inset = 1.75
    painter.drawRoundedRect(g.adjusted(inset, inset, -inset, -inset), max(0.0, radius - inset),
                            max(0.0, radius - inset))


def paint_light(painter, rect, radius, point, strength):
    """v0.67.0: a soft light under the pointer – the surface answers where it is touched."""
    if strength <= 0:
        return
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    light = QRadialGradient(point, 140.0)
    light.setColorAt(0.0, theme.with_alpha("#FFFFFF", round(30 * strength)))
    light.setColorAt(1.0, theme.with_alpha("#FFFFFF", 0))
    painter.save()
    painter.setRenderHint(QPainter.Antialiasing)
    painter.fillPath(path, QBrush(light))
    painter.restore()


def _on_start_page(widget):
    w = widget
    while w is not None:
        if type(w).__name__ == "HomeView":
            return True
        w = w.parentWidget()
    return False


class GlassFrame(QFrame):
    """A QFrame that paints itself as a surface: matte for content (cards, columns, tiles), glass
    for the navigation layer – pass `glass=True` (popovers, the floating greeting, toasts, the lock
    card). v0.66.0 (Apple-Design-Recherche P4): glass only where things float over content."""

    def __init__(self, parent=None, radius=None, tint=None, shadow=True, glass=False):
        super().__init__(parent)
        self.setObjectName("glassCard")
        self.glass = glass
        self._own_radius = radius                # None = the style's radius (can change live)
        self._tint = tint
        self._glow = False
        self._shadow = shadow
        self._behind = None
        self._hover = 0.0
        self._hoverable = False
        self.shimmer_always = False             # start/lock screen: the edge light never stops
        self.wash = None                        # v0.65.1: a colour that lights the card from the top left
        self.wash_strength = 1.0                # pages with many cards light them a little softer
        # v0.67.0: a light follows the pointer (clickable cards and floating glass), and floating
        # glass materializes – its bending and shine build up instead of a plain fade
        self._light_pos = None
        self._lit = 0.0
        self._light_timer = None
        self._mat = 1.0
        self._pressed = False

    def set_hoverable(self, on=True):
        """Light up softly under the mouse (for things that can be clicked)."""
        self._hoverable = on

    def _set_hover(self, value):
        self._hover = value
        self.update()

    def _lights(self):
        # v0.67.4: only the cards of the start page (Home) light up under the pointer; the
        # developer found it too much everywhere else
        return self._hoverable and not theme.GLASS_FLAT and _on_start_page(self)

    def _set_lit(self, value):
        self._lit = value
        self.update()

    def _follow_pointer(self):
        """Glide the light towards the pointer (a critically damped follow, no overshoot)."""
        try:
            target = QPointF(self.mapFromGlobal(QCursor.pos()))
        except RuntimeError:
            return
        if self._light_pos is None:
            self._light_pos = target
        else:
            gap = target - self._light_pos
            if abs(gap.x()) + abs(gap.y()) < 0.3:
                if not self._lit and self._light_timer is not None:
                    self._light_timer.stop()
                return                                   # resting: no repaint
            k = 1.0 if motion.fades_only() else 0.3
            self._light_pos = self._light_pos + gap * k
        self.update()
        if not self._lit and self._light_timer is not None:
            self._light_timer.stop()

    def enterEvent(self, event):
        super().enterEvent(event)
        live.hover_enter(self)
        if self._hoverable:
            motion.animate(self, "hover", self._hover, 1.0, motion.HOVER_MS, self._set_hover)
        if self._lights():
            self._light_pos = None
            if self._light_timer is None:
                self._light_timer = QTimer(self)
                self._light_timer.setInterval(16)
                self._light_timer.timeout.connect(self._follow_pointer)
            self._follow_pointer()
            self._light_timer.start()
            motion.animate(self, "lit", self._lit, 1.0, motion.HOVER_MS, self._set_lit)

    def leaveEvent(self, event):
        super().leaveEvent(event)
        live.hover_leave(self)
        if self._hover:
            motion.animate(self, "hover", self._hover, 0.0, motion.LEAVE_MS, self._set_hover)
        if self._lit:
            motion.animate(self, "lit", self._lit, 0.0, motion.LEAVE_MS, self._set_lit)

    # a press gives way a little, the release lets go again
    def mousePressEvent(self, event):
        self._pressed = True
        self.update()
        if self._hoverable:
            motion.animate(self, "hover", self._hover, 0.35, motion.PRESS_MS, self._set_hover)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._pressed = False
        self.update()
        if self._hoverable:
            target = 1.0 if self.underMouse() else 0.0
            motion.animate(self, "hover", self._hover, target, motion.PRESS_MS, self._set_hover)
        super().mouseReleaseEvent(event)

    @property
    def _radius(self):
        return theme.GLASS_RADIUS if self._own_radius is None else self._own_radius

    def capture_behind(self, source, rect):
        """Floating glass: blur what `source` shows inside `rect` (source coords) once,
        and use it as this panel's background until the next capture. Call it while
        this panel is hidden, so it isn't part of its own picture."""
        self._behind = blur_pixmap(source.grab(rect), factor=14)
        self.update()

    def set_tint(self, tint):
        self._tint = tint
        self.update()

    def set_glow(self, on):
        self._glow = on
        self.update()

    def set_wash(self, color, strength=1.0):
        """Light the card in its own colour (Apple's widgets: each kind of thing has a colour)."""
        self.wash = QColor(color) if color else None
        self.wash_strength = strength
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        if self._mat < 1.0:
            painter.setOpacity(max(0.0, min(1.0, 0.2 + self._mat * 2.0)))   # opacity only at the very start
        paint_glass(painter, self, radius=self._radius, tint=self._tint,
                    glow=self._glow, shadow=self._shadow, behind=self._behind,
                    matte=not self.glass and self._behind is None, lens=self._mat)
        if self.wash is not None:
            m = theme.GLASS_SHADOW_PX if self._shadow or self._glow else 0
            area = max(1, self.width() * self.height())
            softer = min(1.0, (460 * 460 / area) ** 0.5)       # a big panel would turn into a colour field
            paint_wash(painter, QRectF(self.rect()).adjusted(m, m, -m, -m), self._radius, self.wash,
                       self.wash_strength * softer * (1 + 0.6 * self._hover))   # v0.65.5: lights up under the mouse
        if self._hover:
            m = theme.GLASS_SHADOW_PX if self._shadow or self._glow else 0
            painter.setPen(QPen(theme.ink(int(70 * self._hover)), 1))
            painter.setBrush(theme.ink(int(12 * self._hover)))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(m + .5, m + .5, -m - .5, -m - .5),
                                    self._radius, self._radius)
        if self._lit and self._light_pos is not None:
            m = theme.GLASS_SHADOW_PX if self._shadow or self._glow else 0
            press = 1.7 if self._pressed else 1.0
            paint_light(painter, QRectF(self.rect()).adjusted(m, m, -m, -m), self._radius, self._light_pos,
                        self._lit * press)
        strength = live.shimmer_strength(self)
        if strength:
            m = theme.GLASS_SHADOW_PX if self._shadow or self._glow else 0
            live.paint_shimmer(painter, QRectF(self.rect()).adjusted(m, m, -m, -m), self._radius, strength)

    def _set_mat(self, value):
        self._mat = value
        self.update()

    def materialize(self):
        """Floating glass appears by gathering its glass: bending and shine build up with a spring."""
        if not self.glass or motion.fades_only() or theme.GLASS_FLAT:
            self._mat = 1.0
            return
        self._mat = 0.0
        motion.animate(self, "mat", 0.0, 1.0, motion.DIALOG_MS, self._set_mat)

    def showEvent(self, event):
        super().showEvent(event)
        if self.glass and not event.spontaneous():
            self.materialize()
        if self.shimmer_always:
            live.shimmer().set(self, 1.0)

    def hideEvent(self, event):
        super().hideEvent(event)
        live.shimmer().set(self, 0.0)
