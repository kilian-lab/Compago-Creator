"""KI-Assistent mit Zugriff auf Compago (v0.63.0, 09.12.2026: "der AI assistent soll auf alles
zugreifen können, z. B. Dinge analysieren und Termine eintragen").

A chat in the Tools tab. The model gets tools that read the creator's data (calendar, tasks,
projects, posts, ideas, numbers, notes, contacts, goals) and tools that ADD things (an event,
a task, a post, an idea, a note) or tick a task off. There is no tool that deletes or
overwrites: whatever the assistant does can be seen and undone by hand. Every write is listed
under the answer ("Eingetragen: …").

Two engines, the same tools: Claude (manual tool loop over the Messages API, so the server-side
fallback of claude_ai stays) and a local model through Ollama's tool calling. No Qt here: a chat
turn runs in a worker thread.

v0.69.0 (developer, 18.12.2026: "wenn du dem KI Assistant die Erlaubnis gibst, dass er auch Dinge
machen kann … das geht dann nur für Claude"): the assistant can ACT in all of Compago – projects,
notes, tasks, a focus timer, the Mediathek, pages – but only after the creator switched on
"Darf handeln" (setting `ai_may_act`, off by default) and only with Claude. Without the switch,
and always with a local model, it only reads. Deleting never happens in the worker: a delete tool
only asks, and the creator confirms it with a click under the answer (`Request("confirm")`).
Things only the window can do (start the focus timer, open a page or a file) come back as
`Request`s that the page carries out when the turn is over.
"""

import json
from datetime import date, datetime, timedelta

from dataclasses import dataclass, field

from ..core import calendar, files, focus, platforms
from ..i18n import LANGUAGES, language, tr
from ..storage import (contact_store, content_store, event_store, file_store, focus_store, goal_store, note_store,
                       post_store, project_store, settings_store, stats_store, task_store)
from . import claude_ai, local_ai

MAX_STEPS = 12                     # tool rounds per message: plenty for "look up, then add three things"
LIST_LIMIT = 60                    # rows per tool answer; the model asks again with filters if it needs more

ACT_KEY = "ai_may_act"             # the creator's permission: off until they switch it on

SYSTEM = (
    "You are the assistant inside Compago Creator, a desktop app where a content creator plans posts, "
    "tasks, appointments, projects and ideas, keeps notes and media files, runs a focus timer and follows "
    "their numbers. Today is {today} ({weekday}); each message starts with the current time.\n\n"
    "- Look things up with the tools before you answer questions about the creator's data. Never invent "
    "data, numbers, dates or ids.\n"
    "{rights}\n"
    "- Only fill in what the creator said or what clearly follows from it (no invented end times, reminders "
    "or descriptions).\n"
    "- For analysis: work with the numbers the tools return, name the concrete numbers and dates, keep it "
    "short and give 2 or 3 concrete next steps.\n"
    "- Answer in {lang}, in plain text without Markdown headings or tables."
)
RIGHTS_ACT = (
    "- The creator allowed you to act in Compago. When they ask you to add, plan, start, open or change "
    "something, do it with the tools right away, then say in one short line what you did (title, date, time). "
    "Turn relative dates (\"tomorrow\", \"next Friday\") into real dates from today's date. If something "
    "essential is missing (for an appointment: the day), ask first instead of guessing.\n"
    "- Deleting only asks: the creator confirms it with a button under your answer. Say that it waits for "
    "their click; never claim something is deleted.\n"
    "- Only act when the creator asks for it. Looking things up never needs an action."
)
RIGHTS_READ = (
    "- You can only look, not change anything: the creator has not allowed you to act{why}. If they ask you "
    "to add, start, open, change or delete something, say in one line that you would need the switch "
    "\"{switch}\" above the chat (only with Claude), and tell them where to do it by hand in Compago."
)
SWITCH = "Darf handeln"


def may_act(db_path=None):
    """Did the creator allow the assistant to act? (Off by default.)"""
    return bool(settings_store.get(ACT_KEY, False, db_path))


def set_may_act(on, db_path=None):
    settings_store.set(ACT_KEY, bool(on), db_path)


@dataclass
class Request:
    """Something only the window can do, carried out when the turn is over.
    kind: "focus" (minutes, project_id), "stop_focus", "page" (key), "file" (file_id, play),
    "confirm" (tool, args, title: a delete that waits for the creator's click)."""
    kind: str
    data: dict = field(default_factory=dict)
    line: str = ""


# --- tools ------------------------------------------------------------------------------------
def _obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


