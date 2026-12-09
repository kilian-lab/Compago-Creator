"""Workflow rules without Qt and without the database: catalog, conditions, templates,
schedules and the step runner.

A workflow = one trigger + a list of steps:
  {"type": "action", "action": "create_task", "params": {...}, "retries": 1, "on_error": "stop"}
  {"type": "condition", "field": "project.status", "op": "==", "value": "fertig", "else_skip": 0}
      false -> skip the next `else_skip` steps (0 = stop the run: "übersprungen")
  {"type": "delay", "seconds": 600}           -> the run waits, then continues
  {"type": "approval", "text": "Wirklich?"}   -> the run waits for "Freigeben" in Compago

Workflows only touch Compago data (tasks, notes, projects, inbox, files collection,
notifications). They never run programs, delete files or call the internet.
"""

import re
from datetime import datetime, timedelta

from .dates import WEEKDAYS_SHORT
from compago.i18n import tr

TRIGGERS = [  # (key, label, config fields)
    ("manual", tr("Manuell (Knopf „Ausführen“)"), []),
    ("schedule", tr("Zeitplan"), ["mode", "time", "weekday", "minutes"]),
    ("task_created", tr("Neue Aufgabe angelegt"), []),
    ("task_completed", tr("Aufgabe erledigt"), []),
    ("note_created", tr("Neue Notiz angelegt"), []),
    ("project_created", tr("Neues Projekt angelegt"), []),
    ("project_status_changed", tr("Projektstatus geändert"), ["to"]),
    ("inbox_captured", tr("Neues in der Inbox"), ["kind"]),
    ("file_detected", tr("Neue Datei in einem Ordner"), ["folder"]),
]
TRIGGER_LABEL = {k: t for k, t, _ in TRIGGERS}
NOT_SUPPORTED = {
    "webhook": tr("Externe Webhooks bräuchten einen Server, der aus dem Netz erreichbar ist – bewusst nicht gebaut."),
    "app_event": tr("Ereignisse anderer Programme: erst mit Integrationen (P5)."),
}
ACTIONS = [  # (key, label, params)
    ("create_task", tr("Aufgabe anlegen"), ["text", "due", "project"]),
    ("create_note", tr("Notiz anlegen"), ["title", "body", "folder"]),
    ("notify", tr("Mitteilung zeigen"), ["title", "body"]),
    ("add_to_inbox", tr("In die Inbox legen"), ["text"]),
    ("set_project_status", tr("Projektstatus setzen"), ["status"]),
    ("archive_project", tr("Projekt archivieren"), []),
    ("complete_project_if_done", tr("Projekt fertig, wenn alle Aufgaben erledigt"), []),
    ("convert_inbox", tr("Inbox-Eintrag umwandeln"), ["kind"]),
    ("collect_file", tr("Datei zur Sammlung"), ["project"]),
    ("project_report", tr("Projektbericht als Notiz"), ["title"]),
    ("creator_report", tr("Creator-Bericht als Notiz"), ["title"]),
    ("daily_overview", tr("Tagesüberblick als Notiz"), ["title"]),
]
ACTION_LABEL = {k: t for k, t, _ in ACTIONS}
OPS = [("==", tr("ist")), ("!=", tr("ist nicht")), ("contains", tr("enthält")), (">", tr("größer als")),
       ("<", tr("kleiner als")), ("empty", tr("ist leer")), ("not_empty", tr("ist nicht leer"))]
OP_LABEL = dict(OPS)
WEEKDAYS = [tr("Mo"), tr("Di"), tr("Mi"), tr("Do"), tr("Fr"), tr("Sa"), tr("So")]
MAX_STEPS_PER_RUN = 200
PLACEHOLDER = re.compile(r"\{([a-z_]+(?:\.[a-z_]+)*)\}")


# --- context & templates -------------------------------------------------------------------
def lookup(ctx, path):
    """'project.name' -> ctx['project']['name'] (None if missing)."""
    value = ctx
    for part in path.split("."):
        if isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return None
    return value


def render(text, ctx):
    """'Upload für {project.name}' -> 'Upload für Solar'. Unknown placeholders stay empty."""
    if not isinstance(text, str):
        return text
    return PLACEHOLDER.sub(lambda m: "" if lookup(ctx, m.group(1)) is None else str(lookup(ctx, m.group(1))), text)


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def evaluate(step, ctx):
    value = lookup(ctx, step.get("field", ""))
    op, target = step.get("op", "=="), render(str(step.get("value", "")), ctx)
    if op == "empty":
        return value in (None, "", [], 0, False)
    if op == "not_empty":
        return value not in (None, "", [], 0, False)
    if op in (">", "<"):
        a, b = _number(value), _number(target)
        if a is None or b is None:
            return False
        return a > b if op == ">" else a < b
    text = "" if value is None else str(value)
    if isinstance(value, bool):
        text = "true" if value else "false"
    if op == "contains":
        return target.lower() in text.lower()
    equal = text.lower() == target.lower()
    return equal if op == "==" else not equal


