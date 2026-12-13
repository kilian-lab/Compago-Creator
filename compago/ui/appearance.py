"""Appearance engine: presets and user settings that feed ui/theme.py (the design tokens).

How it works:
- The user's choice is a small dict (settings "appearance"): preset, accent, glass
  strength, blur, background animation, reduced motion, text size.
- `resolve()` turns it into token overrides (colours, tints, blur …).
- `apply()` stores them in CURRENT and reloads ui/theme.py, which reads CURRENT while it
  builds every constant and the stylesheet. Then the window gets the new stylesheet and
  the backdrop/rail repaint. One source of truth, applied everywhere at once.
No Qt widgets here except in `apply()`.
"""

import importlib
import json

from . import appearance_options as options
from compago.i18n import tr

DEFAULT_ACCENT = "#EDEDF0"          # the Liquid Glass accent (theme fallback)
# v0.66.0 (Apple-Design-Recherche P6): "System" is the default – Compago Salbei while the system is
# dark, Grau-Weiß while it is light. Apple advises against an app's own light/dark switch; the
# styles stay as a choice. (03.12.–12.12.2026 the default was "compago".)
DEFAULT_PRESET = "system"
SYSTEM_DARK, SYSTEM_LIGHT = "compago", "grey_white"
DEFAULTS = {"preset": DEFAULT_PRESET, "accent": None, "glass": 1.0, "blur": 10, "animated": True,
            "reduced_motion": False, "font_scale": 1.0, **options.DEFAULTS}
KEY = "appearance"
CUSTOM_KEY = "appearance_presets"

