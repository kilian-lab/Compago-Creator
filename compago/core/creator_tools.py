"""Werkzeuge for creators (Phase 55): text checks, title templates, descriptions, hashtag sets.

Everything here runs locally and is plain rules and templates - no AI, no guessing about what
will perform. The page says so. Pure functions, no Qt, so they are easy to test.
"""

import re

from . import platforms
from compago.i18n import tr

# Title templates: {t} is the topic. Kept short so they fit YouTube's 100 characters.
TITLE_TEMPLATES = (
    tr("{t}: so geht's in 5 Minuten"),
    tr("5 Fehler bei {t}, die fast jeder macht"),
    tr("{t} – was mir niemand gesagt hat"),
    tr("Ich habe {t} 30 Tage lang getestet"),
    tr("{t} für Anfänger: der komplette Guide"),
    tr("Lohnt sich {t} wirklich?"),
    tr("{t} – vorher vs. nachher"),
    tr("Die ehrliche Wahrheit über {t}"),
    tr("{t} in 60 Sekunden erklärt"),
    tr("So mache ich {t} (Schritt für Schritt)"),
)
TAG_RE = re.compile(r"#(\w+)", re.UNICODE)
CHAPTER_RE = re.compile(r"^\s*((?:\d{1,2}:)?\d{1,2}:\d{2})\s+(.+?)\s*$")
SETS_KEY = "creator_hashtag_sets"


def title_ideas(topic):
    """Every template filled with the topic (empty topic: nothing)."""
    topic = " ".join((topic or "").split())
    if not topic:
        return []
    return [template.format(t=topic) for template in TITLE_TEMPLATES]


def extract_hashtags(text):
    """'#a text #b #a' -> ['#a', '#b'] (each once, in order)."""
    seen, out = set(), []
    for tag in TAG_RE.findall(text or ""):
        if tag.lower() not in seen:
            seen.add(tag.lower())
            out.append("#" + tag)
    return out


def fit_report(title="", text="", hashtags=()):
    """For every platform: (platform, rows) with rows [(what, used, limit, ok)]; only limits that exist."""
    hashtags = list(hashtags) or extract_hashtags(text)
    report = []
    for p in platforms.PLATFORMS:
        if p.id == "other":
            continue
        rows = []
        if p.title_limit:
            rows.append((tr("Titel"), len(title), p.title_limit, len(title) <= p.title_limit))
        if p.text_limit:
            rows.append((tr("Text"), len(text), p.text_limit, len(text) <= p.text_limit))
        if p.hashtag_limit:
            rows.append((tr("Hashtags"), len(hashtags), p.hashtag_limit, len(hashtags) <= p.hashtag_limit))
        report.append((p, rows))
    return report


def parse_chapters(text):
    """Lines like '0:00 Intro' -> [(seconds, 'Intro')]; other lines are ignored."""
    out = []
    for line in (text or "").splitlines():
        m = CHAPTER_RE.match(line)
        if m:
            parts = [int(x) for x in m.group(1).split(":")]
            seconds = sum(v * 60 ** i for i, v in enumerate(reversed(parts)))
            out.append((seconds, m.group(2)))
    return sorted(out)


def chapter_problems(chapters):
    """YouTube's rules for chapters: start at 0:00, at least three, each at least 10 s long."""
    problems = []
    if not chapters:
        return problems
    if chapters[0][0] != 0:
        problems.append(tr("Das erste Kapitel muss bei 0:00 beginnen."))
    if len(chapters) < 3:
        problems.append(tr("YouTube zeigt Kapitel erst ab drei Stück."))
    if any(b[0] - a[0] < 10 for a, b in zip(chapters, chapters[1:])):
        problems.append(tr("Jedes Kapitel muss mindestens 10 Sekunden lang sein."))
    return problems


def stamp(seconds):
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def build_description(hook="", body="", chapters_text="", links="", hashtags=""):
    """Hook, text, chapters, links and hashtags as one description, blocks separated by a blank line."""
    blocks = [hook.strip(), body.strip()]
    chapters = parse_chapters(chapters_text)
    if chapters:
        blocks.append(tr("Kapitel:") + "\n" + "\n".join(f"{stamp(s)} {name}" for s, name in chapters))
    link_lines = [line.strip() for line in (links or "").splitlines() if line.strip()]
    if link_lines:
        blocks.append("\n".join(link_lines))
    tags = " ".join(t if t.startswith("#") else "#" + t for t in (hashtags or "").replace(",", " ").split())
    if tags:
        blocks.append(tags)
    return "\n\n".join(b for b in blocks if b)


# --- hashtag sets (stored as JSON in the settings table) -------------------------------
def load_sets(db_path=None):
    from ..storage import settings_store
    data = settings_store.get(SETS_KEY, {}, db_path)
    return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}


def save_set(name, tags, db_path=None):
    from ..storage import settings_store
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("A hashtag set needs a name")
    sets = load_sets(db_path)
    clean = " ".join("#" + t.lstrip("#") for t in (tags or "").replace(",", " ").split() if t.lstrip("#"))
    if clean:
        sets[name] = clean
    else:
        sets.pop(name, None)
    settings_store.set(SETS_KEY, sets, db_path)
    return sets