DATE = {"type": "string", "description": "Date as YYYY-MM-DD"}
TIME = {"type": "string", "description": "Time as HH:MM (24 h)"}
PLATFORM_IDS = [p.id for p in platforms.PLATFORMS]
MEDIA_CATEGORIES = list(files.CATEGORY_NAMES)
# pages the assistant may open (feature ids, test_ai_agent checks them against FEATURES)
PAGES = ("home", "ideas", "planner", "files", "projects", "tasks", "calendar", "focus", "analytics", "youtube",
         "time", "notifications")
DELETABLE = {"task": (task_store.get_task, task_store.delete_task, "text"),
             "event": (event_store.get_event, event_store.delete_event, "title"),
             "note": (note_store.get_note, note_store.delete_note, "title"),
             "post": (post_store.get_post, post_store.delete_post, "title")}

TOOLS = [
    {"name": "overview", "description": "Today's date and a short overview: appointments and deadlines of the "
     "next 7 days, open tasks, planned posts and the latest numbers. A good first call.",
     "input_schema": _obj({})},
    {"name": "list_calendar", "description": "Appointments, task deadlines and project deadlines between two "
     "dates (repeating appointments are expanded).",
     "input_schema": _obj({"start": DATE, "end": DATE}, ["start", "end"])},
    {"name": "list_tasks", "description": "Tasks with id, due date, priority, project and done state.",
     "input_schema": _obj({"include_done": {"type": "boolean"},
                           "project_id": {"type": "integer"}})},
    {"name": "list_projects", "description": "Projects with id, status, deadline and description.",
     "input_schema": _obj({})},
    {"name": "list_posts", "description": "Content plan: posts with platform, format, status "
     "(idea, script, production, editing, scheduled, published), publish date/time and views.",
     "input_schema": _obj({"platform": {"type": "string", "enum": PLATFORM_IDS},
                           "status": {"type": "string", "enum": list(post_store.STATUSES)}})},
    {"name": "list_ideas", "description": "Saved ideas (title, description, category).",
     "input_schema": _obj({})},
    {"name": "get_numbers", "description": "Followers, views, likes and comments of one platform over time "
     "(one row per day something was measured), plus the change over the last `days` days.",
     "input_schema": _obj({"platform": {"type": "string", "enum": PLATFORM_IDS},
                           "days": {"type": "integer", "description": "Default 30"}}, ["platform"])},
    {"name": "search_notes", "description": "Notes whose title or text contains the words (empty: newest notes). "
     "Returns titles and the start of the text.",
     "input_schema": _obj({"query": {"type": "string"}})},
    {"name": "read_note", "description": "The full text of one note, by its exact title.",
     "input_schema": _obj({"title": {"type": "string"}}, ["title"])},
    {"name": "list_contacts", "description": "Contacts (name, kind, company, email, next follow-up).",
     "input_schema": _obj({"query": {"type": "string"}})},
    {"name": "youtube_videos", "description": "The creator's YouTube videos with publish date, views, likes, "
     "comments and length (from the connected channel or the public numbers), newest first.",
     "input_schema": _obj({"query": {"type": "string", "description": "Only titles containing this"}})},
    {"name": "list_goals", "description": "Goals with status, deadline and description.",
     "input_schema": _obj({})},
    {"name": "add_event", "description": "Add an appointment to the calendar.",
     "input_schema": _obj({"title": {"type": "string"}, "date": DATE, "start_time": TIME, "end_time": TIME,
                           "description": {"type": "string"},
                           "reminder_minutes": {"type": "integer", "description": "Remind this many minutes before"},
                           "recurrence": {"type": "string", "enum": list(event_store.RECURRENCES)}},
                          ["title", "date"])},
    {"name": "add_task", "description": "Add a task (to-do).",
     "input_schema": _obj({"text": {"type": "string"}, "due_date": DATE, "description": {"type": "string"},
                           "priority": {"type": "integer", "description": "0 none, 1 low, 2 medium, 3 high"},
                           "project_id": {"type": "integer"}}, ["text"])},
    {"name": "complete_task", "description": "Tick off a task as done (by id from list_tasks).",
     "input_schema": _obj({"task_id": {"type": "integer"}}, ["task_id"])},
    {"name": "add_post", "description": "Add a post to the content plan.",
     "input_schema": _obj({"title": {"type": "string"},
                           "platform": {"type": "string", "enum": PLATFORM_IDS},
                           "format": {"type": "string", "enum": list(post_store.FORMATS)},
                           "status": {"type": "string", "enum": list(post_store.STATUSES)},
                           "publish_date": DATE, "publish_time": TIME, "caption": {"type": "string"}},
                          ["title", "platform"])},
    {"name": "add_idea", "description": "Save an idea.",
     "input_schema": _obj({"title": {"type": "string"}, "description": {"type": "string"}}, ["title"])},
    {"name": "add_note", "description": "Write a new note.",
     "input_schema": _obj({"title": {"type": "string"}, "body": {"type": "string"},
                           "project_id": {"type": "integer"}}, ["title"])},
    # v0.69.0: more to look at …
    {"name": "search_media", "description": "Search the creator's Mediathek (the media files they collected: "
     "videos, images, audio, editing projects, subtitles) by name or note. Returns id, name, category, path "
     "and whether the file still exists.",
     "input_schema": _obj({"query": {"type": "string"},
                           "category": {"type": "string", "enum": MEDIA_CATEGORIES}})},
    {"name": "focus_status", "description": "The running focus session (if any) and focus time today, this "
     "week, per project this week and per day of the last 7 days (in minutes).",
     "input_schema": _obj({})},
    # … and more to do
    {"name": "add_project", "description": "Add a project.",
     "input_schema": _obj({"name": {"type": "string"}, "description": {"type": "string"}, "deadline": DATE,
                           "status": {"type": "string", "enum": list(project_store.STATUSES)}}, ["name"])},
    {"name": "update_project", "description": "Change a project's status, deadline or description (by id).",
     "input_schema": _obj({"project_id": {"type": "integer"},
                           "status": {"type": "string", "enum": list(project_store.STATUSES)},
                           "deadline": DATE, "description": {"type": "string"}}, ["project_id"])},
    {"name": "update_task", "description": "Change a task's text, due date or priority (by id from list_tasks).",
     "input_schema": _obj({"task_id": {"type": "integer"}, "text": {"type": "string"}, "due_date": DATE,
                           "priority": {"type": "integer", "description": "0 none, 1 low, 2 medium, 3 high"}},
                          ["task_id"])},
    {"name": "move_event", "description": "Move an appointment to another day and/or time (by id from list_calendar).",
     "input_schema": _obj({"event_id": {"type": "integer"}, "date": DATE, "start_time": TIME, "end_time": TIME},
                          ["event_id"])},
    {"name": "update_post", "description": "Move a post in the content plan: status and/or publish date/time.",
     "input_schema": _obj({"post_id": {"type": "integer"},
                           "status": {"type": "string", "enum": list(post_store.STATUSES)},
                           "publish_date": DATE, "publish_time": TIME}, ["post_id"])},
    {"name": "add_goal", "description": "Add a goal.",
     "input_schema": _obj({"title": {"type": "string"}, "description": {"type": "string"}, "deadline": DATE},
                          ["title"])},
    {"name": "start_focus", "description": "Start the focus timer (ends a running one). Without minutes it runs "
     "open-ended.",
     "input_schema": _obj({"minutes": {"type": "integer", "description": "1 to 480"},
                           "project_id": {"type": "integer"}})},
    {"name": "stop_focus", "description": "Stop the running focus timer.", "input_schema": _obj({})},
    {"name": "open_page", "description": "Show a page of Compago to the creator.",
     "input_schema": _obj({"page": {"type": "string", "enum": list(PAGES)}}, ["page"])},
    {"name": "open_media", "description": "Show a Mediathek file (by id from search_media) in the Mediathek, or "
     "play/open it with the PC's default app.",
     "input_schema": _obj({"file_id": {"type": "integer"}, "play": {"type": "boolean"}}, ["file_id"])},
    {"name": "delete_item", "description": "Ask the creator to delete a task, appointment, note or post. Nothing "
     "is deleted until they click \"Löschen\" under your answer.",
     "input_schema": _obj({"kind": {"type": "string", "enum": list(DELETABLE)}, "id": {"type": "integer"}},
                          ["kind", "id"])},
]
WRITES = {"add_event", "add_task", "complete_task", "add_post", "add_idea", "add_note", "add_project",
          "update_project", "update_task", "move_event", "update_post", "add_goal", "start_focus", "stop_focus",
          "open_page", "open_media", "delete_item"}            # every tool that does something