# token overrides per built-in preset (anything missing = the Liquid Glass value)
PRESETS = {
    "system": {"label": tr("System"), "tokens": {}},      # resolve() picks a style by the system
    # Compago: the colours of the logo (Figma "Compago · Technisch und Salbeigrün"). v0.64.4: sage
    # is the accent on a neutral graphite base (Apple's dark mode: base and elevated greys, the colour
    # lives in the content) instead of green on green-tinted black. The default for everyone.
    "compago": {"label": tr("Compago Salbei"), "tokens": {
        "accent": "#D5E3BE", "bg": "#111112", "text": "#EDEDED", "muted": "#A1A1A6", "label": "#8E8E94",
        "dim": "#636368", "tiny": "#8E8E94", "bright": "#F7F7F8",
        "panel": "#18181A", "raised": "#212123", "track": "#2A2A2D", "tooltip_line": "#3A3A3E",
        "menu": "rgba(28, 28, 30, 250)", "dialog_top": "#1E1E20", "dialog_bottom": "#131314",
        "primary": "rgba(213, 227, 190, 232)", "primary_hover": "rgba(228, 238, 212, 246)",
        "primary_pressed": "rgba(184, 199, 162, 232)",
        "dot_color": "#8E8E94", "dots": 18,
        "blobs": ["#FFFFFF:5", "#8E8E94:10", "#2A2A2D:22", "accent:5"],
        # v0.64.4 (Kilian picked it): Unbounded for headings and big figures, Geist for text,
        # both bundled (assets/fonts, SIL OFL). A font chosen in Darstellung still wins.
        "preset_options": {"font": "Geist", "heading_font": "Unbounded", "rail_icon": 20}}},
    # Phase 54: light grey base, white glass cards, dark text and a dark grey accent
    "grey_white": {"label": tr("Grau-Weiß"), "tokens": {
        "accent": "#2E3136", "bg": "#E4E5E8", "text": "#1C1E22", "muted": "#555860", "label": "#62656C",
        "dim": "#8A8D94", "tiny": "#6C6F76", "bright": "#000000",
        "panel": "#F3F4F6", "raised": "#FFFFFF", "track": "#D0D2D7", "tooltip_line": "#C6C8CD",
        "menu": "rgba(249, 249, 251, 252)", "dialog_top": "#F8F8FA", "dialog_bottom": "#ECEDF0",
        "primary": "rgba(36, 38, 43, 236)", "primary_hover": "rgba(54, 57, 63, 246)",
        "primary_pressed": "rgba(22, 24, 28, 240)",
        "glass": 4.0, "dot_color": "#000000", "dots": 16,
        "blobs": ["#FFFFFF:120", "#FFFFFF:90", "#C3C6CD:60", "#FFFFFF:70", "accent:6"],
        "preset_options": {"card": "#FFFFFF", "button": "#FFFFFF", "hover": "#FFFFFF", "border": "#000000",
                           "edge": 0.35, "highlight": 0.6, "shadow": 0.45, "selection": "#2E3136"}}},
    # Phase 58 (developer, 07.12.2026, after a TikTok dashboard: "i want the software ... to have this
    # kind of colors"): warm cream glass with a deep wine-red accent – light, like Grau-Weiß
    "burgundy": {"label": tr("Burgund"), "tokens": {
        "accent": "#7A1F33", "bg": "#E8DFD8", "text": "#2B1A1D", "muted": "#6A5558", "label": "#755F62",
        "dim": "#958386", "tiny": "#7C6669", "bright": "#1A0C0F",
        "panel": "#F6F0EB", "raised": "#FFFFFF", "track": "#DCCDC6", "tooltip_line": "#D2C1BA",
        "menu": "rgba(251, 246, 242, 252)", "dialog_top": "#FBF7F4", "dialog_bottom": "#EFE5DF",
        "primary": "rgba(122, 31, 51, 238)", "primary_hover": "rgba(146, 42, 64, 246)",
        "primary_pressed": "rgba(96, 22, 38, 240)",
        "glass": 4.0, "dot_color": "#3A1A20", "dots": 10,
        "blobs": ["#F7E4DA:120", "#FFFFFF:90", "#C98F8F:46", "#9E3A4E:30", "accent:12"],
        "preset_options": {"card": "#FFFDFB", "button": "#FFFFFF", "hover": "#FFFFFF", "border": "#3A1A20",
                           "edge": 0.35, "highlight": 0.6, "shadow": 0.45, "selection": "#7A1F33",
                           "secondary": "#C98F8F", "warn": "#B0413E"}}},
    "liquid_glass": {"label": "Liquid Glass", "tokens": {}},
    "frosted_glass": {"label": "Frosted Glass", "tokens": {"glass": 1.6, "blur": 14}},
    # Phase 53 (developer: "an glass almost matt transparent design choice"): frosted, without
    # shine, and on Windows 11 the desktop shimmers through the whole window (acrylic)
    "matt_glass": {"label": tr("Matt-Glas"), "tokens": {
        "glass": 1.7, "blur": 20, "dots": 0, "see_through": True,
        "blobs": ["#FFFFFF:7", "#B9BEC8:9", "#6E7078:12", "#DADDE4:6", "accent:5"],
        "preset_options": {"highlight": 0.15, "edge": 0.55, "shadow": 0.5}}},
    "minimal_dark": {"label": "Minimal Dark", "tokens": {"glass": 0.6, "animated": False, "dots": 0,
                                                          "blobs": ["#FFFFFF:10", "#8A8A92:14", "#55555B:20",
                                                                    "#8A8A92:8", "accent:6"]}},
    "pure_black": {"label": "Pure Black", "tokens": {"bg": "#000000", "glass": 0.5, "animated": False, "dots": 0,
                                                      "blobs": ["#FFFFFF:6", "#FFFFFF:6", "#FFFFFF:8",
                                                                "#FFFFFF:4", "accent:4"]}},
    "monochrome": {"label": tr("Monochrom"), "tokens": {"accent": "#BDBDC4"}},
    "warm": {"label": "Warm Workspace", "tokens": {"accent": "#F2C48D", "bg": "#0A0706",
                                                     "blobs": ["#FFE2C4:20", "#C98F6B:30", "#7A5A48:44",
                                                               "#F2D2B0:16", "accent:16"]}},
    "neon": {"label": "Neon", "tokens": {"accent": "#7CF5FF", "bg": "#04040A",
                                           "blobs": ["#7CF5FF:26", "#B46BFF:32", "#3A2B6B:44",
                                                     "#FF6BD5:18", "accent:18"]}},
    "high_contrast": {"label": tr("Hoher Kontrast"), "tokens": {"text": "#FFFFFF", "muted": "#D2D2D8", "label": "#C8C8CE",
                                                            "dim": "#A6A6AE", "glass": 1.4, "lines": 2.0,
                                                            "animated": False, "dots": 0}},
}
PALETTE = ["#D5E3BE", "#EDEDF0", "#BDBDC4", "#8FD3F0", "#7CF5FF", "#A8E6C1", "#F2C48D", "#F0A8C0", "#B8C4FF", "#FFD36E"]
CURRENT = {}                                    # the token overrides theme.py reads


