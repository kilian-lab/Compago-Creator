"""Languages (Phase 39): German is the source, every other language is a lookup table.

    from compago.i18n import t
    t("Einstellungen")                        -> "Settings" when English is chosen
    t("Noch {n} Versuche", n=3)               -> placeholders are filled after the lookup

The German text itself is the key, so the German UI never changes and a text without a
translation simply stays German. The tables live in `texts_*.py` (one dict per area:
German -> (en, es, fr, it, pt, tr)).

The language is chosen once at start (main.py calls `use_saved()` before the UI modules are
imported), so texts in module-level constants are translated too. Changing the language in
Einstellungen restarts Compago.
"""

from . import texts_frame, texts_home, texts_life, texts_system, texts_tools, texts_work

KEY = "language"
LANGUAGES = {                       # code -> name in its own language (the order of the menu)
    "de": "Deutsch", "en": "English", "es": "Español", "fr": "Français",
    "it": "Italiano", "pt": "Português", "tr": "Türkçe",
}
ORDER = ("en", "es", "fr", "it", "pt", "tr")      # column order in the tables
TABLES = (texts_frame.TEXTS, texts_home.TEXTS, texts_work.TEXTS, texts_life.TEXTS, texts_tools.TEXTS, texts_system.TEXTS)

_current = "de"
_lookup = {}


def _build(code):
    if code == "de":
        return {}
    column = ORDER.index(code)
    out = {}
    for table in TABLES:
        for german, row in table.items():
            out[german] = row[column]
    return out


def set_language(code):
    global _current, _lookup
    _current = code if code in LANGUAGES else "de"
    _lookup = _build(_current)
    return _current


def language():
    return _current


def tr(text, **values):
    out = _lookup.get(text, text)
    return out.format(**values) if values else out


def tr_in(code, text, **values):
    """The text in another language than the current one (e.g. the restart hint)."""
    out = _build(code if code in LANGUAGES else "de").get(text, text)
    return out.format(**values) if values else out


def saved(db_path=None):
    """The chosen language. v0.64.4 (Kilian: "in English für die Base"): a new install starts in
    English; someone who set Compago up before without ever picking a language keeps German."""
    from ..storage import profile_store, settings_store
    try:
        code = settings_store.get(KEY, None, db_path)
        if code in LANGUAGES:
            return code
        return "de" if profile_store.load_profile(db_path) else "en"
    except Exception:              # no database yet (first start) -> English
        return "en"


def save(code, db_path=None):
    from ..storage import settings_store
    if code not in LANGUAGES:
        raise ValueError(f"Unknown language: {code}")
    settings_store.set(KEY, code, db_path)


def use_saved(db_path=None):
    return set_language(saved(db_path))


t = tr