READS = {t["name"] for t in TOOLS} - WRITES


class ToolError(Exception):
    """Goes back to the model as an error result; it can correct itself."""


def _pick(row, *names):
    return {n: row.get(n) for n in names if row.get(n) not in (None, "", 0) or n in ("done", "id")}


def _limit(rows):
    return rows[:LIST_LIMIT] + ([{"note": f"{len(rows) - LIST_LIMIT} more not shown"}] if len(rows) > LIST_LIMIT else [])


def _date(value, name="date"):
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise ToolError(f"{name} must be YYYY-MM-DD, got {value!r}") from None


def _calendar(db, start, end):
    start, end = date.fromisoformat(start), date.fromisoformat(end)
    if end < start or (end - start).days > 366:
        raise ToolError("end must be after start and at most one year later")
    found = calendar.entries(start, end, event_store.list_events(db, start.isoformat(), end.isoformat()),
                             task_store.list_tasks(db), project_store.list_projects(db))
    return _limit([{"date": day.isoformat(), **_pick(e, "kind", "id", "title", "time", "end_time", "done")}
                   for day in sorted(found) for e in found[day]])


def _numbers(db, platform, days=30):
    rows = stats_store.history(platform, db)
    summary = stats_store.summary(platform, db, days=days or 30)
    return {"platform": platform, "profile": stats_store.profiles(db).get(platform, {}),
            "change_over_days": days or 30,
            "latest_and_change": {k: {"latest": v[0], "change": v[1]} for k, v in summary.items()},
            "history": _limit([_pick(r, "day", *stats_store.VALUES, "note") for r in rows][::-1])}


