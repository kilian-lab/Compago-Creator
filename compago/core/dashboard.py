"""The layout of Home without Qt: boards ("Ansichten") with widgets, sizes and order.

state  = {"active": 0, "boards": [board, …]}
board  = {"name": "Standard", "widgets": [widget, …]}
widget = {"id": 1, "type": "tasks", "w": 3, "tall": False, "config": {...}}

Widths are columns of a 12-column grid. `clean` repairs whatever was stored, so a damaged
setting can never stop Home from opening.
"""

import copy

WIDGETS = {                     # type: (title, what it shows)
    "start": ("Erste Schritte", "Was man am Anfang einmal macht – hakt sich selbst ab"),
    "streak": ("Serie & Erfolge", "Tage in Folge mit erledigter Aufgabe und die nächsten Erfolge"),
    "next_up": ("Jetzt dran", "Die eine nächste Aufgabe – erledigen, fokussieren, später"),
    "blitz": ("Kurz notiert", "Zwischendurch notieren: Enter speichert, du bleibst hier"),
    "dayplan": ("Tagesplan", "Termine und gearbeitete Zeit von heute auf einer Linie"),
    "week": ("Wochenbilanz", "Zeit pro Projekt, Fokus und Erledigtes dieser Woche"),
    "continue": ("Weitermachen", "Woran du zuletzt gearbeitet hast"),
    "tasks": ("Heute", "Aufgaben und Termine von heute"),
    "projects": ("Projekte", "Aktive Projekte mit Fortschritt"),
    "system": ("System", "CPU, GPU, RAM, Netzwerk"),
    "processes": ("Prozesse", "Programme mit der meisten Last"),
    "channel": ("Kanal heute", "YouTube (noch nicht verbunden)"),
    "calendar": ("Kalender", "Termine der nächsten 7 Tage"),
    "deadlines": ("Fristen", "Was in den nächsten 14 Tagen fällig ist"),
    "recent_projects": ("Zuletzt bearbeitet", "Projekte, an denen du zuletzt warst"),
    "activity": ("Aktivität", "Was zuletzt passiert ist"),
    "activity_graph": ("Aktivität (14 Tage)", "Einträge pro Tag als Balken"),
    "focus": ("Fokus", "Fokuszeit heute"),
    "files": ("Mediathek", "Zuletzt gesammelte Medien"),
    "links": ("Schnellstart", "Deine Programme und Ordner"),
    "ideas": ("Ideen", "Neueste Ideen"),
    "creator_week": ("Diese Woche", "Veröffentlicht, geplant, Ideen und Überfälliges"),
    "upcoming_posts": ("Als Nächstes", "Beiträge der nächsten 7 Tage"),
    "growth": ("Wachstum", "Follower je Plattform und die Veränderung"),
    "hero": ("Deine Woche", "Große Karte mit Fortschrittsring: veröffentlicht von geplant"),
    "kpis": ("Kennzahlen", "Follower, Aufrufe, Veröffentlicht, Geplant – mit Verlauf"),
    "growth_chart": ("Wachstum (30 Tage)", "Follower oder Aufrufe als Flächendiagramm"),
    "post_mix": ("Beitrags-Mix", "Beiträge je Plattform als Ring"),
    "obs": ("OBS Studio", "Aufnahme, Livestream und Szenen steuern"),
    "text": ("Text", "Ein eigener Text"),
    "section": ("Abschnitt", "Eine Überschrift über die ganze Breite"),
}
MANY = ("text", "section")                  # may be on a board more than once
WIDTHS = (3, 4, 6, 8, 12)
WIDTH_LABEL = {3: "¼", 4: "⅓", 6: "½", 8: "⅔", 12: "Voll"}
ROWS = (3, 5, 8, 12)
NARROW = 1000                               # below this many pixels widgets get wider
MAX_BOARDS = 8

