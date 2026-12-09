"""Fonts that ship with Compago (compago/assets/fonts), registered once per start.

They then show up in Appearance → Font like any installed font, at the top of the list
with a friendlier name. Licences sit next to the files (Monocraft: SIL OFL 1.1).
"""

from pathlib import Path

from PySide6.QtGui import QFontDatabase

FOLDER = Path(__file__).resolve().parent.parent / "assets" / "fonts"
# family name -> how it is shown in the font list
LABELS = {"Monocraft": "Monocraft (Minecraft)"}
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


__all__ = ["FOLDER", "LABELS", "load", "label"]
