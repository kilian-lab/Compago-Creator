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
"""

import json
from datetime import date, datetime, timedelta

from ..core import calendar, platforms
from ..i18n import LANGUAGES, language, tr
from ..storage import (contact_store, content_store, event_store, goal_store, note_store, post_store,
                       project_store, stats_store, task_store)
from . import claude_ai, local_ai

MAX_STEPS = 12                     # tool rounds per message: plenty for "look up, then add three things"
LIST_LIMIT = 60                    # rows per tool answer; the model asks again with filters if it needs more

SYSTEM = (
    "You are the assistant inside Compago Creator, a desktop app where a content creator plans posts, "
    "tasks, appointments and ideas and follows their numbers. You can look at all of that with your tools "
    "and you can add things for the creator. Today is {today} ({weekday}), the time is {now}.\n\n"
    "- Look things up with the tools before you answer questions about the creator's data. Never invent "
    "data, numbers, dates or ids.\n"
    "- When the creator asks you to add or plan something, do it with the tools right away, then say in one "
    "short line what you added (title, date, time). Turn relative dates (\"tomorrow\", \"next Friday\") into "
    "real dates from today's date. If something essential is missing (for an appointment: the day), ask "
    "first instead of guessing.\n"
    "- Only fill in what the creator said or what clearly follows from it (no invented end times, reminders "
    "or descriptions).\n"
    "- You cannot delete or change existing entries. If asked to, say so and tell the creator where to do it "
    "in Compago.\n"
    "- For analysis: work with the numbers the tools return, name the concrete numbers and dates, keep it "
    "short and give 2 or 3 concrete next steps.\n"
    "- Answer in {lang}, in plain text without Markdown headings or tables."
)


# --- tools ------------------------------------------------------------------------------------
def _obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required), "additionalProperties": False}


DATE = {"type": "string", "description": "Date as YYYY-MM-DD"}
TIME = {"type": "string", "description": "Time as HH:MM (24 h)"}
PLATFORM_IDS = [p.id for p in platforms.PLATFORMS]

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
     "input_schema": _obj({"title": {"type": "string"}, "body": {"type": "string"}}, ["title"])},
]
WRITES = {"add_event", "add_task", "complete_task", "add_post", "add_idea", "add_note"}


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


def run_tool(name, args, db=None):
    """One tool call -> (result as JSON-able data, action line for the creator or None). Raises ToolError."""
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
    return _write(name, a, db)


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
            new_id = note_store.add_note(str(a.get("title", "")), a.get("body") or "", db)
            return {"added_note_id": new_id}, tr("Notiz angelegt: {title}").format(title=a["title"])
    except (ValueError, TypeError, KeyError) as error:
        raise ToolError(str(error)) from None
    raise ToolError(f"Unknown tool {name}")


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

    def system(self):
        now = datetime.now()
        return SYSTEM.format(today=now.date().isoformat(), weekday=now.strftime("%A"), now=now.strftime("%H:%M"),
                             lang=LANGUAGES.get(language(), "German"))

    def _call(self, name, args, actions):
        try:
            data, action = run_tool(name, args, self.db)
        except ToolError as error:
            return _result_text({"error": str(error)}), True
        except Exception as error:                        # noqa: BLE001 - a broken tool must not end the chat
            return _result_text({"error": f"{type(error).__name__}: {error}"}), True
        if action:
            actions.append(action)
        return _result_text(data), False

    def send(self, text):
        text = (text or "").strip()
        if not text:
            raise claude_ai.AIError(tr("Erst eine Nachricht eintippen."))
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
        self.claude_messages.append({"role": "user", "content": text})
        actions = []
        try:
            for _ in range(MAX_STEPS):
                response = client.beta.messages.create(
                    model=claude_ai.MODEL, max_tokens=16000,
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                    output_config={"effort": "medium"},
                    system=self.system(), tools=TOOLS, messages=self.claude_messages)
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
                    content, failed = self._call(call.name, call.input, actions)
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
            self.local_messages.append({"role": "system", "content": self.system()})
        start = len(self.local_messages)
        self.local_messages.append({"role": "user", "content": text})
        tools = [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                                                   "parameters": t["input_schema"]}} for t in TOOLS]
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
                    content, _ = self._call(fn.get("name", ""), args, actions)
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


__all__ = ["Chat", "TOOLS", "WRITES", "ToolError", "run_tool", "MAX_STEPS"]