PRESETS = {
    "Creator": [("hero", 8), ("calendar", 4), ("kpis", 12), ("growth_chart", 8), ("post_mix", 4),
                ("upcoming_posts", 6), ("ideas", 6)],                  # Phase 58: the studio look
    "Standard": [("next_up", 6), ("blitz", 6), ("tasks", 4), ("dayplan", 8), ("streak", 4),
                 ("deadlines", 4), ("week", 4), ("continue", 4)],
    "Fokus": [("tasks", 6), ("focus", 3), ("calendar", 3), ("deadlines", 6), ("next_up", 6)],
    "Kreativ": [("ideas", 6), ("files", 6), ("projects", 4), ("blitz", 4), ("links", 4)],
    "Überblick": [("calendar", 4), ("deadlines", 4), ("week", 4),
                  ("activity_graph", 8), ("activity", 4)],
    "Klassisch": [("tasks", 3), ("projects", 3), ("ideas", 3), ("files", 3),       # Home before Phase 34,
                  ("system", 4), ("processes", 4), ("channel", 4)],                 # Phase 55: ideas/media
    "System": [("system", 4), ("processes", 4), ("channel", 4), ("activity", 12)],
    "Leer": [],
}


def widget(kind, width, number, config=None):
    return {"id": number, "type": kind, "w": width, "tall": False, "config": dict(config or {})}


def new_board(name, preset="Standard"):
    return {"name": name, "widgets": [widget(k, w, i + 1) for i, (k, w) in enumerate(PRESETS[preset])]}


def default():
    return {"active": 0, "boards": [new_board("Creator", "Creator"), new_board("Standard"),
                                    new_board("System", "System")]}


def add_creator_board(state):
    """Phase 55: put a "Creator" view first and show it, unless one exists. Other views stay as they are."""
    if any(b["name"] == "Creator" for b in state["boards"]):
        return False
    if len(state["boards"]) >= MAX_BOARDS:
        return False
    state["boards"].insert(0, new_board("Creator", "Creator"))
    state["active"] = 0
    return True


OLD_CREATOR = [("creator_week", 8), ("growth", 4), ("upcoming_posts", 6), ("ideas", 6), ("next_up", 6),
               ("files", 6)]                                      # the Creator view of Phase 55


def studio_upgrade(state):
    """Phase 58: an untouched Creator view of Phase 55 becomes the new studio view. A view the
    user changed stays as it is. Returns True if something changed."""
    changed = False
    for b in state["boards"]:
        if [(w["type"], w["w"]) for w in b["widgets"]] == OLD_CREATOR and not any(
                w["config"] or w["tall"] for w in b["widgets"]):
            b["widgets"] = new_board(b["name"], "Creator")["widgets"]
            changed = True
    return changed


def first_start():
    """The very first Home of a new user: the standard views with "Erste Schritte" on top."""
    state = default()
    widgets = state["boards"][0]["widgets"]
    widgets.insert(0, widget("start", 12, max(w["id"] for w in widgets) + 1))
    return state


def drop_kind(state, kind):
    """Take every widget of this kind off every view. True if something went."""
    gone = False
    for b in state["boards"]:
        kept = [w for w in b["widgets"] if w["type"] != kind]
        gone |= len(kept) != len(b["widgets"])
        b["widgets"] = kept
    return gone


# The standard view before Phase 34 (12.2026). A board that still looks exactly like it was
# never changed by hand, so it may move to the new standard; a changed board is left alone.
OLD_STANDARD = [("tasks", 3), ("projects", 3), ("notes", 3), ("inbox", 3),     # frozen: never change
                ("system", 4), ("processes", 4), ("channel", 4)]