def tools_for(db_path=None, engine="claude"):
    """The tools the model gets: everything with Claude and the creator's permission, else only looking."""
    if engine == "claude" and may_act(db_path):
        return TOOLS
    return [t for t in TOOLS if t["name"] in READS]


def _minutes(seconds):
    return round((seconds or 0) / 60)


def run_tool(name, args, db=None, allowed=None):
    """One tool call -> (result as JSON-able data, action line / Request for the creator or None).
    allowed: the tool names this chat may use (None: all). Raises ToolError."""
    if allowed is not None and name not in allowed:
        if name in WRITES:
            raise ToolError("Not allowed: the creator has not switched on acting for the assistant "
                            f"(\"{SWITCH}\", Claude only). Tell them; do not try again.")
        raise ToolError(f"Unknown tool {name}")
    a = dict(args or {})
    today = date.today()
    if name == "overview":
        week = _calendar(db, today.isoformat(), (today + timedelta(days=7)).isoformat())
        open_tasks = [t for t in task_store.list_tasks(db) if not t["done"]]
        posts = [p for p in post_store.list_posts(db) if p["status"] != "published"]
        numbers = {p: {k: v[0] for k, v in stats_store.summary(p, db).items() if v[0] is not None}
                   for p in stats_store.platforms_with_numbers(db)}
        return {"today": today.isoformat(), "weekday": today.strftime("%A"), "next_7_days": week,
                "open_tasks": len(open_tasks), "posts_not_published": len(posts),
                "ideas": len(content_store.list_ideas(db)), "latest_numbers": numbers}, None
    if name == "list_calendar":
        return _calendar(db, _date(a.get("start"), "start"), _date(a.get("end"), "end")), None
    if name == "list_tasks":
        rows = task_store.list_tasks(db, project_id=a.get("project_id"))
        if not a.get("include_done"):
            rows = [t for t in rows if not t["done"]]
        return _limit([_pick(t, "id", "text", "due_date", "priority", "project_id", "parent_id", "done", "stage")
                       for t in rows]), None
    if name == "list_projects":
        return _limit([_pick(p, "id", "name", "status", "deadline", "description")
                       for p in project_store.list_projects(db)]), None
    if name == "list_posts":
        rows = post_store.list_posts(db, platform=a.get("platform"))
        if a.get("status"):
            rows = [p for p in rows if p["status"] == a["status"]]
        return _limit([_pick(p, "id", "title", "platform", "format", "status", "publish_date", "publish_time", "views")
                       for p in rows]), None
    if name == "list_ideas":
        return _limit([_pick(i, "id", "title", "description", "category") for i in content_store.list_ideas(db)]), None
    if name == "get_numbers":
        if a.get("platform") not in PLATFORM_IDS:
            raise ToolError(f"platform must be one of {PLATFORM_IDS}")
        return _numbers(db, a["platform"], a.get("days")), None
    if name == "search_notes":
        rows = note_store.list_notes(db, query=(a.get("query") or None))
        return _limit([{"title": n["title"], "folder": n.get("folder") or "",
                        "start": (n.get("body") or "")[:300]} for n in rows]), None
    if name == "read_note":
        note = note_store.find_by_title(str(a.get("title", "")), db)
        if not note:
            raise ToolError("No note with that exact title; use search_notes first")
        return {"title": note["title"], "text": (note.get("body") or "")[:20000]}, None
    if name == "list_contacts":
        return _limit([_pick(c, "id", "name", "kind", "company", "role", "email", "next_follow_up")
                       for c in contact_store.list_contacts(db, query=(a.get("query") or None))]), None
    if name == "youtube_videos":
        from ..storage import youtube_store
        rows = [v for ch in youtube_store.channels(db) for v in youtube_store.videos(ch["id"], db)]
        rows = rows or youtube_store.public_videos(db)
        query = (a.get("query") or "").lower()
        rows = sorted((v for v in rows if query in (v.get("title") or "").lower()),
                      key=lambda v: v.get("published_at") or "", reverse=True)
        return _limit([_pick(v, "title", "published_at", "views", "likes", "comments", "duration_s")
                       for v in rows]), None
    if name == "list_goals":
        return _limit([_pick(g, "id", "title", "status", "deadline", "description")
                       for g in goal_store.list_goals(db)]), None
    if name == "search_media":
        if a.get("category") and a["category"] not in MEDIA_CATEGORIES:
            raise ToolError(f"category must be one of {MEDIA_CATEGORIES}")
        rows = file_store.list_files(db, category=a.get("category") or None, query=(a.get("query") or "").strip() or None)
        return _limit([{**_pick(f, "id", "name", "category", "note", "project_name", "path"),
                        "favorite": f["favorite"], "exists": f["exists"]} for f in rows]), None
    if name == "focus_status":
        running = focus_store.active(db)
        totals = focus.stats(focus_store.sessions(db), today)
        return {"running": {"minutes_so_far": _minutes(running["seconds"]),
                            "planned_minutes": running.get("planned_minutes"),
                            "project": running.get("project_name")} if running else None,
                "today_minutes": _minutes(totals["today"]), "week_minutes": _minutes(totals["week"]),
                "week_per_project_minutes": {k: _minutes(v) for k, v in totals["projects"].items()},
                "last_7_days_minutes": {d.isoformat(): _minutes(v) for d, v in sorted(totals["days"].items())}}, None
    return _write(name, a, db)


