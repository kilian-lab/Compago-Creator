"""[[Wikilinks]] in note text: find them, rename them, turn them into clickable links.

Supported forms: [[Titel]], [[Titel|angezeigter Text]], [[Titel#Abschnitt]].
Pure Python, no Qt.
"""

import re
from urllib.parse import quote, unquote

LINK = re.compile(r"\[\[([^\[\]|#\n]+)(#[^\[\]|\n]*)?(\|[^\[\]\n]*)?\]\]")
SCHEME = "compago-note:"


def find_titles(text):
    """Distinct link targets in order of first appearance (whitespace trimmed)."""
    seen, out = set(), []
    for m in LINK.finditer(text or ""):
        title = m.group(1).strip()
        if title and title.lower() not in seen:
            seen.add(title.lower())
            out.append(title)
    return out


def rename_in(text, old, new):
    """Point every [[old…]] link at `new`, keeping sections and aliases. Case-insensitive."""
    def repl(m):
        if m.group(1).strip().lower() != old.lower():
            return m.group(0)
        return f"[[{new}{m.group(2) or ''}{m.group(3) or ''}]]"
    return LINK.sub(repl, text or "")


def to_markdown(text, exists=lambda title: True):
    """Replace wikilinks with Markdown links (compago-note:<title>) for the preview.

    Links to notes that don't exist yet get a '?' marker, like in Obsidian.
    """
    def repl(m):
        title = m.group(1).strip()
        shown = (m.group(3) or "|")[1:].strip() or title
        mark = "" if exists(title) else " ?"
        return f"[{shown}{mark}]({SCHEME}{quote(title)})"
    return LINK.sub(repl, text or "")


def title_from_url(url):
    """'compago-note:Mein%20Titel' -> 'Mein Titel' (None for other links)."""
    url = str(url)
    for scheme in (SCHEME, "nodus-note:"):          # nodus-note: = before the rename (Phase 52)
        if url.startswith(scheme):
            return unquote(url[len(scheme):])
    return None
