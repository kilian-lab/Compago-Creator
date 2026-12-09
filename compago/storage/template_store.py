"""Workspace templates: a ready-made set of projects (with tasks and milestones), lists and notes.

Built-in ones contain only neutral starting points. Own ones are saved from an existing
project, and can be exported to / imported from a JSON file. Applying only ever adds things.
"""

import json
from datetime import date, timedelta

from . import list_store, milestone_store, note_store, project_store, settings_store, task_store

KEY = "workspace_templates"
MARK = "compago_template"
MAX_ITEMS = 300

BUILTIN = {
    "Business": {"projects": [{"name": "Angebot und Kunden", "tasks": ["Angebot formulieren", "Preise festlegen",
                                                                       "Erste Kunden ansprechen"],
                               "milestones": ["Erster Auftrag"]},
                              {"name": "Finanzen", "tasks": ["Einnahmen und Ausgaben erfassen", "Rechnungen ablegen"]}],
                 "lists": [{"name": "Offene Rechnungen", "items": []}],
                 "notes": [{"title": "Geschäftsidee", "body": "## Was biete ich an?\n\n## Für wen?\n\n## Warum ich?"}]},
    "Creator": {"projects": [{"name": "Nächstes Video", "tasks": ["Thema festlegen", "Skript schreiben", "Aufnehmen",
                                                                  "Schneiden", "Thumbnail", "Hochladen"],
                              "milestones": ["Aufnahme fertig", "Video online"]}],
                "lists": [{"name": "Ausrüstung", "items": ["Kamera geladen", "Speicherkarte leer", "Mikrofon", "Licht"]}],
                "notes": [{"title": "Skript-Vorlage", "body": "## Einstieg\n\n## Hauptteil\n\n## Schluss"}]},
    "Schule": {"projects": [{"name": "Nächste Klausur", "tasks": ["Themen sammeln", "Zusammenfassung schreiben",
                                                                  "Übungsaufgaben", "Abfragen lassen"],
                             "milestones": ["Klausur"]},
                            {"name": "Referat", "tasks": ["Thema eingrenzen", "Quellen suchen", "Folien", "Üben"]}],
               "lists": [{"name": "Hausaufgaben", "items": []}],
               "notes": [{"title": "Lernplan", "body": "- [ ] Montag\n- [ ] Mittwoch\n- [ ] Freitag"}]},
    "Entwicklung": {"projects": [{"name": "Neue Software", "tasks": ["Ziel beschreiben", "Grundgerüst", "Tests",
                                                                     "Dokumentation", "Veröffentlichen"],
                                  "milestones": ["Läuft zum ersten Mal", "Version 1.0"]}],
                    "lists": [{"name": "Fehler", "items": []}, {"name": "Ideen für später", "items": []}],
                    "notes": [{"title": "Technische Entscheidungen", "body": "## Entscheidung\n\n## Warum\n\n## Alternativen"}]},
    "Persönlich": {"projects": [{"name": "Diese Woche", "tasks": ["Wochenziele festlegen", "Aufräumen", "Rückblick"]}],
                   "lists": [{"name": "Einkauf", "items": []}, {"name": "Irgendwann", "items": []}],
                   "notes": [{"title": "Wochenrückblick", "body": "## Was lief gut?\n\n## Was lerne ich daraus?"}]},
}


def _texts(values):
    return [v.strip()[:500] for v in values if isinstance(v, str) and v.strip()][:MAX_ITEMS] \
        if isinstance(values, list) else []


def clean(raw):
    """A valid template from whatever was read (unknown keys and broken parts are dropped)."""
    raw = raw if isinstance(raw, dict) else {}

    def rows(key):
        return [r for r in raw.get(key, []) if isinstance(r, dict)][:MAX_ITEMS] if isinstance(raw.get(key), list) else []
    out = {"projects": [], "lists": [], "notes": []}
    for r in rows("projects"):
        name = _texts([r.get("name")])
        if name:
            out["projects"].append({"name": name[0], "description": (_texts([r.get("description")]) or [""])[0],
                                    "tasks": _texts(r.get("tasks")), "milestones": _texts(r.get("milestones"))})
    for r in rows("lists"):
        name = _texts([r.get("name")])
        if name:
            out["lists"].append({"name": name[0], "items": _texts(r.get("items"))})
    for r in rows("notes"):
        title = _texts([r.get("title")])
        body = r.get("body")
        if title:
            out["notes"].append({"title": title[0], "body": body[:100_000] if isinstance(body, str) else ""})
    return out


def custom(db_path=None):
    stored = settings_store.get(KEY, {}, db_path)
    return {str(k): clean(v) for k, v in stored.items()} if isinstance(stored, dict) else {}


def all_templates(db_path=None):
    return {**{k: clean(v) for k, v in BUILTIN.items()}, **custom(db_path)}


def save(name, template, db_path=None):
    name = (name or "").strip()[:60]
    if not name or name in BUILTIN:
        raise ValueError("Der Name ist leer oder gehört schon einer eingebauten Vorlage.")
    templates = custom(db_path)
    templates[name] = clean(template)
    settings_store.set(KEY, templates, db_path)
    return name


def delete(name, db_path=None):
    templates = custom(db_path)
    if templates.pop(name, None) is not None:
        settings_store.set(KEY, templates, db_path)
        return True
    return False


def from_project(project_id, db_path=None):
    """A template of an existing project: texts only, no dates and no done marks."""
    p = project_store.get_project(project_id, db_path)
    if p is None:
        return clean({})
    return clean({"projects": [{
        "name": p["name"], "description": p["description"],
        "tasks": [t["text"] for t in task_store.list_tasks(db_path, project_id=project_id) if not t["parent_id"]],
        "milestones": [m["title"] for m in milestone_store.list_for(project_id, db_path)]}],
        "notes": [{"title": n["title"], "body": n["body"]}
                  for n in note_store.list_notes(db_path, project_id=project_id)]})


def apply(template, db_path=None):
    """Create everything. Returns {"projects": [ids], "lists": n, "notes": n}."""
    t = clean(template)
    made = {"projects": [], "lists": 0, "notes": 0}
    for p in t["projects"]:
        pid = project_store.add_project(p["name"], db_path, description=p["description"])
        made["projects"].append(pid)
        for text in p["tasks"]:
            task_store.add_task(text, db_path, project_id=pid)
        for title in p["milestones"]:
            milestone_store.add(pid, title, db_path)
    for entry in t["lists"]:
        list_id = list_store.add_list(entry["name"], db_path)
        for item in entry["items"]:
            list_store.add_item(list_id, item, db_path)
        made["lists"] += 1
    for n in t["notes"]:
        note_store.add_note(n["title"], n["body"], db_path,
                            project_id=made["projects"][0] if made["projects"] else None)
        made["notes"] += 1
    return made


def export_json(name, template):
    return json.dumps({MARK: 1, "name": name, **clean(template)}, indent=2, ensure_ascii=False)


def import_json(text, db_path=None):
    """Store an exported template. Returns its name ("X 2" if taken). ValueError if it is not one."""
    data = json.loads(text)
    if isinstance(data, dict) and "nodusos_template" in data:     # exported before the rename (Phase 52)
        data[MARK] = data.pop("nodusos_template")
    if not isinstance(data, dict) or MARK not in data:
        raise ValueError("Keine Compago-Vorlage")
    base = str(data.get("name") or "Vorlage").strip()[:50] or "Vorlage"
    taken, name, n = all_templates(db_path), base, 2
    while name in taken:
        name = f"{base} {n}"
        n += 1
    return save(name, data, db_path)
