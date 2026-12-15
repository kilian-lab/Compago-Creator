"""Compago theme – "Liquid Glass": black/grey base, ONE white accent, frosted glass surfaces.

All colours, glass settings, fonts and the Qt stylesheet live here, so the whole app
(onboarding, Home, features, dialogs) changes together. The painting of glass panels
lives in ui/glass.py and reads its numbers from here.

Rule of thumb: the accent (white) is only used for focus, active and highlighted things.
"""

import re

from PySide6.QtGui import QColor

from . import appearance as _appearance
from . import appearance_options as _options
from . import fonts as _fonts

# Appearance overrides (ui/appearance.py). Empty = the original Liquid Glass look.
# appearance.apply() fills them and reloads this module, so every token below and the
# whole stylesheet are rebuilt from one place.
_T = dict(_appearance.CURRENT)
_GLASS = float(_T.get("glass", 1.0))        # strength of every glass tint
_LINES = float(_T.get("lines", 1.0))        # strength of control borders (high contrast)


# a style may bring its own fine-tuning (Matt-Glas: no shine); the user's own values win
_O = {**_options.DEFAULTS, **_T.get("preset_options", {}), **_T.get("options", {})}


def opt(key):
    """A fine-tuning value (appearance_options.py)."""
    return _O[key]


def _a(alpha, factor=None):
    """Scale an alpha value by the glass strength, clamped to 0..255."""
    return int(max(0, min(255, round(alpha * (_GLASS if factor is None else factor)))))


def _rgb(hex_color):
    return ", ".join(str(int(hex_color[i:i + 2], 16)) for i in (1, 3, 5))


# --- Palette (hex strings, used in the stylesheet) ------------------------
BG_HEX = _T.get("bg", "#020203")          # backdrop base (behind all glass): almost black
PANEL_HEX = _T.get("panel", "#121214")       # solid fallback for separate windows (dialogs, menus)
RAISED_HEX = _T.get("raised", "#18181B")
BRIGHT_HEX = _T.get("bright", "#FFFFFF")     # the brightest text/edges (selected, hovered, titles)
TEXT_HEX = _T.get("text", "#E7E7EA")        # main text (contrast ≥ 4.5 on glass, tested)
MUTED_HEX = _T.get("muted", "#9A9AA2")       # secondary text
LABEL_HEX = _T.get("label", "#8E8E96")       # small section labels (≥ 4.5:1 on glass, v0.66.0)
TINY_HEX = _T.get("tiny", "#8E8E98")        # tiny status text (≥ 4.5:1 on glass, v0.66.0)
DIM_HEX = _T.get("dim", "#62626A")         # hints, done items
SECONDARY_HEX = opt("secondary") or "#8A8A92"   # second data colour (e.g. RAM ring)
TRACK_HEX = _T.get("track", "#26262B")       # empty part of ring gauges
ACCENT_HEX = _T.get("accent", "#EDEDF0")      # the one accent colour (white by default)
ACCENT_RGB = _rgb(ACCENT_HEX)
WARN_HEX = opt("warn") or "#C9706B"        # muted red-grey for warnings (e.g. low disk space)
ERROR_HEX = "#FF5A5F"       # empty-field flash
# the Compago wordmark: IBM Plex Mono Medium in Figma; Windows fallbacks if it is not installed
BRAND_FAMILY = '"IBM Plex Mono", "Cascadia Mono", "JetBrains Mono", Consolas, monospace'
MONO_FAMILY = (f'"{opt("mono")}", ' if opt("mono") else '') + '"Geist Mono", "JetBrains Mono", Consolas, monospace'
TALLY_HEX = "#FF453A"            # v0.68: the red tally light – "now" (playhead, today in the calendar)
MONO = "Geist Mono"                 # v0.68: the timecode voice (dates, times, counts), bundled

# Glass in the stylesheet (controls): translucent white on top of a glass panel
_BTN, _HOV = _rgb(opt("button") or "#FFFFFF"), _rgb(opt("hover") or "#FFFFFF")
_BRD = _rgb(opt("border") or "#FFFFFF")
GLASS_CTRL = f"rgba({_BTN}, {_a(60 if opt('button') else 14)})"         # inputs, chips, secondary buttons
GLASS_CTRL_HOVER = f"rgba({_HOV}, {_a(70 if opt('hover') else 26)})"
GLASS_LINE = f"rgba({_BRD}, {_a(36 * opt('edge'), _LINES)})"         # control borders
GLASS_LINE_STRONG = f"rgba({_BRD}, {_a(70 * opt('edge'), _LINES)})"
GLASS_DIVIDER = f"rgba({_BRD}, {_a(18, _LINES)})"
FROSTED_WHITE = _T.get("primary", "rgba(240, 240, 244, 228)")     # primary buttons: bright frosted white
FROSTED_WHITE_HOVER = _T.get("primary_hover", "rgba(255, 255, 255, 245)")
FROSTED_WHITE_PRESSED = _T.get("primary_pressed", "rgba(210, 210, 216, 230)")
MENU_BG = _T.get("menu", "rgba(24, 24, 28, 250)")                  # menus, dropdown lists (own windows)
DIALOG_TOP, DIALOG_BOTTOM = _T.get("dialog_top", "#1A1A1E"), _T.get("dialog_bottom", "#0E0E10")
TOOLTIP_LINE = _T.get("tooltip_line", "#3A3A40")

# --- The same colours as QColor (used by QPainter code) -------------------
BG = QColor(BG_HEX)
BASE = BG
PANEL = QColor(PANEL_HEX)
# v0.66.0 (P4): content cards are matte – the panel colour, under the style's faint tint (on the
# dark styles that gives about #262628, the surface every contrast check here is made against)
MATTE = QColor(PANEL_HEX)
TEXT = QColor(TEXT_HEX)
MUTED = QColor(MUTED_HEX)
DIM = QColor(DIM_HEX)
ACCENT = QColor(ACCENT_HEX)
SECONDARY = QColor(SECONDARY_HEX)
TRACK = QColor(TRACK_HEX)
BORDER = QColor(255, 255, 255, 28)


def with_alpha(color, alpha):
    c = QColor(color)
    c.setAlpha(alpha)
    return c


# Phase 54 (developer: "add an grey/white design choice too"): a light base turns every faint
# white line and hover (made for dark glass) into a faint dark one
LIGHT = QColor(BG_HEX).lightnessF() > 0.5
INK_RGB = (22, 24, 28)


def ink(alpha):
    """A faint line or fill that shows on the base: white on dark styles, dark on light ones."""
    if LIGHT:
        return QColor(*INK_RGB, min(255, round(alpha * 0.6)))
    return QColor(255, 255, 255, alpha)


# --- Backdrop: the dark scene the glass "refracts" -------------------------
# Large, very soft light blobs (alpha = strength) drifting slowly, plus one accent glow.
# Since 2026-11-29 (a reference screenshot): a much darker, almost black scene –
# the light blobs are only a faint haze, the dot grid carries the texture.
BACKDROP_BLOBS = [
    with_alpha("#FFFFFF", 9),       # faint cool white
    with_alpha("#9AA3B5", 12),      # cool grey-blue
    with_alpha("#6E6E78", 18),      # grey
    with_alpha("#C8D2E6", 8),       # pale cool light
    with_alpha(ACCENT_HEX, 6),      # the accent glow
]
if _T.get("blobs"):                 # a preset's own scene: "#RRGGBB:alpha" or "accent:alpha"
    BACKDROP_BLOBS = [with_alpha(ACCENT_HEX if c.split(":")[0] == "accent" else c.split(":")[0],
                                 int(c.split(":")[1])) for c in _T["blobs"]]