def clean(settings):
    """Defaults for missing values, clamps for out-of-range ones (imported files too)."""
    s = dict(DEFAULTS)
    if isinstance(settings, dict):
        for key in DEFAULTS:
            if key in settings:
                s[key] = settings[key]
    if s["preset"] not in PRESETS and not str(s["preset"]).startswith("custom:"):
        s["preset"] = DEFAULT_PRESET
    s["glass"] = min(max(float(s["glass"] or 1.0), 0.3), 2.5)
    s["blur"] = int(min(max(int(s["blur"] or 10), 4), 20))
    s["font_scale"] = min(max(float(s["font_scale"] or 1.0), 0.85), 1.35)
    s["animated"], s["reduced_motion"] = bool(s["animated"]), bool(s["reduced_motion"])
    if s["accent"] is not None and not is_hex(s["accent"]):
        s["accent"] = None
    s.update(options.clean(s))
    return s


is_hex = options.is_hex


def resolve(settings, custom_presets=None):
    """User settings -> token overrides for theme.py."""
    s = clean(settings)
    tokens = {}
    preset = s["preset"]
    if preset.startswith("custom:"):
        base = (custom_presets or {}).get(preset[7:], {})
        if not base:
            return resolve(DEFAULTS)
        underlying = base.get("preset", "liquid_glass")
        return resolve({**base, "preset": underlying if underlying in PRESETS else "liquid_glass"}, None)
    if preset == "system":
        preset = system_preset()
    tokens.update(PRESETS[preset]["tokens"])
    # explicit user choices win over the preset (except when they are still the defaults)
    if s["accent"]:
        tokens["accent"] = s["accent"]
    if s["glass"] != DEFAULTS["glass"]:
        tokens["glass"] = s["glass"]
    if s["blur"] != DEFAULTS["blur"]:
        tokens["blur"] = s["blur"]
    if not s["animated"] or s["reduced_motion"]:
        tokens["animated"] = False
    tokens["reduced_motion"] = s["reduced_motion"]
    tokens["font_scale"] = s["font_scale"]
    tokens["options"] = {key: s[key] for key in options.DEFAULTS if s[key] != options.DEFAULTS[key]}
    for key in ("bg", "text", "muted"):                    # colours a preset may also set
        if s[key]:
            tokens[key] = s[key]
    if not s["dots_on"]:
        tokens["dots"] = 0
    return tokens


def system_preset():
    """The style "System" stands for right now."""
    from ..system import desktop
    return SYSTEM_LIGHT if desktop.prefers_light() else SYSTEM_DARK


