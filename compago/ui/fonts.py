"""Fonts that ship with Compago (compago/assets/fonts), registered once per start.

They then show up in Appearance → Font like any installed font, at the top of the list
with a friendlier name. Licences sit next to the files (Monocraft, Geist, Unbounded: SIL OFL 1.1).
"""

from pathlib import Path

from PySide6.QtGui import QFontDatabase, QGuiApplication

FOLDER = Path(__file__).resolve().parent.parent / "assets" / "fonts"
# family name -> how it is shown in the font list
LABELS = {"Monocraft": "Monocraft (Minecraft)", "Unbounded": "Unbounded (Compago)", "Geist": "Geist (Compago)",
          "Geist Mono": "Geist Mono (Compago)"}
# Pixel fonts: family -> font pixels per em. Monocraft draws every glyph on a grid of
# 120 units with 1080 units per em, so one "Minecraft pixel" is 1/9 of the font size.
# Only sizes that are whole multiples of 9 screen pixels put every pixel on the screen's
# grid; 13 px or 20 px give strokes of 1 and 2 pixels side by side (uneven, smeared, "fake bold").
PIXEL_GRID = {"Monocraft": 9}
# characters Monocraft does not have and what we show instead (Segoe UI would draw a tiny ⋯;
# three bullets at one grid step fit the 26 px menu button and sit in the middle like ⋯)
STAND_INS = {"Monocraft": {"⋯": "•••"}}
_loaded = None


def load():
    """Register every bundled .ttf/.otf; returns the families (only the first call does work)."""
    global _loaded
    if _loaded is None:
        families = []
        for file in sorted(FOLDER.glob("*.[ot]tf")):
            font_id = QFontDatabase.addApplicationFont(str(file))
            for family in QFontDatabase.applicationFontFamilies(font_id) if font_id >= 0 else []:
                if family not in families:
                    families.append(family)
        _loaded = families
    return list(_loaded)


def label(family):
    return LABELS.get(family, family)


def grid(family):
    """Font pixels per em of a pixel font, 0 for normal fonts."""
    return PIXEL_GRID.get(family or "", 0)


def screen_ratio():
    """Device pixels per logical pixel of the main screen (1.0 without a screen)."""
    app = QGuiApplication.instance()
    screen = app.primaryScreen() if app is not None else None
    return screen.devicePixelRatio() if screen is not None else 1.0


def snap(px, family_grid, ratio=1.0):
    """The pixel size closest to `px` (at most 2 px more) on which a pixel font stays sharp.

    Sizes are whole logical pixels (Qt style sheets know no fractions), so on a screen scaled
    by 125 % the best is a size whose screen pixels come within a few % of the grid.
    Never below one grid step: smaller would drop pixels of the glyphs.
    """
    if not family_grid:
        return px
    step = family_grid / ratio                       # one grid step in logical pixels
    sharp = []
    for n in range(1, int(px) + 3):
        k = n / step
        if round(k) >= 1 and abs(k - round(k)) <= 0.06:
            sharp.append(n)
    if sharp:
        return sharp[-1]
    return max(1, round(step))


def stand_in(text, family):
    """`text` with the characters the pixel font lacks replaced by ones it has."""
    for missing, instead in STAND_INS.get(family or "", {}).items():
        text = text.replace(missing, instead)
    return text


__all__ = ["FOLDER", "LABELS", "PIXEL_GRID", "STAND_INS", "load", "label", "grid", "screen_ratio",
           "snap", "stand_in"]
