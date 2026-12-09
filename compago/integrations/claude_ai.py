"""KI-Assistent im Werkzeuge-Tab (Phase 56, 07.12.2026: "yes lets connect AI in the tools tab").

Claude (Anthropic) writes drafts for the creator: 10 titles, a YouTube description, a Shorts
script, captions per platform and ideas for the next videos. The creator brings their own API
key from console.anthropic.com; it is stored encrypted on this PC (secrets.py) and only sent to
Anthropic. What is typed into a tool goes to Anthropic, the page says so. No Qt here (the call
runs in a worker thread).

Phase 57 ("can u use local models?" – "yes"): the same tasks can run on a local model through
Ollama instead (local_ai.py) – free and private, weaker drafts. The setting "ai_provider" picks.
"""

import re

from ..core import platforms
from ..i18n import LANGUAGES, language, tr
from ..storage import content_store, post_store, settings_store, stats_store
from . import local_ai, secrets

KEY = "anthropic_api_key"
MODEL = "claude-opus-5-5"
KEY_PATTERN = re.compile(r"^sk-ant-[0-9A-Za-z_-]{20,}$")
TASKS = ("titles", "description", "shorts", "captions", "ideas")
LIST_TASKS = ("titles", "ideas")              # answered one item per line; shown as rows
PROVIDER = "ai_provider"                       # "claude" or "local"
LOCAL_MODEL = "ai_local_model"

SYSTEM = (
    "You are the writing assistant inside Compago Creator, a desktop app for content creators. "
    "You write drafts the creator will edit and post themselves. Be concrete and specific to the topic, "
    "avoid empty hype words and clickbait that the content can't keep, never invent facts, numbers, "
    "timestamps, links or sponsors. Output only the requested text: no preamble, no closing remarks, "
    "no Markdown formatting (no **, no #-headings) unless the task asks for it. "
    "Write in {lang}."
)


class AIError(Exception):
    """A readable reason why the assistant could not answer (shown in the page)."""


def api_key(db_path=None):
    return secrets.get(KEY, None, db_path)


def set_api_key(key, db_path=None):
    key = (key or "").strip()
    if not KEY_PATTERN.match(key):
        raise ValueError(tr("Ein Schlüssel von Anthropic beginnt mit „sk-ant-“."))
    secrets.put(KEY, key, db_path)


def remove_api_key(db_path=None):
    secrets.put(KEY, None, db_path)


def provider(db_path=None):
    return "local" if settings_store.get(PROVIDER, "claude", db_path) == "local" else "claude"


def set_provider(name, db_path=None):
    settings_store.set(PROVIDER, "local" if name == "local" else "claude", db_path)


def local_model(db_path=None):
    return settings_store.get(LOCAL_MODEL, None, db_path) or local_ai.DEFAULT_MODEL


def set_local_model(name, db_path=None):
    settings_store.set(LOCAL_MODEL, name, db_path)


# --- prompts --------------------------------------------------------------------------------
def _caption_platforms():
    return [p for p in platforms.PLATFORMS if p.id not in ("youtube", "twitch", "other")]


def channel_context(db_path=None):
    """What Compago knows about the creator's channel, as plain lines for the ideas prompt."""
    lines = []
    youtube = stats_store.profiles(db_path).get("youtube", {})
    if youtube.get("handle"):
        lines.append(f"YouTube channel: {youtube['handle']}")
    rows = stats_store.history("youtube", db_path)
    if rows:
        last = rows[-1]                        # oldest first
        lines.append(f"Latest numbers: {last.get('followers') or '?'} subscribers, {last.get('views') or '?'} views")
    posts = [p["title"] for p in reversed(post_store.list_posts(db_path)) if p.get("title")][:20]
    if posts:
        lines.append("Planned or published posts (newest first):\n" + "\n".join(f"- {t}" for t in posts))
    ideas = [i["title"] for i in content_store.list_ideas(db_path) if i.get("title")][:20]
    if ideas:
        lines.append("Ideas already saved (do not repeat these):\n" + "\n".join(f"- {t}" for t in ideas))
    return "\n".join(lines)