# --- contrast (WCAG) ----------------------------------------------------------------------
def _luminance(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def warnings(theme_module):
    """Readability checks of the current tokens (text on glass, accent on the background)."""
    out = []
    light = _luminance(theme_module.BG_HEX) > 0.5
    glass = "#F4F4F6" if light else "#262628"             # a typical glass surface of the style
    if contrast(theme_module.TEXT_HEX, glass) < 4.5:
        out.append(tr("Text auf Glas ist schwer lesbar (Kontrast unter 4,5:1)."))
    if contrast(theme_module.ACCENT_HEX, theme_module.BG_HEX) < 3:
        out.append(tr("Die Akzentfarbe hebt sich kaum vom Hintergrund ab."))
    if options.missing_image(theme_module.opt("wallpaper")):
        out.append(tr("Das Hintergrundbild wurde nicht gefunden."))
    elif theme_module.opt("wallpaper") and theme_module.opt("dim") < 0.25:
        out.append(tr("Ein helles Bild ohne Abdunkeln kann Text schwer lesbar machen."))
    if contrast(theme_module.WARN_HEX, glass) < 3:
        out.append(tr("Warnungen sind kaum zu erkennen."))
    return out


# --- import / export ----------------------------------------------------------------------
def export_json(settings):
    return json.dumps({"compago_appearance": 1, **clean(settings)}, indent=2)


def import_json(text):
    """Parse an exported file. Unknown keys are ignored, bad values replaced by defaults."""
    data = json.loads(text)
    if not isinstance(data, dict) or "compago_appearance" not in data:
        raise ValueError(tr("Keine Compago-Darstellungsdatei"))
    return clean(data)


# --- applying (Qt) ------------------------------------------------------------------------
def apply(settings, window=None, custom_presets=None):
    """Switch the whole app to these settings, live."""
    from . import theme
    CURRENT.clear()
    CURRENT.update(resolve(settings, custom_presets))
    importlib.reload(theme)
    from .pills import refresh_all
    refresh_all()                                     # buttons: pills in the new look
    if window is not None:
        window.setStyleSheet(theme.STYLESHEET)
        from .brand import app_icon
        window.setWindowIcon(app_icon())                 # the mark follows the accent
        from PySide6.QtWidgets import QApplication
        QApplication.instance().setWindowIcon(window.windowIcon())
        backdrop = getattr(window, "backdrop", None)
        if backdrop is not None:
            backdrop.refresh_theme()
        shell = getattr(window, "shell", None)
        if shell is not None:
            shell.rail.refresh_icons()
            for page in [shell.home] + [p for p in dict.values(shell.pages)]:
                refresh = getattr(page, "refresh_look", None)
                if refresh is not None:
                    refresh()
        window.update()
    return theme


def load(db_path=None):
    from ..storage import settings_store
    return clean(settings_store.get(KEY, {}, db_path)), settings_store.get(CUSTOM_KEY, {}, db_path) or {}


def save(settings, db_path=None):
    from ..storage import settings_store
    settings_store.set(KEY, clean(settings), db_path)


def save_custom(name, settings, db_path=None):
    from ..storage import settings_store
    name = (name or "").strip()
    if not name:
        raise ValueError("A preset needs a name")
    custom = settings_store.get(CUSTOM_KEY, {}, db_path) or {}
    custom[name] = clean(settings)
    settings_store.set(CUSTOM_KEY, custom, db_path)
    return custom


def rename_custom(old, new, db_path=None):
    from ..storage import settings_store
    new = (new or "").strip()
    custom = settings_store.get(CUSTOM_KEY, {}, db_path) or {}
    if not new or old not in custom or (new in custom and new != old):
        raise ValueError(tr("Der Name ist leer oder schon vergeben."))
    custom = {new if k == old else k: v for k, v in custom.items()}
    settings_store.set(CUSTOM_KEY, custom, db_path)
    return custom


def duplicate_custom(name, db_path=None):
    """Returns (presets, name of the copy)."""
    from ..storage import settings_store
    custom = settings_store.get(CUSTOM_KEY, {}, db_path) or {}
    n, copy_name = 2, f"{name} Kopie"
    while copy_name in custom:
        copy_name = f"{name} Kopie {n}"
        n += 1
    return save_custom(copy_name, custom[name], db_path), copy_name


def delete_custom(name, db_path=None):
    from ..storage import settings_store
    custom = settings_store.get(CUSTOM_KEY, {}, db_path) or {}
    custom.pop(name, None)
    settings_store.set(CUSTOM_KEY, custom, db_path)
    return custom