# --- describing (for the editor and the log) ---------------------------------------------
def describe_trigger(trigger_type, config):
    config = config or {}
    label = tr(TRIGGER_LABEL.get(trigger_type, trigger_type))
    if trigger_type == "schedule":
        mode = config.get("mode", "daily")
        if mode == "interval":
            return tr("Alle {n} Minuten", n=config.get("minutes", 60))
        if mode == "weekly":
            return tr("Jeden {day} um {time}", day=WEEKDAYS_SHORT[int(config.get("weekday", 0))], time=config.get("time", "09:00"))
        return tr("Täglich um {time}", time=config.get("time", "08:00"))
    if trigger_type == "project_status_changed" and config.get("to"):
        return f"{label} → {tr(config['to'])}"
    if trigger_type == "inbox_captured" and config.get("kind"):
        return f"{label} ({config['kind']})"
    if trigger_type == "file_detected":
        return f"{label}: {config.get('folder') or '–'}"
    return label


def describe_step(step):
    t = step.get("type")
    if t == "condition":
        tail = "" if step.get("op") in ("empty", "not_empty") else f" „{step.get('value', '')}“"
        skip = step.get("else_skip", 0)
        other = tr("sonst Ende") if not skip else tr("sonst {n} Schritt(e) überspringen", n=skip)
        return tr("Wenn {field} {op}", field=step.get("field"), op=tr(OP_LABEL.get(step.get("op"), step.get("op")))) \
            + f"{tail} ({other})"
    if t == "delay":
        seconds = int(step.get("seconds", 0))
        return tr("Warten: {n} Min.", n=seconds // 60) if seconds >= 60 else tr("Warten: {n} s", n=seconds)
    if t == "approval":
        return tr("Freigabe abwarten: {name}", name=step.get("text", ""))
    params = ", ".join(f"{k}={v}" for k, v in (step.get("params") or {}).items() if v not in (None, ""))
    extra = []
    if step.get("retries"):
        extra.append(tr("{n}× wiederholen", n=step["retries"]))
    if step.get("on_error") == "continue":
        extra.append(tr("Fehler ignorieren"))
    return tr(ACTION_LABEL.get(step.get("action"), step.get("action"))) + (f" ({params})" if params else "") + \
        (f" – {', '.join(extra)}" if extra else "")


# --- schedule ------------------------------------------------------------------------------
def schedule_due(config, last_run, now):
    """Is a scheduled workflow due? last_run: datetime of the last run or None."""
    mode = (config or {}).get("mode", "daily")
    if mode == "interval":
        minutes = max(int(config.get("minutes", 60)), 1)
        return last_run is None or now - last_run >= timedelta(minutes=minutes)
    hh, mm = (config.get("time") or "08:00").split(":")
    slot = now.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
    if mode == "weekly":
        slot -= timedelta(days=(now.weekday() - int(config.get("weekday", 0))) % 7)
    if now < slot:
        return False
    return last_run is None or last_run < slot


def trigger_matches(trigger_type, config, event, payload):
    if trigger_type != event:
        return False
    config = config or {}
    if event == "project_status_changed" and config.get("to"):
        return payload.get("new") == config["to"]
    if event == "inbox_captured" and config.get("kind"):
        return (payload.get("inbox") or {}).get("kind") == config["kind"]
    return True


# --- running steps -----------------------------------------------------------------------
def run_steps(steps, ctx, perform, start=0):
    """Run steps from `start` until done, a wait, or an error.

    perform(action, params, ctx) does one action and returns a short text for the log.
    Returns {"status": ok|skipped|failed|waiting, "next": index, "wait": {...} or None,
             "log": [lines], "error": text or None}.
    """
    log, i, guard = [], start, 0
    while i < len(steps):
        guard += 1
        if guard > MAX_STEPS_PER_RUN:
            return {"status": "failed", "next": i, "wait": None, "log": log,
                    "error": tr("Zu viele Schritte – Abbruch")}
        step = steps[i]
        kind = step.get("type")
        if kind == "condition":
            ok = evaluate(step, ctx)
            log.append(f"{i + 1}. {describe_step(step)} → {tr('ja') if ok else tr('nein')}")
            if not ok:
                skip = int(step.get("else_skip", 0) or 0)
                if skip <= 0:
                    return {"status": "skipped", "next": i + 1, "wait": None, "log": log, "error": None}
                i += 1 + skip
                continue
        elif kind == "delay":
            log.append(f"{i + 1}. {describe_step(step)}")
            return {"status": "waiting", "next": i + 1, "log": log, "error": None,
                    "wait": {"kind": "delay", "seconds": int(step.get("seconds", 0))}}
        elif kind == "approval":
            log.append(f"{i + 1}. {describe_step(step)}")
            return {"status": "waiting", "next": i + 1, "log": log, "error": None,
                    "wait": {"kind": "approval", "text": render(step.get("text", ""), ctx)}}
        elif kind == "action":
            params = {k: render(v, ctx) for k, v in (step.get("params") or {}).items()}
            attempts = 1 + max(int(step.get("retries", 0) or 0), 0)
            for attempt in range(1, attempts + 1):
                try:
                    result = perform(step.get("action"), params, ctx)
                    log.append(f"{i + 1}. {tr(ACTION_LABEL.get(step.get('action'), step.get('action')))}: {result}")
                    break
                except Exception as error:      # noqa: BLE001 – every failure is reported, not raised
                    text = explain(error)
                    log.append(f"{i + 1}. " + tr("Fehler (Versuch {n}/{total}): {error}", n=attempt, total=attempts, error=text))
                    if attempt == attempts:
                        if step.get("on_error") == "continue":
                            log.append(f"{i + 1}. " + tr("Fehler ignoriert, weiter"))
                        else:
                            return {"status": "failed", "next": i, "wait": None, "log": log, "error": text}
        else:
            log.append(f"{i + 1}. " + tr("Unbekannter Schritt „{name}“ übersprungen", name=kind))
        i += 1
    return {"status": "ok", "next": len(steps), "wait": None, "log": log, "error": None}


def explain(error):
    """A short German explanation for the log."""
    if isinstance(error, KeyError):
        return tr("Im Auslöser fehlt „{name}“ (passt der Auslöser zur Aktion?)", name=error.args[0])
    if isinstance(error, ValueError):
        return tr("Ungültiger Wert: {error}", error=error)
    if isinstance(error, FileNotFoundError):
        return tr("Datei nicht gefunden: {path}", path=error.filename)
    return f"{type(error).__name__}: {error}"


def due_date(text, today):
    """'' -> None, 'today'/'heute' -> today, '+3' -> in 3 days, or an ISO date."""
    text = (text or "").strip().lower()
    if not text:
        return None
    if text in ("today", "heute"):
        return today.isoformat()
    if text.startswith("+") and text[1:].isdigit():
        return (today + timedelta(days=int(text[1:]))).isoformat()
    return text


# --- templates (Part 7.4) ------------------------------------------------------------------
def templates():
    """Built-in examples. Each: (name, trigger_type, trigger_config, steps)."""
    return [
        (tr("Aufgabe bei neuem Projekt"), "project_created", {},
         [{"type": "action", "action": "create_task",
           "params": {"text": tr("Ziel und erste Schritte für {project.name} festlegen"), "due": "+2",
                      "project": "trigger"}}]),
        (tr("Täglicher Projektbericht"), "schedule", {"mode": "daily", "time": "18:00"},
         [{"type": "action", "action": "project_report", "params": {"title": tr("Projektbericht {date}")}}]),
        (tr("Deadline-Erinnerung"), "schedule", {"mode": "daily", "time": "08:00"},
         [{"type": "condition", "field": "deadlines_soon", "op": "not_empty", "value": "", "else_skip": 0},
          {"type": "action", "action": "notify",
           "params": {"title": tr("Deadlines in 3 Tagen"), "body": "{deadlines_soon}"}}]),
        (tr("Importierte Dateien sammeln"), "file_detected", {"folder": ""},
         [{"type": "action", "action": "collect_file", "params": {}},
          {"type": "action", "action": "add_to_inbox", "params": {"text": "{file.path}"}}]),
        (tr("Wöchentlicher Creator-Bericht"), "schedule", {"mode": "weekly", "weekday": 6, "time": "18:00"},
         [{"type": "action", "action": "creator_report", "params": {"title": tr("Creator-Bericht {date}")}}]),
        (tr("Fertige Projekte archivieren"), "project_status_changed", {"to": "fertig"},
         [{"type": "approval", "text": tr("„{project.name}“ ist fertig. Archivieren?")},
          {"type": "action", "action": "archive_project", "params": {}}]),
        (tr("Täglicher Überblick"), "schedule", {"mode": "daily", "time": "07:30"},
         [{"type": "action", "action": "daily_overview", "params": {"title": tr("Tag {date}")}}]),
        (tr("Ideen aus der Inbox zu Aufgaben"), "inbox_captured", {"kind": "idee"},
         [{"type": "action", "action": "convert_inbox", "params": {"kind": "task"}}]),
        (tr("Projektfortschritt aktualisieren"), "task_completed", {},
         [{"type": "condition", "field": "project.id", "op": "not_empty", "value": "", "else_skip": 0},
          {"type": "action", "action": "complete_project_if_done", "params": {}}]),
    ]


def parse_iso(text):
    return datetime.fromisoformat(text) if text else None