def _project(db, project_id):
    if project_id in (None, ""):
        return None
    project = project_store.get_project(int(project_id), db)
    if not project:
        raise ToolError("No project with that id; use list_projects")
    return project


def _write(name, a, db):
    try:
        if name == "add_event":
            fields = {k: a[k] for k in ("description", "start_time", "end_time", "reminder_minutes", "recurrence")
                      if a.get(k) not in (None, "")}
            day = _date(a.get("date"))
            new_id = event_store.add_event(str(a.get("title", "")), day, db, **fields)
            when = day + (f" {a['start_time']}" if a.get("start_time") else "")
            return {"added_event_id": new_id}, tr("Termin eingetragen: {title} ({when})").format(title=a["title"], when=when)
        if name == "add_task":
            fields = {k: a[k] for k in ("description", "priority", "project_id") if a.get(k) not in (None, "")}
            if a.get("due_date"):
                fields["due_date"] = _date(a["due_date"], "due_date")
            new_id = task_store.add_task(str(a.get("text", "")), db, **fields)
            due = f" ({fields['due_date']})" if fields.get("due_date") else ""
            return {"added_task_id": new_id}, tr("Aufgabe angelegt: {title}").format(title=a["text"]) + due
        if name == "complete_task":
            task = task_store.get_task(int(a.get("task_id", 0)), db)
            if not task:
                raise ToolError("No task with that id; use list_tasks")
            task_store.set_done(task["id"], True, db)
            return {"done": True}, tr("Aufgabe erledigt: {title}").format(title=task["text"])
        if name == "add_post":
            fields = {k: a[k] for k in ("format", "status", "publish_time", "caption") if a.get(k)}
            if a.get("publish_date"):
                fields["publish_date"] = _date(a["publish_date"], "publish_date")
            new_id = post_store.add_post(str(a.get("title", "")), a.get("platform") or "youtube", db_path=db, **fields)
            when = f" ({fields['publish_date']})" if fields.get("publish_date") else ""
            return {"added_post_id": new_id}, tr("Beitrag geplant: {title}").format(title=a["title"]) + when
        if name == "add_idea":
            new_id = content_store.add_idea(db, title=str(a.get("title", "")), description=a.get("description") or "")
            return {"added_idea_id": new_id}, tr("Idee gespeichert: {title}").format(title=a["title"])
        if name == "add_note":
            project = _project(db, a.get("project_id"))
            new_id = note_store.add_note(str(a.get("title", "")), a.get("body") or "", db,
                                         project_id=project["id"] if project else None)
            return {"added_note_id": new_id}, tr("Notiz angelegt: {title}").format(title=a["title"])
        if name == "add_project":
            fields = {k: a[k] for k in ("description", "status") if a.get(k)}
            if a.get("deadline"):
                fields["deadline"] = _date(a["deadline"], "deadline")
            if not str(a.get("name", "")).strip():
                raise ToolError("A project needs a name")
            new_id = project_store.add_project(str(a["name"]).strip(), db, **fields)
            return {"added_project_id": new_id}, tr("Projekt angelegt: {title}").format(title=a["name"])
        if name == "update_project":
            project = _project(db, a.get("project_id"))
            fields = {k: a[k] for k in ("status", "description") if a.get(k) not in (None, "")}
            if a.get("deadline"):
                fields["deadline"] = _date(a["deadline"], "deadline")
            if not fields:
                raise ToolError("Nothing to change: give status, deadline or description")
            project_store.update_project(project["id"], db, **fields)
            return {"updated": True}, tr("Projekt geändert: {title}").format(title=project["name"])
        if name == "update_task":
            task = task_store.get_task(int(a.get("task_id", 0)), db)
            if not task:
                raise ToolError("No task with that id; use list_tasks")
            fields = {k: a[k] for k in ("text", "priority") if a.get(k) not in (None, "")}
            if a.get("due_date"):
                fields["due_date"] = _date(a["due_date"], "due_date")
            if not fields:
                raise ToolError("Nothing to change: give text, due_date or priority")
            task_store.update_task(task["id"], db, **fields)
            return {"updated": True}, tr("Aufgabe geändert: {title}").format(title=fields.get("text", task["text"]))
        if name == "move_event":
            event = event_store.get_event(int(a.get("event_id", 0)), db)
            if not event:
                raise ToolError("No appointment with that id; use list_calendar (kind event)")
            fields = {k: a[k] for k in ("start_time", "end_time") if a.get(k)}
            if a.get("date"):
                fields["start_date"] = _date(a["date"])
            if not fields:
                raise ToolError("Nothing to change: give date, start_time or end_time")
            event_store.update_event(event["id"], db, **fields)
            when = fields.get("start_date", event["start_date"]) + (
                f" {fields.get('start_time') or event.get('start_time')}" if fields.get("start_time") or event.get("start_time") else "")
            return {"updated": True}, tr("Termin verschoben: {title} ({when})").format(title=event["title"], when=when)
        if name == "update_post":
            post = post_store.get_post(int(a.get("post_id", 0)), db)
            if not post:
                raise ToolError("No post with that id; use list_posts")
            fields = {k: a[k] for k in ("status", "publish_time") if a.get(k)}
            if a.get("publish_date"):
                fields["publish_date"] = _date(a["publish_date"], "publish_date")
            if fields.get("status") and fields["status"] not in post_store.STATUSES:
                raise ToolError(f"status must be one of {list(post_store.STATUSES)}")
            if not fields:
                raise ToolError("Nothing to change: give status, publish_date or publish_time")
            post_store.update_post(post["id"], db, **fields)
            return {"updated": True}, tr("Beitrag geändert: {title}").format(title=post["title"])
        if name == "add_goal":
            fields = {"description": a.get("description") or ""}
            if a.get("deadline"):
                fields["deadline"] = _date(a["deadline"], "deadline")
            new_id = goal_store.add_goal(str(a.get("title", "")), db, **fields)
            return {"added_goal_id": new_id}, tr("Ziel angelegt: {title}").format(title=a["title"])
        if name == "start_focus":
            minutes = a.get("minutes")
            if minutes is not None and not 1 <= int(minutes) <= 480:
                raise ToolError("minutes must be between 1 and 480")
            project = _project(db, a.get("project_id"))
            line = (tr("Fokus gestartet: {n} Minuten").format(n=int(minutes)) if minutes else tr("Fokus läuft"))
            if project:
                line += f" · {project['name']}"
            return {"started": True}, Request("focus", {"minutes": int(minutes) if minutes else None,
                                                        "project_id": project["id"] if project else None}, line)
        if name == "stop_focus":
            if focus_store.active(db) is None:
                raise ToolError("No focus session is running")
            return {"stopped": True}, Request("stop_focus", {}, tr("Fokus beendet"))
        if name == "open_page":
            if a.get("page") not in PAGES:
                raise ToolError(f"page must be one of {list(PAGES)}")
            return {"opened": a["page"]}, Request("page", {"key": a["page"]}, "")
        if name == "open_media":
            item = file_store.get_file(int(a.get("file_id", 0)), db)
            if not item:
                raise ToolError("No Mediathek file with that id; use search_media")
            if a.get("play") and not item["exists"]:
                raise ToolError("The file is no longer at its place on the PC")
            line = (tr("Geöffnet: {title}") if a.get("play") else tr("In der Mediathek: {title}")).format(title=item["name"])
            return {"opened": True}, Request("file", {"file_id": item["id"], "path": item["path"],
                                                      "play": bool(a.get("play"))}, line)
        if name == "delete_item":
            kind = a.get("kind")
            if kind not in DELETABLE:
                raise ToolError(f"kind must be one of {list(DELETABLE)}")
            get, _, title_field = DELETABLE[kind]
            row = get(int(a.get("id", 0)), db)
            if not row:
                raise ToolError(f"No {kind} with that id")
            title = row.get(title_field) or ""
            return ({"waiting_for_confirmation": True, "note": "Nothing is deleted until the creator clicks Löschen."},
                    Request("confirm", {"kind": kind, "id": row["id"], "title": title},
                            tr("Löschen? {title}").format(title=title)))
    except (ValueError, TypeError, KeyError) as error:
        raise ToolError(str(error)) from None
    raise ToolError(f"Unknown tool {name}")