BACKDROP_ANIMATED = bool(_T.get("animated", True))   # off: a still scene (less CPU, calmer)
REDUCED_MOTION = bool(_T.get("reduced_motion", False))
BACKDROP_FPS = 8                    # feature pages (Phase 33: they drift too; measured ~8–10 % CPU)
BACKDROP_FPS_HOME = 12
BACKDROP_FPS_START = 20             # start and lock screen: one card – smooth, measured ~15 % CPU at 1600×960
                                    # that 5 frames/s look smooth – and each frame repaints
                                    # the whole window (measured: 12 fps ≈ 3.4 % CPU)
BACKDROP_DOT = with_alpha(_T.get("dot_color", "#FFFFFF"), int(_T.get("dots", 20)))   # faint dot grid – visible around glass,
BACKDROP_DOT_SPACING = 26                  # blurred away behind it (frosted effect)
BLUR_FACTOR = int(_T.get("blur", 10))  # blur: render at 1/10 size, scale up smoothly

# --- Glass panels (ui/glass.py) --------------------------------------------
ROUND = float(opt("round"))                     # Phase 53: rounder corners everywhere
# the card slider is an exact pixel value; left at its default, the cards follow the rounding.
# v0.66.0 (P5): medium – cards 22 px, the window 16 px (was 30 and 22)
CARD_RADIUS_BASE, WINDOW_RADIUS_BASE = 16, 12
GLASS_RADIUS = opt("radius") if opt("radius") != _options.DEFAULTS["radius"] else round(CARD_RADIUS_BASE * ROUND)
# Matt-Glas: the window lets the desktop shimmer through (only where Windows can blur it,
# see titlebar.see_through_supported; MainWindow decides once at start)
# Windows "Transparenzeffekte" off (v0.66.0, P4): the glass turns milky like the system's own
from ..system import desktop as _desktop
SYSTEM_TRANSPARENCY = _desktop.transparency_enabled()
SEE_THROUGH = bool(_T.get("see_through", False)) and SYSTEM_TRANSPARENCY
# Phase 53c (developer: "bitte runde die software an sich"): the window itself, much rounder
# than the small Windows 11 corner (8 px). 0 = square (the user wants sharp corners).
WINDOW_RADIUS = round(WINDOW_RADIUS_BASE * ROUND) if ROUND >= 1.0 else 0
SEE_THROUGH_ALPHA = 150                         # how much of the own dark base stays
GLASS_FLAT = not opt("glass_on") or not SYSTEM_TRANSPARENCY       # flat panels instead of glass
CARD_HEX, EDGE_HEX = opt("card") or "#FFFFFF", opt("border") or "#FFFFFF"
_TINT = 2.2 if opt("card") else 1.0               # a colour needs a little more to be seen
GLASS_TINT = with_alpha(CARD_HEX, _a(15 * _TINT))          # ≈ 0.06
GLASS_TINT_STRONG = with_alpha(CARD_HEX, _a(22 * _TINT))   # floating things: greeting, dropdown
GLASS_TINT_ACTIVE = with_alpha(CARD_HEX, _a(30 * _TINT))   # active workspace card
GLASS_TINT_SUBTLE = with_alpha(CARD_HEX, _a(8 * _TINT))    # glass inside glass (pipeline columns)
GLASS_EDGE_TOP = with_alpha(EDGE_HEX, _a(90 * opt("edge"), max(_GLASS, _LINES)))      # border gradient: top-left ≈ 0.35 …
GLASS_EDGE_BOTTOM = with_alpha(EDGE_HEX, _a(15 * opt("edge"), max(_GLASS, _LINES)))   # … to bottom-right ≈ 0.06
GLASS_SPECULAR = with_alpha("#FFFFFF", min(255, round(40 * opt("highlight"))))      # top inner highlight ≈ 0.16 → 0
GLASS_SHADOW = with_alpha("#000000", min(255, round(70 * opt("shadow"))))        # soft outer shadow (inside the margin)
GLASS_SHADOW_PX = 4
GLASS_GLOW = with_alpha(ACCENT_HEX, 70)         # white edge glow (active card)

# --- Fonts ---------------------------------------------------------------
FONT_FAMILY = (f'"{opt("font")}", ' if opt("font") else '') + '"Segoe UI", "Helvetica Neue", Arial, sans-serif'
DENSITY = {"compact": 0.6, "normal": 1.0, "comfortable": 1.25}[opt("density")]
MOTION_SPEED, MOTION_AMOUNT = opt("speed"), opt("amount")

# graph colours the user changed (kind -> hex)
GRAPH_COLORS = {k: opt(f"graph_{k}") for k in ("note", "project", "task") if opt(f"graph_{k}")}
GRAPH_EDGE_HEX = opt("graph_edge") or "#FFFFFF"

# --- Type scale (v0.66.0, Apple-Design-Recherche P1) ---------------------------------------
# Named sizes modelled on Apple's text styles, in pixels for Windows (Windows text looks smaller
# than macOS points at 100 %). Every font size in the stylesheet and in QPainter code comes from
# here. New hierarchy only through the weight ("emphasized"), never through a new size. Nothing is
# smaller than MIN_PX. Unbounded only on `display`. Monocraft keeps its own 9/18/27 px grid.
TYPE = {
    # name           px  line  weight  emphasized
    "display":      (40, 44, 400, 600),       # Unbounded: start screen, big brand moments
    "large_title":  (30, 36, 500, 600),       # page titles
    "title1":       (24, 30, 500, 600),
    "title2":       (19, 24, 500, 600),
    "title3":       (16, 21, 500, 600),       # card and section titles
    "headline":     (14, 19, 500, 600),
    "body":         (14, 20, 400, 500),       # running text, buttons, fields
    "callout":      (13, 18, 400, 500),
    "subhead":      (12, 16, 400, 500),
    "caption":      (11, 14, 500, 600),       # the smallest text there is
}
NUMERAL = {"focus_clock": 54, "lock_clock": 76}     # clocks are pictures of numbers, not text styles
MIN_PX = 11


def px(name):
    """The pixel size of a text style ("body" -> 14)."""
    return TYPE[name][0]


def line_px(name):
    """Line height of a text style; three lines or more get 2 px extra (QPainter text, rich text)."""
    return TYPE[name][1]


def weight(name, emphasized=False):
    return TYPE[name][3 if emphasized else 2]


def style_for(size):
    """The text style a pixel size belongs to (the nearest; ties go to the smaller, then the lighter)."""
    return min(TYPE, key=lambda n: (abs(TYPE[n][0] - size), TYPE[n][0], TYPE[n][2]))


# --- Tracking (P1): letter spacing by size -------------------------------------------------
# Geist has no optical size axis, so small text is opened up and big text tightened by hand.
# v0.68 (Senior-Designer-Handbuch, Kap. 8): never negative up to 14 px. The SF-Pro values we had
# (13 px -0.08, 14 px -0.15) made running text muddy under ClearType; tightening starts at 16 px.
# Values in pixels (QFont.AbsoluteSpacing); sizes between two points are interpolated.
TRACKING = ((11, 0.1), (12, 0.05), (14, 0.0), (16, -0.1), (19, -0.25), (24, -0.4),
            (30, -0.5), (40, -0.6))
TRACKED_FAMILIES = ("Geist", "Inter")


def tracking(size, family=None):
    """Letter spacing in px for `size` px text in `family` (the UI font by default)."""
    family = opt("font") if family is None else family
    if not family or not any(family.startswith(f) for f in TRACKED_FAMILIES):
        return 0.0
    if size <= TRACKING[0][0]:
        return TRACKING[0][1]
    if size >= TRACKING[-1][0]:
        return round(-0.015 * size, 2)
    for (a, ta), (b, tb) in zip(TRACKING, TRACKING[1:]):
        if a <= size <= b:
            return round(ta + (tb - ta) * (size - a) / (b - a), 2)
    return 0.0


