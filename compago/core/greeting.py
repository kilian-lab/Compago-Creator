"""Startup greeting + motivation quote: loading, time-of-day filter, picking.

Pure Python (no Qt). `now` and `rng` are passed in, so tests can fix both.
"""

import json
import random
import re
from importlib import resources

SLOTS = ("morning", "day", "evening")
QUOTES_FILE = "compago_quotes_multilingual.json"     # Phase 43: 150 quotes × 7 languages
# language -> (open, close, inner open, inner close): the quotation marks each language uses
MARKS = {"de": ("„", "“", "‚", "‘"), "en": ("“", "”", "‘", "’"), "es": ("«", "»", "“", "”"),
         "fr": ("« ", " »", "“", "”"), "it": ("«", "»", "“", "”"), "pt": ("“", "”", "‘", "’"),
         "tr": ("“", "”", "‘", "’")}
_INNER = re.compile(r'„(.*?)“|"(.*?)"|«\s?(.*?)\s?»|“(.*?)”')


def _language(language=None):
    if language:
        return language.lower()
    from ..i18n import language as current
    return current()


def load_quotes(language=None):
    """The quotes of the multilingual database in this language (default: the app's).

    Returns [] when the file is missing or broken – the caller then keeps the old ones.
    """
    code = _language(language).upper()
    try:
        text = resources.files("compago.data").joinpath(QUOTES_FILE).read_text(encoding="utf-8")
        entries = json.loads(text)["entries"]
        return [e["translations"].get(code) or e["translations"]["DE"] for e in entries]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def load_collection(language=None):
    """Greetings from compago/data/greetings.json, quotes from the multilingual database
    in the app's language (the 42 older German quotes only if that database is missing)."""
    text = resources.files("compago.data").joinpath("greetings.json").read_text(encoding="utf-8")
    collection = json.loads(text)
    quotes = load_quotes(language)
    if quotes:
        collection["quotes"] = quotes
    return collection


def time_slot(now):
    """morning 05:00–10:59 · day 11:00–17:59 · evening 18:00–04:59."""
    if 5 <= now.hour < 11:
        return "morning"
    if 11 <= now.hour < 18:
        return "day"
    return "evening"


def eligible_greetings(now, collection=None):
    """Indexes of greetings that fit the time: "any" ones plus the current slot's ones.

    So "GUTEN MORGEN" only appears in the morning, "GUTEN ABEND" only in the evening,
    while the neutral greetings appear at any time.
    """
    collection = collection or load_collection()
    slot = time_slot(now)
    return [i for i, g in enumerate(collection["greetings"]) if g.get("time", "any") in ("any", slot)]


def _choose(pool, avoid, rng):
    """Random element of pool, not `avoid` – unless that is the only option."""
    options = [i for i in pool if i != avoid] or list(pool)
    return rng.choice(options)


def pick(now, last=None, rng=random, collection=None):
    """Return (greeting_index, quote_index).

    Avoids repeating BOTH the last greeting and the last quote (stronger than
    "not the same pair"). `last` is the previous (greeting_index, quote_index) or None.
    """
    collection = collection or load_collection()
    last_greeting, last_quote = last if last else (None, None)
    greeting = _choose(eligible_greetings(now, collection), last_greeting, rng)
    quote = _choose(range(len(collection["quotes"])), last_quote, rng)
    return greeting, quote


def fill_name(text, name):
    """Insert the name in CAPS (the greetings are written in caps).

    Without a name, remove the placeholder cleanly: "WILLKOMMEN ZURÜCK, {name}." ->
    "WILLKOMMEN ZURÜCK."
    """
    name = (name or "").strip().upper()
    if name:
        return text.replace("{name}", name)
    return text.replace(", {name}", "").replace("{name}, ", "").replace("{name}", "").strip()


def format_quote(quote, language=None):
    """The language's quotation marks around the quote: „…“ (de), “…” (en), «…» (es) …
    Quotes inside the quote get the inner marks: „Sag öfter ‚noch nicht‘ …“."""
    left, right, inner_left, inner_right = MARKS.get(_language(language), MARKS["de"])
    quote = _INNER.sub(lambda m: inner_left + next(g for g in m.groups() if g is not None) + inner_right, quote)
    return f"{left}{quote}{right}"


def simple(now, name):
    """The calm greeting on the startup card: 'Guten Abend, Alex.' (no caps, no slogan)."""
    from .timetext import greeting_for
    name = (name or "").strip()
    return f"{greeting_for(now.hour)}, {name}." if name else f"{greeting_for(now.hour)}."