def confirm(request, db_path=None):
    """The creator clicked "Löschen" under a delete request. Returns the line to show, or None if it is gone."""
    get, delete, title_field = DELETABLE[request.data["kind"]]
    if not get(request.data["id"], db_path):
        return None
    delete(request.data["id"], db_path)
    return tr("Gelöscht: {title}").format(title=request.data["title"])


def _result_text(data):
    return json.dumps(data, ensure_ascii=False, default=str)


# --- the chat ---------------------------------------------------------------------------------
class Chat:
    """One conversation. `send` runs a full turn (tools included) and returns (answer, actions)."""

    def __init__(self, db_path=None, client=None, opener=None):
        self.db = db_path
        self._client = client
        self._opener = opener
        self.claude_messages = []
        self.local_messages = []
        self.requests = []                 # the last turn's Requests (focus, page, file, confirm)

    def acting(self, engine="claude"):
        return engine == "claude" and may_act(self.db)

    def system(self, engine="claude"):
        now = datetime.now()
        if self.acting(engine):
            rights = RIGHTS_ACT
        else:
            why = " (a local model can only look; acting needs Claude)" if engine == "local" else ""
            rights = RIGHTS_READ.format(why=why, switch=tr(SWITCH))
        return SYSTEM.format(today=now.date().isoformat(), weekday=now.strftime("%A"), rights=rights,
                             lang=LANGUAGES.get(language(), "German"))

    @staticmethod
    def _stamped(text):
        # the time goes with the message, not into the system prompt: the cached prefix stays the same all day
        return f"[{datetime.now().strftime('%H:%M')}] {text}"

    def _call(self, name, args, actions, allowed):
        try:
            data, action = run_tool(name, args, self.db, allowed)
        except ToolError as error:
            return _result_text({"error": str(error)}), True
        except Exception as error:                        # noqa: BLE001 - a broken tool must not end the chat
            return _result_text({"error": f"{type(error).__name__}: {error}"}), True
        if isinstance(action, Request):
            self.requests.append(action)
            if action.line and action.kind != "confirm":
                actions.append(action.line)
        elif action:
            actions.append(action)
        return _result_text(data), False

    def send(self, text):
        text = (text or "").strip()
        if not text:
            raise claude_ai.AIError(tr("Erst eine Nachricht eintippen."))
        self.requests = []
        if claude_ai.provider(self.db) == "local" and self._client is None:
            return self._send_local(text)
        return self._send_claude(text)

    # Claude ----------------------------------------------------------------------------------
    def _send_claude(self, text):
        import anthropic
        key = claude_ai.api_key(self.db)
        if not key and self._client is None:
            raise claude_ai.AIError(tr("Noch kein Schlüssel von Anthropic eingetragen."))
        client = self._client or claude_ai._client(key)
        start = len(self.claude_messages)
        self.claude_messages.append({"role": "user", "content": self._stamped(text)})
        actions = []
        tools = tools_for(self.db, "claude")
        allowed = {t["name"] for t in tools}
        try:
            for _ in range(MAX_STEPS):
                response = client.beta.messages.create(
                    model=claude_ai.MODEL, max_tokens=16000,
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                    output_config={"effort": "medium"},
                    cache_control={"type": "ephemeral"},     # tools + system + history are re-read cheaply
                    system=self.system("claude"), tools=tools, messages=self.claude_messages)
                if response.stop_reason == "refusal":
                    del self.claude_messages[start:]
                    raise claude_ai.AIError(tr("Claude möchte dazu nichts schreiben. Versuch es mit einem anderen Thema."))
                self.claude_messages.append({"role": "assistant", "content": response.content})
                if response.stop_reason == "pause_turn":
                    continue
                calls = [b for b in response.content if b.type == "tool_use"]
                if response.stop_reason != "tool_use" or not calls:
                    answer = "".join(b.text for b in response.content if b.type == "text").strip()
                    return answer or tr("Erledigt."), actions
                results = []
                for call in calls:
                    content, failed = self._call(call.name, call.input, actions, allowed)
                    results.append({"type": "tool_result", "tool_use_id": call.id, "content": content,
                                    **({"is_error": True} if failed else {})})
                self.claude_messages.append({"role": "user", "content": results})
            return tr("Ich bin nach vielen Schritten nicht fertig geworden. Bitte die Frage kleiner stellen."), actions
        except anthropic.APIError as error:
            del self.claude_messages[start:]      # a half turn would break the next request
            raise _readable(error) from None

    # Ollama ----------------------------------------------------------------------------------
    def _send_local(self, text):
        model = claude_ai.local_model(self.db)
        if not self.local_messages:
            self.local_messages.append({"role": "system", "content": self.system("local")})
        start = len(self.local_messages)
        self.local_messages.append({"role": "user", "content": self._stamped(text)})
        given = tools_for(self.db, "local")                 # a local model only looks (v0.69.0)
        allowed = {t["name"] for t in given}
        tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                   "parameters": t["input_schema"]}} for t in given]
        actions = []
        try:
            for _ in range(MAX_STEPS):
                message = local_ai.chat_messages(self.local_messages, model, tools,
                                                 **({"opener": self._opener} if self._opener else {}))
                self.local_messages.append(message)
                calls = message.get("tool_calls") or []
                if not calls:
                    return local_ai.clean(message.get("content", "")) or tr("Erledigt."), actions
                for call in calls:
                    fn = call.get("function", {})
                    args = fn.get("arguments") or {}
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except ValueError:
                            args = {}
                    content, _ = self._call(fn.get("name", ""), args, actions, allowed)
                    self.local_messages.append({"role": "tool", "content": content, "tool_name": fn.get("name", "")})
            return tr("Ich bin nach vielen Schritten nicht fertig geworden. Bitte die Frage kleiner stellen."), actions
        except local_ai.LocalError as error:
            del self.local_messages[start:]
            raise claude_ai.AIError(str(error)) from None