def prompt(task, fields, db_path=None):
    """The user message for one task. `fields` holds what was typed in the page."""
    topic = (fields.get("topic") or "").strip()
    notes = (fields.get("notes") or "").strip()
    extra = f"\n\nNotes from the creator:\n{notes}" if notes else ""
    if task == "titles":
        return (f"Write 10 different YouTube titles for a video about: {topic}{extra}\n\n"
                "Mix styles (how-to, curiosity, number, personal story, comparison). Each title at most 100 "
                "characters. Exactly 10 lines, one title per line, no empty lines, no numbering, no quotation marks.")
    if task == "description":
        return (f"Write a complete YouTube description for a video about: {topic}{extra}\n\n"
                "Structure: a first sentence that makes people want to watch (it shows before \"more\"), "
                "two or three short paragraphs about the content (use the notes), then 3 to 5 hashtags on "
                "one line at the end. Do not write chapters or timestamps: the app adds the creator's own "
                "chapters. At most 4500 characters.")
    if task == "shorts":
        return (f"Write a script for a vertical short video (YouTube Shorts, TikTok, Reels) about: {topic}{extra}\n\n"
                "About 30 to 50 seconds spoken. Three labelled parts, each label on its own line: HOOK (the "
                "first 2 seconds, one sentence), CONTENT (short spoken sentences, with [visual] cues in "
                "brackets), CALL TO ACTION (one sentence). Translate the labels into the target language.")
    if task == "captions":
        text = notes or topic                       # the post text; the topic line is only context then
        about = f"\n\nTopic: {topic}" if notes and topic else ""
        names = [f"{p.name} (max {p.text_limit} characters"
                 + (f", max {p.hashtag_limit} hashtags" if p.hashtag_limit else "") + ")"
                 for p in _caption_platforms()]
        return (f"Turn this into one post caption per platform:\n\n{text}{about}\n\n"
                "Platforms: " + "; ".join(names) + ".\n"
                "Fit the tone and length to each platform and stay within its limit; hashtags have no spaces. For each platform write "
                "a line with only the platform name followed by a colon, then the caption, then an empty line.")
    if task == "ideas":
        context = channel_context(db_path) or "No channel data yet."
        focus = f"\n\nWhat the creator wants more of: {topic}" if topic else ""
        return (f"Suggest 8 ideas for the creator's next videos.\n\nWhat Compago knows:\n{context}{focus}{extra}\n\n"
                "Build on what the channel already does, but no repeats. One idea per line: a working title, "
                "then \" – \", then one sentence why it fits this channel. No numbering.")
    raise ValueError(f"Unknown task: {task}")


TIME_LINE = re.compile(r"^\s*[-•*]?\s*(?:\d{1,2}:)?\d{1,2}:\d{2}\b")


def add_chapters(text, notes):
    """The description with the creator's own chapters from the notes. Timestamps the model wrote
    anyway are dropped: small local models invent them (seen 07.12.2026 with llama3.1:8b)."""
    from ..core import creator_tools
    words = {tr("Kapitel").lower(), "kapitel", "chapters"}
    kept = [line for line in (text or "").splitlines()
            if not TIME_LINE.match(line) and line.strip().rstrip(":").lower() not in words]
    while kept and not kept[-1].strip():
        kept.pop()
    chapters = creator_tools.parse_chapters(notes)
    if not chapters:
        return re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()     # removed lines left gaps
    block = [tr("Kapitel")] + [f"{creator_tools.stamp(sec)} {title}" for sec, title in chapters]
    end = len(kept)
    if kept and kept[-1].lstrip().startswith("#"):             # chapters go above the hashtags
        end = len(kept) - 1
        while end > 0 and not kept[end - 1].strip():
            end -= 1
    body = kept[:end]
    while body and not body[-1].strip():
        body.pop()
    tail = kept[end:]
    while tail and not tail[0].strip():
        tail.pop(0)
    parts = ["\n".join(body), "\n".join(block)] + (["\n".join(tail)] if tail else [])
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(p for p in parts if p.strip()))