def font(name, emphasized=False, weight_=None, tabular=False, family=None, base=None):
    """A QFont in a text style, with its tracking – for QPainter code and widgets without a rule.
    `base` (e.g. widget.font()) keeps that font's family; otherwise the UI font is used."""
    from PySide6.QtGui import QFont
    size = px(name)
    f = QFont(base) if base is not None else QFont()
    first = family or (base.family() if base is not None else opt("font"))
    if family is None and name == "display" and opt("heading_font"):
        first = opt("heading_font")
    if family or base is None or first != f.family():
        if first:
            f.setFamilies([first, "Segoe UI"])
    f.setPixelSize(font_px(size))
    f.setWeight(QFont.Weight(weight_ or weight(name, emphasized)))
    spacing = tracking(size, first or "")
    if spacing:
        f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
    return tabular_figures(f) if tabular else f


def tabular_figures(f):
    """P6: figures of equal width (OpenType `tnum`), so a number that counts up does not jitter.
    Geist has `tnum`; fonts without it simply ignore the feature."""
    from PySide6.QtGui import QFont
    try:
        f.setFeature(QFont.Tag("tnum"), 1)
    except (AttributeError, TypeError):          # Qt older than 6.7
        pass
    return f


def tabular(widget):
    """Turn on tabular figures for a widget (KPI numbers). Survives the stylesheet's font size."""
    widget.setFont(tabular_figures(widget.font()))
    widget.setProperty("tabular", True)
    return widget


# --- Corner radii (P5): concentric ----------------------------------------------------------
# One base: the window. Everything inside is the radius of its container minus the gap to it,
# so curves run parallel (Apple's concentric corners). Maximized and full screen windows are
# square (glass.window_radius). Windows 11 itself uses 8 px windows and 4 px controls; Compago
# stays a little rounder but medium (Apple itself went back from 26 to 20 pt in macOS 27).
def concentric(outer, padding, minimum=4):
    """The radius of something that sits `padding` px inside a shape with radius `outer`."""
    return max(minimum, round(outer - padding))