def _readable(error):
    import anthropic
    if isinstance(error, anthropic.AuthenticationError):
        return claude_ai.AIError(tr("Anthropic kennt diesen Schlüssel nicht. Bitte den Schlüssel prüfen."))
    if isinstance(error, anthropic.PermissionDeniedError):
        return claude_ai.AIError(tr("Dieser Schlüssel darf das nicht. Ist im Anthropic-Konto Guthaben aufgeladen?"))
    if isinstance(error, anthropic.RateLimitError):
        return claude_ai.AIError(tr("Zu viele Anfragen gerade. Bitte in einer Minute noch einmal."))
    if isinstance(error, anthropic.BadRequestError):
        text = str(getattr(error, "message", "") or error)
        if "credit" in text.lower() or "balance" in text.lower():
            return claude_ai.AIError(tr("Im Anthropic-Konto ist kein Guthaben. Unter console.anthropic.com → Billing aufladen."))
        return claude_ai.AIError(tr("Anthropic hat die Anfrage abgelehnt: {why}").format(why=text))
    if isinstance(error, anthropic.APIStatusError):
        return claude_ai.AIError(tr("Anthropic antwortet gerade nicht (Fehler {code}). Bitte später noch einmal.").format(
            code=error.status_code))
    return claude_ai.AIError(tr("Keine Verbindung zu Anthropic. Ist das Internet an?"))


__all__ = ["Chat", "TOOLS", "WRITES", "READS", "Request", "ToolError", "run_tool", "tools_for", "confirm",
           "may_act", "set_may_act", "MAX_STEPS"]
