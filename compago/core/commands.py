"""Command bar matching: turn typed text into a ranked list of things to start.

Pure Python (no Qt), so it is easy to test.
"""

from dataclasses import dataclass
from compago.i18n import tr

# Leading verbs people naturally type; they don't change WHAT is meant.
VERBS = ("starte ", "start ", "öffne ", "oeffne ", "open ", "los ")
TOP_KINDS = ("workspace", "feature")      # these win ties against single items
MORE_KINDS = ("idea", "file", "post")             # Phase 55: notes, lists, inbox, goals … are gone from the app
ITEM_KINDS = ("project", "task", "event") + MORE_KINDS   # workspace data, opened in their feature
CREATE_KINDS = ("create_task", "create_idea", "create_project")
FILTERS = {            # "idee: solar" only finds ideas
    "projekt": "project", "aufgabe": "task", "termin": "event", "idee": "idea", "datei": "file", "beitrag": "post"}
KIND_LABEL = {"project": tr("Projekt"), "task": tr("Aufgabe"), "note": tr("Notiz"), "list": tr("Liste")}


@dataclass
class Command:
    label: str           # what the dropdown shows, e.g. "Workspace starten: Aufnahme"
    name: str            # what is matched against, e.g. "Aufnahme"
    kind: str            # 'workspace', 'feature', 'app', 'folder' or 'url'
    target: object       # workspace id, feature id, or the path/URL to open
    keywords: tuple = () # extra words that also match (features)
    text: str = ""       # longer text searched with a lower score (note bodies, descriptions)


def build_commands(workspaces, launchers=(), features=()):
    """All startable things: workspaces, features, workspace items, quick-start entries.

    `features` are registry entries with id, title and keywords.
    """
    # Order matters on equal scores: workspaces first ("Starte Auf…" = Aufnahme, not
    # Aufgaben), then features, then single items.
    commands = []
    for ws in workspaces:
        commands.append(Command(tr("Workspace starten: {name}", name=ws["name"]), ws["name"], "workspace", ws["id"]))
    commands += [Command(tr("{name} öffnen", name=f.title), f.title, "feature", f.id, tuple(f.keywords))
                 for f in features]
    seen = set()
    for ws in workspaces:
        for item in ws["items"]:
            key = (item["kind"], item["path"].lower())
            if key not in seen:
                seen.add(key)
                commands.append(Command(tr("Öffnen: {name}", name=item["name"]), item["name"], item["kind"], item["path"]))
    for launcher in launchers:
        key = ("app", launcher["path"].lower())
        if key not in seen:
            seen.add(key)
            commands.append(Command(tr("Öffnen: {name}", name=launcher["name"]), launcher["name"], "app", launcher["path"]))
    return commands


def item_commands(projects=(), tasks=(), events=(), others=()):
    """Search entries for workspace data: "Projekt: Solar", "Aufgabe: Skript" …"""
    out = []
    for p in projects:
        out.append(Command(tr("Projekt: {name}", name=p["name"]), p["name"], "project", p["id"],
                           text=p.get("description") or ""))
    for t in tasks:
        state = " (" + tr("erledigt") + ")" if t.get("done") else ""
        out.append(Command(tr("Aufgabe: {name}", name=t["text"]) + state, t["text"], "task", t["id"],
                           text=t.get("description") or ""))
    for e in events:
        when = e["start_date"][8:10] + "." + e["start_date"][5:7] + "." + (f" {e['start_time']}" if e.get("start_time") else "")
        out.append(Command(tr("Termin: {name}", name=e["title"]) + f" ({when.strip()})", e["title"], "event", e["id"],
                           text=e.get("description") or ""))
    for kind, word, title, item_id, text in others:          # ideas, files, posts …
        out.append(Command(f"{word}: {title}", title, kind, item_id, text=text or ""))
    return out


def create_commands(text):
    """Quick-create entries for what was typed (shown after the matches)."""
    title = text.strip()
    for verb in VERBS + ("neue ", "neues ", "neu "):
        if title.lower().startswith(verb):
            title = title[len(verb):].strip()
    if not title:
        return []
    return [Command(tr("Neue Aufgabe: „{name}“", name=title), title, "create_task", title),
            Command(tr("Neue Idee: „{name}“", name=title), title, "create_idea", title),
            Command(tr("Neues Projekt: „{name}“", name=title), title, "create_project", title)]


def _clean(text):
    text = text.strip().lower()
    for verb in VERBS:
        if text.startswith(verb):
            return text[len(verb):].strip()
    return text


def score(query, name):
    """0 = no match; higher = better. Query must already be cleaned."""
    name = name.lower()
    if not query:
        return 0
    if name == query:
        return 100
    if name.startswith(query):
        return 80
    if any(word.startswith(query) for word in name.split()):
        return 60
    if query in name:
        return 40
    return 0


def split_filter(text):
    """"notiz: solar" -> ("note", "solar"); without a known word before ":" -> (None, text)."""
    head, sep, rest = (text or "").partition(":")
    kind = FILTERS.get(head.strip().lower()) if sep else None
    return (kind, rest.strip()) if kind and rest.strip() else (None, text)


def match_commands(text, commands, limit=6):
    """Best matches first; workspaces win ties (so "Aufnahme" starts the workspace)."""
    kind, text = split_filter(text)
    if kind:
        commands = [c for c in commands if c.kind == kind]
    query = _clean(text)
    ranked = []
    for index, cmd in enumerate(commands):
        points = max([score(query, cmd.name)] + [score(query, k) for k in cmd.keywords])
        if not points and len(query) >= 3 and query in cmd.text.lower():
            points = 20                       # found in the text, not the title
        if points:
            bonus = 5 if cmd.kind in TOP_KINDS else 0
            ranked.append((-(points + bonus), index, cmd))
    ranked.sort(key=lambda t: (t[0], t[1]))
    return [cmd for _, _, cmd in ranked[:limit]]


def category(cmd):
    """Group name for the dropdown: 'Starten', 'Projekte', 'Aufgaben', 'Notizen' …"""
    return {"project": tr("Projekte"), "task": tr("Aufgaben"), "event": tr("Termine"), "idea": tr("Ideen"),
            "file": tr("Mediathek"), "post": tr("Beiträge"),
            "feature": tr("Bereiche")}.get(cmd.kind, tr("Neu anlegen") if cmd.kind in CREATE_KINDS else tr("Starten"))


def search_commands(text, commands, limit=8, create=True):
    """Global search for the command bar: best matches, grouped by category (the group
    with the best hit first), then quick-create entries for the typed text."""
    matches = match_commands(text, commands, limit=limit)
    order = []
    for cmd in matches:
        if category(cmd) not in order:
            order.append(category(cmd))
    grouped = sorted(matches, key=lambda c: order.index(category(c)))   # stable within a group
    query = _clean(text)
    exact = matches and matches[0].name.lower() == query
    if create and query and not exact and split_filter(text)[0] is None:
        grouped += create_commands(text)      # original spelling, not the lowercased query
    return grouped
