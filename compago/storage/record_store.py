"""Decision Log and Research Center: two small record types with the same shape.

decisions        : title, context (why / options), decided_on, status, outcome, project
research_sources : title, url, description, collection, status, project

Both can be linked to notes and other items (link_store), carry tags and are searchable.
"""

import json
from contextlib import closing

from ..core.dates import clean_date
from . import activity_store, note_store
from .database import connect, now
from .entities import DECISION, SOURCE, forget, update_row

DECISION_STATUS = ("offen", "entschieden", "überprüft", "verworfen")
DECISION_LABEL = {"offen": "Offen", "entschieden": "Entschieden", "überprüft": "Ergebnis geprüft",
                  "verworfen": "Verworfen"}
SOURCE_STATUS = ("neu", "gelesen", "verarbeitet", "verworfen")
SOURCE_LABEL = {"neu": "Neu", "gelesen": "Gelesen", "verarbeitet": "Verarbeitet", "verworfen": "Verworfen"}

TABLES = {
    DECISION: ("decisions", ("title", "context", "decided_on", "status", "outcome", "project_id"),
               DECISION_STATUS),
    SOURCE: ("research_sources", ("title", "url", "description", "collection", "status", "project_id"),
             SOURCE_STATUS),
}


def _clean(kind, fields):
    _, _, statuses = TABLES[kind]
    out = dict(fields)
    if "title" in out:
        out["title"] = (out["title"] or "").strip()
        if not out["title"]:
            raise ValueError("A title is needed")
    if "status" in out and out["status"] not in statuses:
        raise ValueError(f"Unknown status: {out['status']}")
    if "decided_on" in out:
        out["decided_on"] = clean_date(out["decided_on"])
    if "url" in out:
        url = (out["url"] or "").strip()
        out["url"] = ("https://" + url) if url and "://" not in url else url
    if "collection" in out:
        out["collection"] = (out["collection"] or "").strip()
    if "project_id" in out and out["project_id"] in ("", 0):
        out["project_id"] = None
    return out


def add(kind, title, db_path=None, **fields):
    table, columns, statuses = TABLES[kind]
    data = _clean(kind, {"title": title, **fields})
    data.setdefault("status", statuses[0])
    names = [c for c in columns if c in data]
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        rid = conn.execute(f"INSERT INTO {table} ({', '.join(names)}, created_at, updated_at) VALUES "
                           f"({', '.join('?' * len(names))}, ?, ?)", [data[n] for n in names] + [stamp, stamp]).lastrowid
        activity_store.log(conn, "created", kind, rid, data["title"])
        return rid


def get(kind, record_id, db_path=None):
    table = TABLES[kind][0]
    with closing(connect(db_path)) as conn:
        row = conn.execute(f"SELECT r.*, p.name AS project_name FROM {table} r LEFT JOIN projects p "
                           f"ON p.id = r.project_id WHERE r.id = ?", (record_id,)).fetchone()
    return dict(row) if row else None


def list_records(kind, db_path=None, query=None, status=None, project_id=None, collection=None):
    table, columns, _ = TABLES[kind]
    sql = f"SELECT r.*, p.name AS project_name FROM {table} r LEFT JOIN projects p ON p.id = r.project_id"
    where, args = [], []
    if query:
        text_cols = [c for c in columns if c not in ("status", "project_id", "decided_on")]
        where.append("(" + " OR ".join(f"r.{c} LIKE ?" for c in text_cols) + ")")
        args += [f"%{query}%"] * len(text_cols)
    if status:
        where.append("r.status = ?")
        args.append(status)
    if project_id is not None:
        where.append("r.project_id = ?")
        args.append(project_id)
    if collection is not None and kind == SOURCE:
        where.append("r.collection = ?")
        args.append(collection)
    if where:
        sql += " WHERE " + " AND ".join(where)
    order = "COALESCE(r.decided_on, r.created_at) DESC" if kind == DECISION else "r.collection, r.title COLLATE NOCASE"
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(f"{sql} ORDER BY {order}", args)]


def update(kind, record_id, db_path=None, **fields):
    table, columns, _ = TABLES[kind]
    data = _clean(kind, fields)
    with closing(connect(db_path)) as conn, conn:
        before = conn.execute(f"SELECT status, title FROM {table} WHERE id = ?", (record_id,)).fetchone()
        changed = update_row(conn, table, record_id, data, columns, now())
        if changed and "status" in data and before and data["status"] != before["status"]:
            activity_store.log(conn, f"status:{data['status']}", kind, record_id, data.get("title", before["title"]))
        return changed


def delete(kind, record_id, db_path=None):
    table = TABLES[kind][0]
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute(f"SELECT title FROM {table} WHERE id = ?", (record_id,)).fetchone()
        if row is None:
            return False
        forget(conn, kind, record_id)
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (record_id,))
        activity_store.log(conn, "deleted", kind, record_id, row[0])
        return True


def collections(db_path=None):
    with closing(connect(db_path)) as conn:
        return [r[0] for r in conn.execute("SELECT DISTINCT collection FROM research_sources WHERE collection != '' "
                                           "ORDER BY collection COLLATE NOCASE")]


def research_report(collection, db_path=None):
    """A Markdown summary of one collection (or all sources), saved as a note. Returns the note id."""
    sources = list_records(SOURCE, db_path, collection=collection if collection else None)
    title = f"Recherche: {collection or 'Alle Quellen'}"
    lines = []
    for status in SOURCE_STATUS:
        group = [s for s in sources if s["status"] == status]
        if not group:
            continue
        lines.append(f"## {SOURCE_LABEL[status]}")
        for s in group:
            link = f"[{s['title']}]({s['url']})" if s["url"] else s["title"]
            lines.append(f"- {link}" + (f" – {s['description']}" if s["description"] else ""))
        lines.append("")
    return note_store.add_note(title, "\n".join(lines) or "Keine Quellen.", db_path, folder="Recherche")


def export_json(kind, db_path=None):
    return json.dumps(list_records(kind, db_path), ensure_ascii=False, indent=2)