def upgrade(state):
    """Untouched old standard -> new standard plus a "System" view (the PC readings move
    there). Returns True if something changed."""
    changed = False
    old = [x for x in OLD_STANDARD if x[0] in WIDGETS]     # Phase 55: clean() already dropped notes/inbox
    for b in state["boards"]:
        if [(w["type"], w["w"]) for w in b["widgets"]] in (OLD_STANDARD, old) and not any(
                w["config"] or w["tall"] for w in b["widgets"]):
            b["widgets"] = new_board("", "Standard")["widgets"]
            changed = True
    if changed and len(state["boards"]) < MAX_BOARDS and not any(
            {"system", "processes"} <= {w["type"] for w in b["widgets"]} for b in state["boards"]):
        state["boards"].append(new_board("System", "System"))
    return changed


def _clean_config(raw):
    raw = raw if isinstance(raw, dict) else {}
    out = {}
    if raw.get("rows") in ROWS:
        out["rows"] = raw["rows"]
    for key, limit in (("title", 60), ("text", 4000)):
        if isinstance(raw.get(key), str) and raw[key].strip():
            out[key] = raw[key][:limit]
    return out


def clean(state):
    if not isinstance(state, dict) or not isinstance(state.get("boards"), list):
        return default()
    boards = []
    for b in state["boards"][:MAX_BOARDS]:
        if not isinstance(b, dict):
            continue
        widgets, used = [], set()
        for raw in b.get("widgets") if isinstance(b.get("widgets"), list) else []:
            kind = raw.get("type") if isinstance(raw, dict) else None
            if kind not in WIDGETS or (kind in used and kind not in MANY):
                continue
            used.add(kind)
            w = widget(kind, raw.get("w") if raw.get("w") in WIDTHS else 4, len(widgets) + 1,
                       _clean_config(raw.get("config")))
            w["tall"] = bool(raw.get("tall"))
            widgets.append(w)
        name = b.get("name") if isinstance(b.get("name"), str) and b["name"].strip() else "Ansicht"
        boards.append({"name": name.strip()[:40], "widgets": widgets})
    if not boards:
        return default()
    active = state.get("active")
    ok = isinstance(active, int) and 0 <= active < len(boards)
    return {"active": active if ok else 0, "boards": boards}


def board(state):
    return state["boards"][state["active"]]


def available(b):
    """Types that can still be added to this board."""
    used = {w["type"] for w in b["widgets"]}
    return [k for k in WIDGETS if k in MANY or k not in used]


def add(b, kind, width=4):
    if kind not in available(b):
        return None
    number = max([w["id"] for w in b["widgets"]] + [0]) + 1
    new = widget(kind, 12 if kind == "section" else width, number)
    b["widgets"].append(new)
    return new


def remove(b, widget_id):
    b["widgets"] = [w for w in b["widgets"] if w["id"] != widget_id]


def move(b, widget_id, before_id=None):
    """Put a widget before another one (None = at the end)."""
    if widget_id == before_id:
        return
    item = next((w for w in b["widgets"] if w["id"] == widget_id), None)
    if item is None:
        return
    rest = [w for w in b["widgets"] if w["id"] != widget_id]
    index = next((i for i, w in enumerate(rest) if w["id"] == before_id), len(rest))
    rest.insert(index, item)
    b["widgets"] = rest


def place(widgets, pixels):
    """[(widget, row, column, span)] in a 12-column grid. In a narrow window small widgets take
    half a row, the others a full one. A row's last widget is stretched, so there are no holes at the right."""
    rows, current, used = [], [], 0
    for w in widgets:
        span = w["w"] if pixels >= NARROW else (6 if w["w"] <= 4 else 12)
        if used + span > 12:
            rows.append((current, used))
            current, used = [], 0
        current.append([w, used, span])
        used += span
    if current:
        rows.append((current, used))
    out = []
    for r, (items, used) in enumerate(rows):
        if len(items) > 1 or len(rows) > 1 or used >= 8:
            items[-1][2] += 12 - used
        out += [(w, r, c, span) for w, c, span in items]
    return out


def copy_state(state):
    return copy.deepcopy(state)
