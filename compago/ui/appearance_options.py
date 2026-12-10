"""Every fine-tuning option of the look, in one table.

The table drives everything: defaults, validation of stored and imported values, the tokens
in theme.py (`theme.opt(key)`), the rows on the Darstellung page and "↺" per option.
Kinds: color ('#RRGGBB' or None = the style's own), slider, choice, bool, font (family or ""),
image (a file path or "").
"""

import os
from dataclasses import dataclass
from compago.i18n import tr

GROUPS = [("farben", tr("Farben")), ("glas", tr("Glas")), ("hintergrund", tr("Hintergrund")), ("schrift", tr("Schrift")),
          ("layout", tr("Layout")), ("bewegung", tr("Bewegung"))]


@dataclass(frozen=True)
class Option:
    group: str
    key: str
    label: str
    kind: str
    default: object = None
    low: float = 0
    high: float = 1
    percent: bool = True          # sliders: stored as 1.0 = 100 %; False = whole numbers
    choices: tuple = ()
    tip: str = ""


def _c(group, key, label, tip=""):
    return Option(group, key, label, "color", None, tip=tip)


def _s(group, key, label, default, low, high, percent=True, tip=""):
    return Option(group, key, label, "slider", default, low, high, percent, tip=tip)


OPTIONS = [
    _c("farben", "bg", tr("Hintergrund")), _c("farben", "text", tr("Text")), _c("farben", "muted", tr("Nebentext")),
    _c("farben", "card", tr("Karten (Glasfarbe)")), _c("farben", "border", tr("Rahmen")),
    _c("farben", "sidebar", tr("Leiste")), _c("farben", "icon", tr("Symbole")), _c("farben", "button", tr("Knöpfe")),
    _c("farben", "selection", tr("Auswahl")), _c("farben", "hover", tr("Unter der Maus")),
    _c("farben", "focus", tr("Eingabefeld aktiv")), _c("farben", "secondary", tr("Zweite Farbe (Ringe)")),
    _c("farben", "warn", tr("Warnungen")), _c("farben", "graph_note", tr("Graph: Notizen")),
    _c("farben", "graph_project", tr("Graph: Projekte")), _c("farben", "graph_task", tr("Graph: Aufgaben")),
    _c("farben", "graph_edge", tr("Graph: Verbindungen")),

    Option("glas", "glass_on", tr("Liquid Glass an"), "bool", True, tip=tr("Aus: flache, ruhige Flächen (schneller)")),
    _s("glas", "edge", tr("Rahmen-Helligkeit"), 1.0, 0, 3), _s("glas", "line", tr("Rahmen-Stärke"), 1, 1, 3, False),
    _s("glas", "highlight", tr("Lichtkante"), 1.0, 0, 3), _s("glas", "shadow", tr("Schatten"), 1.0, 0, 3),
    _s("glas", "radius", tr("Ecken der Karten"), 22, 4, 36, False),
    _s("glas", "button_radius", tr("Ecken der Knöpfe"), 1.0, 0.2, 1.0),
    # Phase 53 (developer: "give it round edges"): one factor for every corner, 100 % = the old look
    _s("glas", "round", tr("Rundung aller Ecken"), 1.35, 0.5, 2.0),

    Option("hintergrund", "wallpaper", tr("Bild"), "image", "", tip=tr("Die Datei bleibt, wo sie ist")),
    Option("hintergrund", "fit", tr("Bild anpassen"), "choice", "cover",
           choices=(("cover", tr("Füllen")), ("contain", tr("Ganz zeigen")), ("center", tr("Originalgröße")), ("tile", tr("Kacheln")))),
    Option("hintergrund", "align", tr("Bild ausrichten"), "choice", "center",
           choices=(("center", tr("Mitte")), ("top", tr("Oben")), ("bottom", tr("Unten")), ("left", tr("Links")), ("right", tr("Rechts")))),
    _s("hintergrund", "wall_opacity", tr("Bild-Deckkraft"), 1.0, 0.05, 1), _s("hintergrund", "dim", tr("Abdunkeln"), 0.45, 0, 0.9),
    _c("hintergrund", "overlay", tr("Farbschleier über dem Bild")),
    _c("hintergrund", "grad_a", tr("Verlauf: Farbe 1")), _c("hintergrund", "grad_b", tr("Verlauf: Farbe 2")),
    _s("hintergrund", "grad_angle", tr("Verlauf: Richtung (Grad)"), 135, 0, 355, False),
    _s("hintergrund", "grad_strength", tr("Verlauf: Stärke"), 0.5, 0, 1),
    Option("hintergrund", "dots_on", tr("Punktraster"), "bool", True),

    Option("schrift", "font", tr("Schrift"), "font", ""), Option("schrift", "heading_font", tr("Überschriften"), "font", ""),
    Option("schrift", "mono", tr("Feste Breite (Code, Uhr)"), "font", ""),
    Option("schrift", "clock_style", tr("Uhr auf Sperr- und Startbildschirm"), "choice", "dots",
           choices=(("dots", tr("Punktmatrix")), ("classic", tr("Klassisch")))),
    _s("schrift", "heading", tr("Überschriften-Größe"), 1.0, 0.8, 1.4),
    Option("schrift", "weight", tr("Stärke"), "choice", 400, choices=((300, tr("Leicht")), (400, "Normal"), (500, tr("Mittel")),
                                                                 (600, tr("Kräftig")))),
    _s("schrift", "letter", tr("Buchstabenabstand (1/10 Pixel)"), 0, -5, 20, False),

    Option("layout", "density", tr("Dichte"), "choice", "normal",
           choices=(("compact", tr("Kompakt")), ("normal", "Normal"), ("comfortable", tr("Luftig")))),
    _s("layout", "rail_width", tr("Breite der Leiste"), 76, 64, 110, False),
    _s("layout", "rail_icon", tr("Symbolgröße der Leiste"), 18, 14, 28, False),
    _s("layout", "rail_gap", tr("Abstand in der Leiste"), 10, 2, 24, False),
    _s("layout", "rail_glass", tr("Deckkraft der Leiste"), 1.0, 0, 3),
    _s("layout", "gap", tr("Abstand der Home-Widgets"), 16, 6, 32, False),
    _s("layout", "content", tr("Höchste Inhaltsbreite (0 = ganz)"), 0, 0, 2400, False),

    _s("bewegung", "speed", tr("Tempo"), 1.0, 0.5, 2), _s("bewegung", "amount", tr("Stärke"), 1.0, 0, 2),
]
BY_KEY = {o.key: o for o in OPTIONS}
DEFAULTS = {o.key: o.default for o in OPTIONS}


def is_hex(text):
    t = str(text or "")
    return len(t) == 7 and t.startswith("#") and all(c in "0123456789abcdefABCDEF" for c in t[1:])


def clean_value(option, value):
    """A valid value (the default for anything broken)."""
    o = option
    try:
        if o.kind == "color":
            return value.upper() if is_hex(value) else None
        if o.kind == "slider":
            number = min(max(float(value), o.low), o.high)
            if number != number:                              # NaN
                return o.default
            return round(number, 3) if o.percent else int(round(number))
        if o.kind == "choice":
            return value if value in [v for v, _ in o.choices] else o.default
        if o.kind == "bool":
            return bool(value)
        if o.kind == "font":
            text = str(value or "").strip()
            return text if text.replace(" ", "").replace("-", "").isalnum() and len(text) < 60 else ""
        if o.kind == "image":
            return str(value) if isinstance(value, str) and len(value) < 1000 else ""
    except (TypeError, ValueError):
        pass
    return o.default


def clean(values):
    values = values if isinstance(values, dict) else {}
    return {o.key: clean_value(o, values[o.key]) if o.key in values else o.default for o in OPTIONS}


def missing_image(value):
    return bool(value) and not os.path.isfile(value)