# --- Stylesheet ----------------------------------------------------------
STYLESHEET = f"""
QWidget {{
    font-family: {FONT_FAMILY};
    color: {TEXT_HEX};
}}

/* ===================== welcome / onboarding ===================== */
QLabel#wordmark {{
    font-size: {px("display")}px;
    font-weight: 300;
    letter-spacing: 2px;
    color: {BRIGHT_HEX};
}}
QLabel#subtitle, QLabel#subgreeting {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QLabel#greeting {{
    font-size: {px("title2")}px;
    font-weight: 400;
}}
QLabel#step {{
    font-size: {px("subhead")}px;
    color: {LABEL_HEX};
}}
QLabel#question {{
    font-size: {px("title2")}px;
    font-weight: 400;
}}
QLabel#summaryKey {{
    font-size: {px("subhead")}px;
    color: {MUTED_HEX};
}}
QLabel#summaryValue {{
    font-size: {px("body")}px;
}}
QLabel#status {{
    font-size: {px("headline")}px;
    font-weight: 600;
    color: {ACCENT_HEX};
}}
/* ===== first start (v0.64.2): dot field left, a plain column right ===== */
QWidget#startPage {{
    background: {BG_HEX};
}}
QLabel#brandSmall {{
    font-family: {BRAND_FAMILY};
    font-size: 17px;
    font-weight: 500;
    color: {TEXT_HEX};
}}
QLabel#startTitle {{                  /* display level: the start screen (Unbounded in Compago Salbei) */
    font-family: "Segoe UI Variable Display", "Segoe UI";
    font-size: {px("display")}px;
    font-weight: {weight("display")};
    color: {TEXT_HEX};
}}
QWidget#startPanel QLabel#subtitle, QWidget#startPanel QLabel#subgreeting {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QWidget#startPanel QLabel#question, QWidget#startPanel QLabel#greeting {{
    font-size: {px("title1")}px;
    font-weight: 500;
}}
QWidget#startPanel QLabel#step {{
    font-size: {px("subhead")}px;
    color: {LABEL_HEX};
}}
QLabel#fieldLabel {{
    font-size: {px("callout")}px;
    font-weight: 500;
    color: {TEXT_HEX};
}}
QWidget#startPanel QLineEdit, QWidget#startPanel QPlainTextEdit {{   /* v0.64.4 unslop: controls radius 10, 44 tall */
    background: rgba(255, 255, 255, 9);
    border: 1px solid rgba(255, 255, 255, 18);
    border-radius: 12px;
    padding: 0 14px;
    min-height: 42px;
    font-size: {px("body")}px;
}}
QWidget#startPanel QPlainTextEdit {{
    padding: 10px 14px;
}}
QWidget#startPanel QLineEdit:focus, QWidget#startPanel QPlainTextEdit:focus {{
    border: 1px solid rgba({ACCENT_RGB}, 150);
}}
QPushButton#startPrimary {{              /* a soft light from the top, the accent below */
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {BRIGHT_HEX}, stop:0.08 {ACCENT_HEX}, stop:1 rgba({ACCENT_RGB}, 215));
    border: none;
    border-radius: 12px;
    min-height: 48px;
    padding: 0 20px;
    font-size: {px("headline")}px;
    font-weight: 600;
    color: {BG_HEX};
}}
QPushButton#startPrimary:hover {{
    background: rgba({ACCENT_RGB}, 220);
}}
QPushButton#startPrimary:disabled {{
    background: rgba({ACCENT_RGB}, 90);
}}
QWidget#startPanel QPushButton#chip {{
    border-radius: 10px;
}}
QComboBox#startLanguage {{
    background: transparent;
    border: none;
    color: {MUTED_HEX};
    font-size: {px("callout")}px;
    padding: 4px 8px;
}}
QComboBox#startLanguage:hover {{
    color: {TEXT_HEX};
}}
QLabel#startFoot {{
    font-size: {px("subhead")}px;
    color: {DIM_HEX};
}}

/* glass inputs: translucent fill, faint inner shadow (top line), brighter border on focus */
QLineEdit, QPlainTextEdit {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 rgba(0, 0, 0, 40), stop:0.25 {GLASS_CTRL}, stop:1 {GLASS_CTRL});
    border: 1px solid {GLASS_LINE};
    border-radius: 14px;
    padding: 9px 14px;
    font-size: {px("body")}px;
    color: {TEXT_HEX};
    selection-background-color: rgba({ACCENT_RGB}, 200);
    selection-color: {BG_HEX};
}}
QPlainTextEdit {{
    padding: 6px 10px;
    font-size: {px("body")}px;
}}
QLineEdit:focus, QPlainTextEdit:focus {{
    border: 1px solid rgba({ACCENT_RGB}, 190);
    background: rgba(255, 255, 255, 22);
}}
QLineEdit[error="true"], QPlainTextEdit[error="true"] {{
    border: 1px solid {ERROR_HEX};
}}

/* primary buttons: pill-shaped, bright frosted white with dark text */
QPushButton {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 {FROSTED_WHITE_HOVER}, stop:1 {FROSTED_WHITE});
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 19px;
    padding: 9px 0;
    font-size: {px("headline")}px;           /* buttons: body size, semibold (P1) */
    font-weight: 600;
    color: {BG_HEX};
}}
QPushButton:hover {{
    background: {FROSTED_WHITE_HOVER};
}}
QPushButton:pressed {{
    background: {FROSTED_WHITE_PRESSED};
}}
QPushButton:disabled {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE};
    color: {DIM_HEX};
}}

/* quick-choice chips: glass pills */
QPushButton#chip {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE};
    border-radius: 14px;
    padding: 5px 0;
    font-size: {px("callout")}px;
    font-weight: 400;
    color: {TEXT_HEX};
}}
QPushButton#chip:hover {{
    background: {GLASS_CTRL_HOVER};
}}
QPushButton#chip:checked {{
    background: rgba({ACCENT_RGB}, 46);
    border: 1px solid rgba({ACCENT_RGB}, 200);
    color: {BRIGHT_HEX};
}}
QPushButton#chip[glide="true"], QPushButton#chip[glide="true"]:checked {{   /* the pill slides under it */
    background: transparent;
    border: 1px solid transparent;
}}
QPushButton#chip[glide="true"]:hover {{
    background: {GLASS_CTRL};
}}

/* plain text buttons such as "Zurück" */
QPushButton#textButton {{
    background: transparent;
    border: none;
    padding: 6px 4px;
    font-size: {px("callout")}px;
    font-weight: 400;
    color: {MUTED_HEX};
}}
QPushButton#textButton:hover {{
    color: {TEXT_HEX};
}}

/* ===================== app shell ===================== */
QWidget#dashboard {{
    background: transparent;          /* the glass backdrop shows through */
}}
QFrame#rail {{
    background: transparent;          /* the rail paints itself as a glass capsule */
    border: none;
}}
QLabel#logo {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 rgba(255, 255, 255, 245), stop:1 rgba(220, 220, 226, 230));
    color: {BG_HEX};
    border-radius: 13px;
    font-size: {px("title2")}px;
    font-weight: 500;
}}
QPushButton#railButton {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 14px;
    padding: 0;
    font-size: {px("title2")}px;
    font-weight: 400;
    color: {MUTED_HEX};
}}
QPushButton#railButton[wide="true"] {{    /* v0.65.6: icon and name, like the Finder sidebar */
    text-align: left;
    padding-left: 9px;                      /* v0.67.8: measured: the icon lands on its narrow pixel */
    font-size: {px("callout")}px;
    color: {TEXT_HEX};
}}
QPushButton#railButton[wide="true"]:checked {{
    font-weight: 600;
}}
QLabel#railSection {{
    font-size: {px("caption")}px;
    font-weight: 600;
    color: {MUTED_HEX};
    padding: 10px 0 2px 12px;
    background: transparent;
}}
QPushButton#railToggle {{
    background: transparent;
    border: none;
    border-radius: 10px;
}}
QPushButton#railToggle:hover {{
    background: rgba(255, 255, 255, 14);
}}
QPushButton#railButton:hover {{          /* v0.67.11: the rail paints its own soft hover capsule */
    background: transparent;
}}
QPushButton#railButton:checked {{        /* the lit pill behind it is painted by the rail (it glides) */
    background: transparent;
    border: 1px solid transparent;
}}
QPushButton#avatar {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE};
    border-radius: 18px;
    padding: 0;
    font-size: {px("headline")}px;
    font-weight: 600;
    color: {TEXT_HEX};
}}
QPushButton#avatar:hover {{
    border: 1px solid rgba({ACCENT_RGB}, 190);
}}
QPushButton#avatar[active="true"] {{       /* Einstellungen is open */
    border: 2px solid {ACCENT_HEX};
}}

QLabel#pageTitle {{
    font-size: {px("large_title")}px;
    font-weight: 500;
}}
QLabel#hello {{
    font-size: {px("large_title")}px;
    font-weight: 300;
}}
QLabel#lockClock {{                 /* big time above the lock card */
    font-size: {NUMERAL["lock_clock"]}px;
    font-weight: 200;
    color: {TEXT_HEX};
}}
QLabel#lockDate {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QLabel#brandTagline {{              /* v0.64.0: "The app grows with you" */
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QLabel#chartLabel {{                /* shared charts (widgets/charts.py): label · figure · change */
    font-size: {px("callout")}px;
    color: {MUTED_HEX};
}}
QLabel#chartFigure {{
    font-size: {px("large_title")}px;
    font-weight: 500;
    color: {BRIGHT_HEX if not LIGHT else TEXT_HEX};
}}
QLabel#chartChange {{
    font-size: {px("subhead")}px;
    color: {MUTED_HEX};
}}
QLabel#chartChange[trend="up"] {{ color: {"#2E8B57" if LIGHT else "#6FCF97"}; }}
QLabel#chartChange[trend="down"] {{ color: {"#B5473F" if LIGHT else "#E5847E"}; }}
QLabel#lockDate[dots="true"] {{      /* caption under the dot-matrix clock */
    font-family: {FONT_FAMILY if _fonts.grid(opt("font")) else MONO_FAMILY};
    font-size: {px("callout")}px;
    letter-spacing: 1px;
}}
QLabel#muted {{
    font-size: {px("callout")}px;
    color: {MUTED_HEX};
}}
QLabel#dim {{
    font-size: {px("callout")}px;
    color: {DIM_HEX};
}}
QLabel#versionTag {{               /* v0.54.2: the version, small, bottom right of the window */
    font-size: {px("caption")}px;
    color: {DIM_HEX};
    background: transparent;
}}

/* glass panels paint themselves (ui/glass.py); the stylesheet keeps them clear */
QFrame#card, QFrame#workspaceCard, QFrame#greetingCard, QFrame#stageColumn,
QFrame#glassCard, QFrame#commandPopup {{
    background: transparent;
    border: none;
}}
QLabel#cardTitle {{                /* Apple-style widget title (title3), sentence case */
    font-size: {px("title3")}px;
    font-weight: 600;
    color: {TEXT_HEX};
}}
QLabel#bigMuted {{
    font-size: {px("title3")}px;
    font-weight: 300;
    color: {MUTED_HEX};
}}

/* pipeline */
QLabel#stageTitle {{
    font-size: {px("subhead")}px;
    font-weight: 500;
    color: {TEXT_HEX};
}}
QLabel#stageCount {{                  /* v0.68: counts in the timecode voice */
    font-family: {MONO_FAMILY};
    font-size: {px("subhead")}px;
    color: {TINY_HEX};
}}
QLabel#contentCard {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 rgba(255, 255, 255, 24), stop:1 rgba(255, 255, 255, 12));
    border: 1px solid {GLASS_LINE};
    border-radius: 12px;
    padding: 8px 10px;
    font-size: {px("callout")}px;
}}
QLabel#contentCard:hover {{
    border: 1px solid rgba({ACCENT_RGB}, 170);
}}

/* small round buttons, e.g. "+" */
QPushButton#iconButton {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE};
    border-radius: 12px;
    padding: 0;
    font-size: {px("body")}px;
    font-weight: 400;
    color: {TEXT_HEX};
}}
QPushButton#iconButton:hover {{
    background: {GLASS_CTRL_HOVER};
    border: 1px solid rgba({ACCENT_RGB}, 170);
}}
/* secondary buttons: clear glass with a light border */
QPushButton#ghostButton {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE_STRONG};
    border-radius: 14px;
    padding: 6px 14px;
    font-size: {px("callout")}px;
    font-weight: 400;
    color: {TEXT_HEX};
}}
QPushButton#ghostButton:hover {{
    background: {GLASS_CTRL_HOVER};
    border: 1px solid rgba({ACCENT_RGB}, 170);
}}
QPushButton#ghostButton:disabled {{
    border: 1px solid {GLASS_LINE};
    color: {DIM_HEX};
}}
QLineEdit#inlineEdit {{
    border-radius: 12px;
    padding: 6px 10px;
    font-size: {px("callout")}px;
}}

/* quick start tiles */
QPushButton#launcher {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 rgba(255, 255, 255, 24), stop:1 rgba(255, 255, 255, 10));
    border: 1px solid {GLASS_LINE};
    border-radius: 16px;
    padding: 0;
    font-size: {px("subhead")}px;
    font-weight: 400;
    color: {TEXT_HEX};
}}
QPushButton#launcher:hover {{
    border: 1px solid rgba({ACCENT_RGB}, 170);
}}

/* tasks: glass checkboxes */
QCheckBox {{
    font-size: {px("body")}px;
    spacing: 10px;
}}
QCheckBox[done="true"] {{
    color: {DIM_HEX};
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 6px;
    border: 1px solid {GLASS_LINE_STRONG};
    background: {GLASS_CTRL};
}}
QCheckBox::indicator:checked {{
    background: {FROSTED_WHITE};
    border: 1px solid rgba(255, 255, 255, 220);
}}

/* scroll areas stay invisible; scrollbars are thin translucent glass */
QScrollArea#plain, QScrollArea#plain > QWidget > QWidget {{
    background: transparent;
    border: none;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 3px;
}}
QScrollBar::handle:vertical {{
    background: rgba(255, 255, 255, 46);
    border-radius: 3px;
    min-height: 24px;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 3px;
}}
QScrollBar::handle:horizontal {{
    background: rgba(255, 255, 255, 46);
    border-radius: 3px;
    min-width: 24px;
}}
QScrollBar::handle:hover {{
    background: rgba(255, 255, 255, 80);
}}
QScrollBar::add-line, QScrollBar::sub-line,
QScrollBar::add-page, QScrollBar::sub-page {{
    background: none;
    width: 0;
    height: 0;
}}

/* menus and dialogs are separate windows: nothing to blur, so a dark smoky panel */
QMenu {{
    background: {MENU_BG};
    border: 1px solid rgba(255, 255, 255, 40);
    border-radius: 12px;
    padding: 5px;
}}
QMenu::item {{
    padding: 7px 18px;
    border-radius: 8px;
    color: {TEXT_HEX};
}}
QMenu::item:selected {{
    background: rgba(255, 255, 255, 30);
    color: {BRIGHT_HEX};
}}
QMenu::item:disabled {{
    color: {DIM_HEX};
}}
QMenu::separator {{
    height: 1px;
    background: {GLASS_DIVIDER};
    margin: 4px 8px;
}}

QMessageBox, QInputDialog, QFileDialog, QDialog#workspaceDialog {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {DIALOG_TOP}, stop:1 {DIALOG_BOTTOM});
}}
QMessageBox QPushButton, QInputDialog QPushButton {{
    min-width: 90px;
    padding: 7px 16px;
    border-radius: 16px;
    font-size: {px("callout")}px;
}}
/* v0.66.0 (P4): one accent button per view – in a message box only the default answer is
   the accent, "Nein" / "Abbrechen" are calm glass */
QMessageBox QPushButton:!default, QInputDialog QPushButton:!default {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE_STRONG};
    font-weight: 400;
    color: {TEXT_HEX};
}}
QMessageBox QPushButton:!default:hover, QInputDialog QPushButton:!default:hover {{
    background: {GLASS_CTRL_HOVER};
}}

/* ===================== Home (Workspaces) ===================== */
QLabel#brand {{                     /* "Compago" top left on Home, in the logo's typeface */
    font-family: {BRAND_FAMILY};
    font-size: 18px;
    font-weight: 600;
    letter-spacing: -0.5px;
    color: {ACCENT_HEX};
}}
QLabel#brandName {{                 /* "Compago" under the mark (start and lock screen) */
    font-family: {BRAND_FAMILY};
    font-size: 34px;
    font-weight: 500;
    letter-spacing: -1.4px;
    color: {ACCENT_HEX};
}}
QLabel#clock {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QLineEdit#commandBar {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 rgba(255, 255, 255, 30), stop:1 rgba(255, 255, 255, 12));
    border: 1px solid rgba(255, 255, 255, 52);
    border-radius: 23px;
    padding: 0 76px 0 38px;      /* room for the ">" and the Ctrl K hint */
    font-size: {px("body")}px;
}}
QLineEdit#commandBar:focus {{
    border: 1px solid rgba({ACCENT_RGB}, 200);
    background: rgba(255, 255, 255, 30);
}}
QLabel#prompt {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QLabel#kbd {{
    font-family: {MONO_FAMILY};
    font-size: {px("caption")}px;
    color: {MUTED_HEX};
    background: rgba(255, 255, 255, 12);
    border: 1px solid rgba(255, 255, 255, 40);
    border-radius: 7px;
    padding: 1px 7px;
}}
QListWidget#commandResults {{
    background: transparent;          /* sits inside a floating glass frame */
    border: none;
    padding: 4px;
    font-size: {px("body")}px;
    outline: none;
}}
QListWidget#commandResults::item {{
    padding: 8px 12px;
    border-radius: 12px;
    color: {TEXT_HEX};
}}
QListWidget#commandResults::item:selected {{
    background: rgba(255, 255, 255, 34);
    color: {BRIGHT_HEX};
}}
QLabel#greetingSmall {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QLabel#bigQuestion {{
    font-size: {px("large_title")}px;
    font-weight: 500;
}}

QLabel#wsIcon {{                       /* v0.68: a plain tile, the symbol carries the colour */
    background: rgba(255, 255, 255, 10);
    border: none;
    border-radius: 14px;
    font-size: {px("title2")}px;
    font-weight: 500;
}}
QLabel#wsIcon[active="true"] {{
    background: {FROSTED_WHITE_HOVER};
    border: 1px solid {BRIGHT_HEX};
    color: {BG_HEX};
}}
QLabel#wsName {{
    font-size: {px("title3")}px;
    font-weight: 500;
}}
QLabel#wsItems {{
    font-size: {px("callout")}px;
    color: {MUTED_HEX};
}}
QPushButton#nextTask {{                 /* "Jetzt dran": the task itself, big and plain */
    background: transparent;
    border: none;
    text-align: left;
    padding: 2px 0;
    font-size: {px("title2")}px;
    font-weight: 500;
    color: {TEXT_HEX};
}}
QPushButton#nextTask:hover {{
    color: {BRIGHT_HEX};
}}
QPushButton#nextTask:disabled {{
    background: transparent;
    border: none;
    color: {MUTED_HEX};
}}
QLabel#wsLink {{
    font-size: {px("subhead")}px;
    color: {TEXT_HEX};
}}
QLabel#wsStatus {{
    font-size: {px("caption")}px;
    color: {TINY_HEX};
}}
QLabel#wsStatus[warn="true"] {{
    color: {WARN_HEX};
}}
QLabel#wsActive {{
    font-size: {px("subhead")}px;
    color: {MUTED_HEX};
}}
QPushButton#wsStart {{                  /* v0.68: quiet – four loud buttons in a row had no leader */
    background: transparent;
    border: 1px solid {GLASS_DIVIDER};
    border-radius: 12px;
    padding: 0;
    font-size: {px("callout")}px;
    font-weight: 500;
    color: {TEXT_HEX};
}}
QPushButton#wsStart:hover {{
    background: rgba(255, 255, 255, 12);
    border: 1px solid rgba(255, 255, 255, 40);
}}
QPushButton#wsStart[running="true"] {{  /* primary: frosted white */
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 {FROSTED_WHITE_HOVER}, stop:1 {FROSTED_WHITE});
    border: 1px solid {BRIGHT_HEX};
    color: {BG_HEX};
}}
QPushButton#moreButton {{
    background: transparent;
    border: none;
    border-radius: 13px;
    padding: 0;
    font-size: {px("title2")}px;
    font-weight: 500;
    color: {MUTED_HEX};
}}
QPushButton#moreButton:hover {{
    color: {TEXT_HEX};
    background: {GLASS_CTRL_HOVER};
}}
QPushButton#newWorkspace {{            /* v0.64.1: solid hairline – Qt draws a dashed one square under a round fill */
    background: rgba(255, 255, 255, 6);
    border: 1px solid rgba(255, 255, 255, 22);
    border-radius: {min(GLASS_RADIUS, 31)}px;
    font-size: {px("body")}px;
    font-weight: 400;
    color: {MUTED_HEX};
}}
QPushButton#newWorkspace:hover {{
    background: {GLASS_CTRL};
    border: 1px solid rgba(255, 255, 255, 40);
    color: {TEXT_HEX};
}}

/* ===================== Einstellungen (Phase 38) ===================== */
QPushButton#settingsNav {{               /* the sections on the left */
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 8px 12px;
    text-align: left;
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
QPushButton#settingsNav:hover {{
    background: {GLASS_CTRL};
    color: {TEXT_HEX};
}}
QPushButton#settingsNav:checked {{
    background: rgba({ACCENT_RGB}, 34);
    border: 1px solid rgba({ACCENT_RGB}, 90);
    color: {BRIGHT_HEX};
}}
QPushButton#settingsNav[glide="true"]:checked {{
    background: transparent;
    border: 1px solid transparent;
}}
QLabel#statValue {{                      /* big numbers in "Deine Bilanz" */
    font-size: {px("title1")}px;
    font-weight: 500;
    color: {BRIGHT_HEX};
}}
QPushButton#colorDot {{                  /* avatar colour choice */
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE};
    border-radius: 15px;
    padding: 0;
    font-size: {px("subhead")}px;
    color: {MUTED_HEX};
}}
QPushButton#colorDot:checked {{
    border: 2px solid {BRIGHT_HEX};
}}
QLabel#sectionLabel {{
    font-size: {px("title3")}px;
    font-weight: 600;
    color: {TEXT_HEX};
}}
QPushButton#stepRow {{                 /* v0.65.1: "Erste Schritte" as a list, not a wall of pills */
    background: transparent;
    border: none;
    border-radius: 10px;
    padding: 0 12px;
    min-height: 40px;
    text-align: left;
    font-size: {px("body")}px;
    font-weight: 400;
    color: {TEXT_HEX};
}}
QPushButton#stepRow:hover {{
    background: {GLASS_CTRL_HOVER};
}}
QPushButton#stepRow:disabled {{
    background: transparent;
    color: {DIM_HEX};
}}
QLabel#ringLabel {{
    font-size: {px("subhead")}px;
    color: {MUTED_HEX};
}}
QLabel#netName {{
    font-size: {px("callout")}px;
    font-weight: 600;
}}
QLabel#netSpeed {{
    font-size: {px("callout")}px;
    color: {MUTED_HEX};
}}
QLabel#netName[offline="true"] {{
    color: {DIM_HEX};
    font-weight: 400;
}}
QLabel#procName {{
    font-size: {px("callout")}px;
}}
QLabel#procValue {{
    font-size: {px("callout")}px;
    color: {MUTED_HEX};
}}
QFrame#divider {{
    background: {GLASS_DIVIDER};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}

/* startup greeting card (floating glass, painted by ui/glass.py) */
QLabel#greetingMeta {{                 /* v0.65.1: no tracking, normal case */
    font-size: {px("subhead")}px;
    font-weight: 600;
    color: {LABEL_HEX};
}}
QLabel#greetingCaps {{
    font-size: {px("title2")}px;
    font-weight: 500;
    letter-spacing: 1.5px;
    color: {BRIGHT_HEX};
}}
QLabel#greetingText {{             /* the calm greeting on the startup card */
    font-size: {px("title2")}px;
    font-weight: 400;
    color: {BRIGHT_HEX};
}}
QLabel#greetingQuote {{
    font-size: {px("body")}px;
    color: #C4C4CA;
}}
QLabel#greetingNext {{
    font-size: {px("callout")}px;
    color: {TEXT_HEX};
}}

/* workspace editor dialog */
QListWidget#itemList {{
    background: rgba(255, 255, 255, 8);
    border: 1px solid {GLASS_LINE};
    border-radius: 14px;
    padding: 4px;
    font-size: {px("callout")}px;
    outline: none;
}}
QListWidget#itemList::item {{
    padding: 6px 8px;
    border-radius: 10px;
}}
QListWidget#itemList::item:selected {{
    background: rgba(255, 255, 255, 30);
    color: {BRIGHT_HEX};
}}
QSpinBox {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE};
    border-radius: 12px;
    padding: 5px 8px;
    font-size: {px("callout")}px;
}}
QSpinBox:focus {{
    border: 1px solid rgba({ACCENT_RGB}, 190);
}}
"""