def lines(text):
    """List answers -> items: one per line, numbering and bullets removed."""
    out = []
    for line in (text or "").splitlines():
        line = re.sub(r"^\s*(?:\d+[.)]|[-*•])\s*", "", line).strip().strip('"„“')
        if line:
            out.append(line)
    return out


# --- the call -------------------------------------------------------------------------------
def _client(key):
    import anthropic                          # imported here: the app starts without waiting for it
    return anthropic.Anthropic(api_key=key, timeout=120.0, max_retries=2)


def generate(task, fields, db_path=None, client=None, opener=None):
    """Ask Claude or the local model; returns the answer text. Raises AIError with a readable reason."""
    if task != "ideas" and not (fields.get("topic") or fields.get("notes") or "").strip():
        raise AIError(tr("Erst oben ein Thema eintragen."))
    lang = LANGUAGES.get(language(), "German")
    if provider(db_path) == "local" and client is None:
        try:
            text = local_ai.chat(SYSTEM.format(lang=lang), prompt(task, fields, db_path), local_model(db_path),
                                 **({"opener": opener} if opener else {}))
        except local_ai.LocalError as error:
            raise AIError(str(error)) from None
        if not text:
            raise AIError(tr("Die Antwort war leer. Bitte noch einmal versuchen."))
        return add_chapters(text, fields.get("notes")) if task == "description" else text
    import anthropic
    key = api_key(db_path)
    if not key and client is None:
        raise AIError(tr("Noch kein Schlüssel von Anthropic eingetragen."))
    client = client or _client(key)
    try:
        response = client.beta.messages.create(
            model=MODEL,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                  # a declined request is retried on a fitting model
            output_config={"effort": "low"},           # short drafts: fast and cheap, quality holds
            system=SYSTEM.format(lang=lang),
            messages=[{"role": "user", "content": prompt(task, fields, db_path)}],
        )
    except anthropic.AuthenticationError:
        raise AIError(tr("Anthropic kennt diesen Schlüssel nicht. Bitte den Schlüssel prüfen.")) from None
    except anthropic.PermissionDeniedError:
        raise AIError(tr("Dieser Schlüssel darf das nicht. Ist im Anthropic-Konto Guthaben aufgeladen?")) from None
    except anthropic.RateLimitError:
        raise AIError(tr("Zu viele Anfragen gerade. Bitte in einer Minute noch einmal.")) from None
    except anthropic.BadRequestError as error:
        text = str(getattr(error, "message", "") or error)
        if "credit" in text.lower() or "balance" in text.lower():
            raise AIError(tr("Im Anthropic-Konto ist kein Guthaben. Unter console.anthropic.com → Billing aufladen.")) from None
        raise AIError(tr("Anthropic hat die Anfrage abgelehnt: {why}").format(why=text)) from None
    except anthropic.APIStatusError as error:
        raise AIError(tr("Anthropic antwortet gerade nicht (Fehler {code}). Bitte später noch einmal.").format(code=error.status_code)) from None
    except anthropic.APIConnectionError:
        raise AIError(tr("Keine Verbindung zu Anthropic. Ist das Internet an?")) from None
    if response.stop_reason == "refusal":
        raise AIError(tr("Claude möchte dazu nichts schreiben. Versuch es mit einem anderen Thema."))
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise AIError(tr("Die Antwort war leer. Bitte noch einmal versuchen."))
    return add_chapters(text, fields.get("notes")) if task == "description" else text


__all__ = ["AIError", "KEY", "MODEL", "TASKS", "LIST_TASKS", "api_key", "set_api_key", "remove_api_key",
           "provider", "set_provider", "local_model", "set_local_model", "channel_context", "prompt", "lines", "generate"]
