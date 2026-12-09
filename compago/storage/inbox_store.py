"""Universal Inbox: capture first, decide later.

`capture(text)` guesses what was saved:
- a link (http://…, https://…, www.…)
- a file (an existing path)
- an idea (starts with "Idee:" or "!")
- otherwise plain text

Items can later be categorised, tagged, pinned, marked done ("processed"), archived, or
turned into a note, task or project. The original content always stays in the new item
(text/description), and the inbox item remembers what it became.
"""

import os
import re
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import activity_store, content_store, events, note_store, project_store, task_store
from .database import connect, now
from .entities import INBOX, forget, update_row

KINDS = ("idee", "link", "text", "datei")
KIND_LABEL = {"idee": "Idee", "link": "Link", "text": "Text", "datei": "Datei"}
FIELDS = ("kind", "title", "content", "description", "category", "pinned", "processed", "archived")
URL = re.compile(r"^(https?://|www\.)\S+$", re.IGNORECASE)
TITLE_MAX = 90


def guess(text):
    """(kind, title, content) for a captured string."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Nothing to capture")
    if URL.match(text):
        url = text if text.lower().startswith("http") else "https://" + text
        title = re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
        return "link", title[:TITLE_MAX], url
    if len(text) < 400 and "\n" not in text and os.path.exists(text.strip('"')):
        path = text.strip('"')
        return "datei", Path(path).name or path, path
    for prefix in ("idee:", "!"):
        if text.lower().startswith(prefix):
            body = text[len(prefix):].strip() or text
            return "idee", _title(body), body
    return "text", _title(text), text


def _title(text):
    first = text.strip().splitlines()[0]
    return first if len(first) <= TITLE_MAX else first[:TITLE_MAX - 1].rstrip() + "…"


def _row(r):
    d = dict(r)
    for key in ("pinned", "processed", "archived"):
        d[key] = bool(d[key])
    return d


def capture(text, db_path=None, source="Inbox", category="", description=""):
    """Save something right away. Returns the new item id."""
    kind, title, content = guess(text)
    item_id = add_item(title, db_path, kind=kind, content=content, source=source,
                       category=category, description=description)
    events.emit("inbox_captured", {"inbox_id": item_id, "db_path": db_path})
    return item_id


def add_item(title, db_path=None, kind="text", content="", source="", category="", description=""):
    if kind not in KINDS:
        raise ValueError(f"Unknown inbox kind: {kind}")
    title = (title or "").strip()
    if not title:
        raise ValueError("An inbox item needs a title")
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT INTO inbox_items (kind, title, content, description, category, source, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (kind, title, content or "", description or "", (category or "").strip(), source or "",
             stamp, stamp))
        activity_store.log(conn, "created", INBOX, cur.lastrowid, title)
        return cur.lastrowid


def get_item(item_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM inbox_items WHERE id = ?", (item_id,)).fetchone()
    return _row(row) if row else None


def list_items(db_path=None, state="offen", query=None, category=None, days=None, kind=None):
    """state: 'offen' (not processed), 'erledigt' (processed), 'archiv', or None (all
    not archived). Pinned first, then newest. days: only the last N days."""
    sql, args, where = "SELECT * FROM inbox_items", [], []
    if state == "archiv":
        where.append("archived = 1")
    else:
        where.append("archived = 0")
        if state == "offen":
            where.append("processed = 0")
        elif state == "erledigt":
            where.append("processed = 1")
    if query:
        where.append("(title LIKE ? OR content LIKE ? OR description LIKE ?)")
        args += [f"%{query}%"] * 3
    if category:
        where.append("category = ? COLLATE NOCASE")
        args.append(category)
    if kind:
        where.append("kind = ?")
        args.append(kind)
    if days:
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat(timespec="seconds")
        where.append("created_at >= ?")
        args.append(since)
    sql += " WHERE " + " AND ".join(where) + " ORDER BY pinned DESC, id DESC"
    with closing(connect(db_path)) as conn:
        return [_row(r) for r in conn.execute(sql, args)]


def categories(db_path=None):
    with closing(connect(db_path)) as conn:
        return [r[0] for r in conn.execute(
            "SELECT DISTINCT category FROM inbox_items WHERE category != '' "
            "ORDER BY category COLLATE NOCASE")]


def count_open(db_path=None):
    with closing(connect(db_path)) as conn:
        return conn.execute("SELECT COUNT(*) FROM inbox_items WHERE archived = 0 "
                            "AND processed = 0").fetchone()[0]


def update_item(item_id, db_path=None, **fields):
    data = dict(fields)
    if "title" in data:
        data["title"] = (data["title"] or "").strip()
        if not data["title"]:
            raise ValueError("An inbox item needs a title")
    if "kind" in data and data["kind"] not in KINDS:
        raise ValueError(f"Unknown inbox kind: {data['kind']}")
    if "category" in data:
        data["category"] = (data["category"] or "").strip()
    for key in ("pinned", "processed", "archived"):
        if key in data:
            data[key] = 1 if data[key] else 0
    with closing(connect(db_path)) as conn, conn:
        return update_row(conn, "inbox_items", item_id, data, FIELDS, now())


def set_processed(item_id, processed=True, db_path=None):
    return update_item(item_id, db_path, processed=processed)


def archive_processed(db_path=None):
    """Archive everything that is marked done. Returns how many."""
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("UPDATE inbox_items SET archived = 1, updated_at = ? "
                            "WHERE processed = 1 AND archived = 0", (now(),)).rowcount


def delete_item(item_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT title FROM inbox_items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            return False
        forget(conn, INBOX, item_id)
        conn.execute("DELETE FROM inbox_items WHERE id = ?", (item_id,))
        activity_store.log(conn, "deleted", INBOX, item_id, row[0])
        return True


# --- conversion ------------------------------------------------------------------------
def _source_text(item):
    """Original content + where it came from, kept in the new item."""
    parts = []
    if item["content"] and item["content"] != item["title"]:
        parts.append(item["content"])
    if item["description"]:
        parts.append(item["description"])
    stamp = item["created_at"][:10]
    parts.append(f"(Aus der Inbox, {KIND_LABEL[item['kind']]}, erfasst am {stamp}"
                 + (f" über {item['source']}" if item["source"] else "") + ")")
    return "\n\n".join(parts)


def _mark_converted(item_id, kind, new_id, db_path):
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE inbox_items SET processed = 1, converted_type = ?, converted_id = ?, "
                     "updated_at = ? WHERE id = ?", (kind, new_id, now(), item_id))


def convert(item_id, kind, db_path=None, project_id=None):
    """Turn an item into a 'note', 'task', 'project' or 'idea' (YouTube-Pipeline "Idee"). Returns the new id (or the
    existing one if it was converted to that kind before)."""
    item = get_item(item_id, db_path)
    if item is None:
        return None
    if item["converted_type"] == kind and item["converted_id"]:
        getter = {"note": note_store.get_note, "task": task_store.get_task,
                  "project": project_store.get_project, "idea": content_store.get_item}[kind]
        if getter(item["converted_id"], db_path):
            return item["converted_id"]
    text = _source_text(item)
    if kind == "note":
        body = text if item["kind"] != "link" else f"[{item['title']}]({item['content']})\n\n{text}"
        new_id = note_store.add_note(item["title"], body, db_path, project_id=project_id)
    elif kind == "task":
        new_id = task_store.add_task(item["title"], db_path, description=text, project_id=project_id)
    elif kind == "project":
        new_id = project_store.add_project(item["title"], db_path, description=text, status="idee")
    elif kind == "idea":
        new_id = content_store.add_item(item["title"], db_path=db_path)
    else:
        raise ValueError(f"Cannot convert to {kind}")
    _mark_converted(item_id, kind, new_id, db_path)
    return new_id