# ===================== shared entities (projects, tasks, lists, notes) =====================
STYLESHEET += f"""
QDialog#formDialog {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {DIALOG_TOP}, stop:1 {DIALOG_BOTTOM});
}}
QDialog#formDialog QPushButton {{
    min-width: 96px;
    padding: 7px 16px;
    border-radius: 16px;
    font-size: {px("callout")}px;
}}
QComboBox, QDateEdit, QTimeEdit {{
    background: {GLASS_CTRL};
    border: 1px solid {GLASS_LINE};
    border-radius: 12px;
    padding: 6px 10px;
    font-size: {px("callout")}px;
    color: {TEXT_HEX};
}}
QComboBox:focus, QDateEdit:focus, QTimeEdit:focus {{
    border: 1px solid rgba({ACCENT_RGB}, 190);
}}
QComboBox:disabled, QDateEdit:disabled {{
    color: {DIM_HEX};
}}
QComboBox::drop-down, QDateEdit::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {MENU_BG};
    border: 1px solid rgba(255, 255, 255, 40);
    selection-background-color: rgba(255, 255, 255, 30);
    color: {TEXT_HEX};
    outline: none;
}}
QCalendarWidget QWidget {{
    background: #16161A;
    color: {TEXT_HEX};
}}
QCalendarWidget QToolButton {{
    color: {TEXT_HEX};
    background: transparent;
}}

/* one row in a list of items (task, list item, note …) */
QFrame#itemRow {{
    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                stop:0 rgba(255, 255, 255, 18), stop:1 rgba(255, 255, 255, 8));
    border: 1px solid {GLASS_DIVIDER};
    border-radius: 12px;
}}
QFrame#itemRow:hover {{
    border: 1px solid rgba({ACCENT_RGB}, 120);
}}
QFrame#itemRow[selected="true"] {{
    background: rgba(255, 255, 255, 34);
    border: 1px solid rgba({ACCENT_RGB}, 170);
}}
QLabel#rowTitle {{
    font-size: {px("body")}px;
    color: {TEXT_HEX};
}}
QLabel#rowTitle[done="true"] {{
    color: {DIM_HEX};
}}
QLabel#rowMeta {{
    font-size: {px("subhead")}px;
    color: {MUTED_HEX};
}}
QLabel#chatUser {{                    /* v0.63 KI-Chat: what the creator wrote */
    font-size: {px("callout")}px;
    padding: 6px 2px 0 60px;
}}
QLabel#chatAnswer {{                  /* the assistant's answer */
    font-size: {px("callout")}px;
    color: {MUTED_HEX};
    padding: 2px 60px 2px 2px;
}}
QLabel#chatAction {{                  /* "✓ Termin eingetragen: …" */
    font-size: {px("subhead")}px;
    color: {ACCENT_HEX};
    padding: 0 60px 0 2px;
}}
QLabel#rowWarn {{
    font-size: {px("subhead")}px;
    color: {WARN_HEX};
}}
QLabel#priority {{
    font-size: {px("subhead")}px;
    font-weight: 600;
    color: {ACCENT_HEX};
}}
QLabel#bigName {{
    font-size: {px("title1")}px;
    font-weight: 500;
}}
QLabel#bodyText {{
    font-size: {px("body")}px;
    color: #C4C4CA;
}}

/* project cards */
QFrame#projectCard {{
    background: transparent;
    border: none;
}}
QProgressBar {{
    background: {TRACK_HEX};
    border: none;
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{                 /* v0.65.1: a bar that brightens toward its end */
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 rgba({ACCENT_RGB}, 150), stop:1 {BRIGHT_HEX});
    border-radius: 3px;
}}

/* list of lists, folder tree */
QListWidget#sideList, QTreeWidget#sideList {{
    background: transparent;
    border: none;
    font-size: {px("callout")}px;
    outline: none;
    color: {TEXT_HEX};
}}
QListWidget#sideList::item, QTreeWidget#sideList::item {{
    padding: 7px 10px;
    border-radius: 10px;
}}
QListWidget#sideList::item:selected, QTreeWidget#sideList::item:selected {{
    background: rgba(255, 255, 255, 30);
    color: {BRIGHT_HEX};
}}
QListWidget#sideList::item:hover, QTreeWidget#sideList::item:hover {{
    background: rgba(255, 255, 255, 14);
}}
QTreeWidget#sideList::branch {{
    background: transparent;
}}
"""
STYLESHEET += f"""
QPushButton#linkRow {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 6px 8px;
    font-size: {px("callout")}px;
    font-weight: 400;
    color: {TEXT_HEX};
    text-align: left;
}}
QPushButton#linkRow:hover {{
    background: rgba(255, 255, 255, 16);
    border: 1px solid {GLASS_DIVIDER};
}}
QPushButton#linkRow:disabled {{
    background: transparent;
    border: 1px solid transparent;
    color: {MUTED_HEX};
}}
"""
STYLESHEET += f"""
QLineEdit#noteTitle {{
    background: transparent;
    border: 1px solid transparent;
    font-size: {px("title1")}px;
    font-weight: 500;
    padding: 4px 6px;
}}
QLineEdit#noteTitle:focus {{
    border: 1px solid {GLASS_LINE};
    background: rgba(255, 255, 255, 10);
}}
QPlainTextEdit#noteEditor {{
    font-family: {MONO_FAMILY};
    font-size: {px("body")}px;
    padding: 10px 12px;
}}
QTextBrowser#notePreview {{
    background: rgba(0, 0, 0, 40);
    border: 1px solid {GLASS_DIVIDER};
    border-radius: 14px;
    padding: 10px 14px;
    color: {TEXT_HEX};
}}
QSplitter::handle {{
    background: transparent;
    width: 10px;
}}
"""
STYLESHEET += f"""
QTreeWidget#sideList {{
    show-decoration-selected: 0;
}}
QTreeWidget#sideList::branch:selected, QTreeWidget#sideList::branch:hover {{
    background: transparent;
}}
"""
STYLESHEET += """
QTreeWidget#sideList::branch {
    image: none;
    border-image: none;
}
"""
STYLESHEET += f"""
QPushButton#linkRow[warn="true"] {{
    color: {WARN_HEX};
}}
"""
STYLESHEET += f"""
QLabel#calWeekday {{
    font-family: {MONO_FAMILY};
    font-size: {px("caption")}px;
    color: {TINY_HEX};
    padding-bottom: 2px;
}}
QLabel#taktStamp {{                    /* v0.68 Takt: the timecode voice */
    font-family: {MONO_FAMILY};
    font-size: {px("subhead")}px;
    color: {TINY_HEX};
}}
QLabel#taktFigure {{
    font-size: {px("display")}px;
    font-weight: 400;
    letter-spacing: {tracking(px("display"))}px;
    color: {TEXT_HEX};
}}
QLabel#taktUnit {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
    padding-bottom: 6px;
}}
QLabel#taktLine {{
    font-size: {px("body")}px;
    color: {MUTED_HEX};
}}
"""
STYLESHEET += f"""
QFrame#dayCell {{
    background: rgba(255, 255, 255, 8);
    border: 1px solid {GLASS_DIVIDER};
    border-radius: 12px;
}}
QFrame#dayCell[other="true"] {{
    background: transparent;
}}
QFrame#dayCell[today="true"] {{         /* v0.65.3: the red circle marks today, the cell stays calm */
    background: rgba(255, 255, 255, 14);
}}
QFrame#dayCell[selected="true"] {{
    background: rgba(255, 255, 255, 22);
}}
QLabel#emptyTitle {{                   /* v0.65.3: an empty list, Apple style */
    font-size: {px("title3")}px;
    font-weight: 600;
    color: {TEXT_HEX};
    background: transparent;
}}
QLabel#emptyText {{
    font-size: {px("callout")}px;
    color: {MUTED_HEX};
    background: transparent;
}}
QLabel#dayNumber[today="true"] {{      /* v0.65.3: Apple Calendar's red circle */
    background: #FF453A;
    color: #FFFFFF;
    border-radius: 12px;
    font-weight: 600;
}}
QLabel#dayNumber {{
    font-size: {px("subhead")}px;
    font-weight: 600;
    color: {MUTED_HEX};
}}
QLabel#calEntry {{
    font-size: {px("subhead")}px;
    color: {TEXT_HEX};
    background: rgba(255, 255, 255, 16);
    border-radius: 6px;
    padding: 2px 6px;
}}
QLabel#calEntry[kind="project"] {{
    color: #B8C4FF;
}}
QLabel#calEntry[kind="task"] {{
    background: transparent;
}}
QLabel#calEntry[done="true"] {{
    color: {DIM_HEX};
}}
QLabel#calEntry:hover {{
    background: rgba(255, 255, 255, 34);
}}
"""
STYLESHEET += f"""
QLabel#focusClock {{
    font-size: {NUMERAL["focus_clock"]}px;
    font-weight: 300;
    font-family: {MONO_FAMILY};
    color: {TEXT_HEX};
    padding: 0 18px;
}}
"""
STYLESHEET += f"""
QTableWidget#procTable {{
    background: transparent;
    border: none;
    gridline-color: {GLASS_DIVIDER};
    font-size: {px("callout")}px;
    color: {TEXT_HEX};
    selection-background-color: rgba(255, 255, 255, 30);
    outline: none;
}}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {GLASS_DIVIDER};
    padding: 6px 8px;
    font-size: {px("caption")}px;
    font-weight: 600;
    color: {LABEL_HEX};
}}
QTableCornerButton::section {{
    background: transparent;
    border: none;
}}
"""

STYLESHEET += f"""
QSlider::groove:horizontal {{
    height: 4px;
    background: {TRACK_HEX};
    border-radius: 2px;
}}
QSlider::sub-page:horizontal {{
    background: rgba({ACCENT_RGB}, 200);
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 8px;
    background: {FROSTED_WHITE};
    border: 1px solid rgba(255, 255, 255, 220);
}}
"""


# --- fine-tuning that works on the finished stylesheet ------------------------------------
if opt("selection"):
    STYLESHEET += f"""
QListWidget::item:selected, QTreeWidget::item:selected {{ background: rgba({_rgb(opt("selection"))}, 120); }}
QLineEdit, QPlainTextEdit, QTableWidget {{ selection-background-color: rgba({_rgb(opt("selection"))}, 160); }}
"""
if opt("focus"):
    STYLESHEET += f"""
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus, QTimeEdit:focus,
QDateTimeEdit:focus {{ border: 1px solid {opt("focus")}; }}
"""
if opt("weight") != 400:
    STYLESHEET = re.sub(r"font-weight: 400", f"font-weight: {opt('weight')}", STYLESHEET)
    STYLESHEET = STYLESHEET.replace(f"    color: {TEXT_HEX};\n}}", f"    color: {TEXT_HEX};\n    font-weight: {opt('weight')};\n}}", 1)
if opt("letter"):
    STYLESHEET += f"\nQLabel, QPushButton, QLineEdit {{ letter-spacing: {opt('letter') / 10}px; }}\n"
if LIGHT:
    # the style's own white glass controls stay white; only the stylesheet's faint white lines turn dark
    STYLESHEET = STYLESHEET.replace(GLASS_CTRL_HOVER, "@@CTRL_HOVER@@").replace(GLASS_CTRL, "@@CTRL@@")
    STYLESHEET = re.sub(r"rgba\(255, 255, 255, (\d+)\)",
                        lambda m: f"rgba({INK_RGB[0]}, {INK_RGB[1]}, {INK_RGB[2]}, {round(int(m.group(1)) * 0.6)})",
                        STYLESHEET)
    STYLESHEET = STYLESHEET.replace("color: #C4C4CA;", f"color: {MUTED_HEX};")
    STYLESHEET = STYLESHEET.replace("@@CTRL_HOVER@@", GLASS_CTRL_HOVER).replace("@@CTRL@@", GLASS_CTRL)
if ROUND != 1.0:
    # Qt draws NO rounding at all when a radius is more than half the height – so the pills
    # (buttons, chips, the command bar: already as round as they can be) stay as they are.
    # Rounder: the small corners (lists, fields, menus, cells) and the large tiles.
    _NO_ROUND = ("QSlider", "QScrollBar", "QProgressBar", "QCheckBox", "kbd")
    _TILES = ("launcher", "wsIcon")          # newWorkspace follows GLASS_RADIUS (already rounded)

    def _rounder_block(match):
        selector, body = match.group(1), match.group(2)
        if any(k in selector for k in _NO_ROUND):
            return match.group(0)

        def one(m):
            r = int(m.group(1))
            if any(k in selector for k in _TILES):
                return f"border-radius: {round(r * ROUND)}px"
            if r <= 12:
                return f"border-radius: {min(round(r * ROUND), 14)}px"
            return m.group(0)
        return selector + "{" + re.sub(r"border-radius: (\d+)px", one, body) + "}"
    STYLESHEET = re.sub(r"([^{}]+)\{([^}]*)\}", _rounder_block, STYLESHEET)
if opt("button_radius") != 1.0:
    def _rounder(match):
        return match.group(1) + f"{max(2, round(int(match.group(2)) * opt('button_radius')))}px"
    STYLESHEET = re.sub(r"(QPushButton#(?:ghostButton|chip|iconButton)[^{]*\{[^}]*?border-radius: )(\d+)px", _rounder, STYLESHEET)
# headings: the size slider scales them; the heading font (Unbounded in "Compago Salbei") only goes
# on the display level (P1: start screen and brand moments). A heading font the user picked
# himself in Darstellung still goes on every big title.
_OWN_HEADING = _T.get("options", {}).get("heading_font")
HEADINGS = (("wordmark", "display"), ("startTitle", "display"), ("pageTitle", "large_title"),
            ("bigQuestion", "large_title"), ("bigName", "title1"), ("wsName", "title2"))
if opt("heading") != 1.0 or opt("heading_font"):
    _family = f'font-family: "{opt("heading_font")}", {FONT_FAMILY};' if opt("heading_font") else ""
    STYLESHEET += "".join(
        f"\nQLabel#{name} {{ font-size: {round(px(style) * opt('heading'))}px; "
        f"{_family if (style == 'display' or _OWN_HEADING) else ''} }}" for name, style in HEADINGS)
# --- concentric corners (P5): what sits close inside a rounded shape follows its curve ---------
def _rounded(r):
    """A stylesheet radius after the "Rundung" pass above (small corners get rounder)."""
    return min(round(r * ROUND), 14) if ROUND != 1.0 and r <= 12 else r


MENU_RADIUS, MENU_PADDING = _rounded(12), 5
LIST_RADIUS, LIST_PADDING = 14, 4
CONCENTRIC = {                        # selector of the inner shape -> (outer radius, gap between them)
    "QMenu::item": (MENU_RADIUS, MENU_PADDING),
    "QListWidget#itemList::item": (LIST_RADIUS, LIST_PADDING),
    "QListWidget#commandResults::item": (22, 4 + 6),          # the command popup (glass, radius 22)
}
STYLESHEET += "".join(f"\n{selector} {{ border-radius: {concentric(outer, gap)}px; }}"
                      for selector, (outer, gap) in CONCENTRIC.items())
# focus must stay visible for the keyboard, in every style
STYLESHEET += f"""
QPushButton:focus, QCheckBox:focus, QListWidget:focus, QTableWidget:focus {{ outline: none; }}
QPushButton#ghostButton:focus, QPushButton#chip:focus, QPushButton#iconButton:focus {{
    border: 1px solid rgba({ACCENT_RGB}, 200);
}}
QToolTip {{
    background: {PANEL_HEX};
    color: {TEXT_HEX};
    border: 1px solid {TOOLTIP_LINE};
    padding: 4px 8px;
}}
"""

# --- text size (Darstellung → Textgröße): scale every font-size in the stylesheet ---------
FONT_SCALE = float(_T.get("font_scale", 1.0))
if FONT_SCALE != 1.0:
    STYLESHEET = re.sub(r"font-size: (\d+)px",
                        lambda m: f"font-size: {max(MIN_PX, round(int(m.group(1)) * FONT_SCALE))}px", STYLESHEET)


# --- tracking (P1): every rule with a size gets the letter spacing of that size ---------------
# Only for the UI font (Geist), only where a rule does not set its own spacing or another family,
# and not when the user set a letter spacing in Darstellung (his value wins everywhere).
def _track_block(match):
    selector, body = match.group(1), match.group(2)
    size = re.search(r"font-size: (\d+)px", body)
    if size is None or "letter-spacing" in body:
        return match.group(0)
    family = re.search(r"font-family: ([^;]*);", body)
    first = family.group(1).split(",")[0].strip().strip('"') if family else opt("font")
    spacing = tracking(int(size.group(1)), first or "")
    if not spacing:
        return match.group(0)
    return selector + "{" + body.rstrip() + f"\n    letter-spacing: {spacing}px;\n" + "}"


if not opt("letter"):
    STYLESHEET = re.sub(r"([^{}]+)\{([^}]*)\}", _track_block, STYLESHEET)

# --- pixel fonts (Monocraft): every size on the font's pixel grid ----------------------------
# v0.63.2: Monocraft at 13 px or 20 px looked smeared and uneven – its pixels fell between the
# screen's pixels. Sizes now snap to the grid (9, 18, 27 … px at 100 %), letter spacing becomes
# whole pixels. Rules that set another family (wordmark, code font) keep their sizes.
PIXEL_GRID = _fonts.grid(opt("font"))
_HEADING_GRID = _fonts.grid(opt("heading_font")) if opt("heading_font") else PIXEL_GRID
SCREEN_RATIO = _fonts.screen_ratio() if (PIXEL_GRID or _HEADING_GRID) else 1.0


def font_px(px):
    """A pixel size for QPainter text: unchanged for normal fonts, on the grid for pixel fonts."""
    return _fonts.snap(px, PIXEL_GRID, SCREEN_RATIO)


def glyph(text):
    """`text` with the characters the chosen font lacks swapped for ones it has (⋯ -> •••)."""
    return _fonts.stand_in(text, opt("font"))


def _pixel_block(match):
    selector, body = match.group(1), match.group(2)
    family = re.search(r"font-family: ([^;]*);", body)
    if family is None:
        step = PIXEL_GRID
    else:
        first = family.group(1).split(",")[0].strip().strip('"')
        step = _fonts.grid(first)
    if not step:
        return match.group(0)
    body = re.sub(r"font-size: (\d+)px", lambda m: f"font-size: {_fonts.snap(int(m.group(1)), step, SCREEN_RATIO)}px",
                  body)
    body = re.sub(r"letter-spacing: ([\d.]+)px", lambda m: f"letter-spacing: {round(float(m.group(1)))}px", body)
    return selector + "{" + body + "}"


if PIXEL_GRID or _HEADING_GRID:
    STYLESHEET = re.sub(r"([^{}]+)\{([^}]*)\}", _pixel_block, STYLESHEET)
    if PIXEL_GRID:
        # widgets without a size of their own (dialogs, message boxes, tooltips) would use the
        # system's 9 pt = 12 px – off the grid; the ••• stand-in for ⋯ at one grid step fits
        # the 26 px menu button. The QWidget rule goes first: later rules of the same weight
        # (QLabel { … }) must still win.
        STYLESHEET = (f"QWidget {{ font-size: {font_px(12)}px; }}\n" + STYLESHEET
                      + f"\nQPushButton#moreButton {{ font-size: {font_px(PIXEL_GRID)}px; }}\n")
