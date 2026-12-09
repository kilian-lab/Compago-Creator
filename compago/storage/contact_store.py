"""Personal CRM: contacts, the conversations you had with them, follow-ups.

Everything stays in the local database. Follow-up tasks are normal tasks, linked to the
contact (link contact → task); projects are linked the same way.
"""

from contextlib import closing

from ..core.dates import clean_date
from . import activity_store, link_store, task_store
from .database import connect, now
from .entities import CONTACT, forget, update_row

KINDS = ("Kunde", "Kollege", "Freund", "Partner", "Familie", "Sonstiges")
FIELDS = ("name", "company", "role", "email", "phone", "notes", "kind", "next_follow_up")
CHANNELS = ("Gespräch", "Telefon", "E-Mail", "Nachricht", "Video-Call", "Treffen")


def _clean(fields):
    out = dict(fields)
    if "name" in out:
        out["name"] = (out["name"] or "").strip()
        if not out["name"]:
            raise ValueError("A contact needs a name")
    if "kind" in out and out["kind"] not in KINDS:
        raise ValueError(f"Unknown kind: {out['kind']}")
    if "next_follow_up" in out:
        out["next_follow_up"] = clean_date(out["next_follow_up"])
    if "email" in out:
        email = (out["email"] or "").strip()
        if email and ("@" not in email or " " in email):
            raise ValueError("That does not look like an e-mail address")
        out["email"] = email
    return out


def add_contact(name, db_path=None, **fields):
    data = _clean({"name": name, **fields})
    data.setdefault("kind", "Sonstiges")
    names = [f for f in FIELDS if f in data]
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        cid = conn.execute(f"INSERT INTO contacts ({', '.join(names)}, created_at, updated_at) VALUES "
                           f"({', '.join('?' * len(names))}, ?, ?)", [data[n] for n in names] + [stamp, stamp]).lastrowid
        activity_store.log(conn, "created", CONTACT, cid, data["name"])
        return cid


def _with_last(conn, row):
    d = dict(row)
    last = conn.execute("SELECT MAX(date) FROM conversations WHERE contact_id = ?", (d["id"],)).fetchone()[0]
    d["last_contact"] = last
    return d


def get_contact(contact_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM contacts WHERE id = ?", (contact_id,)).fetchone()
        return _with_last(conn, row) if row else None


def list_contacts(db_path=None, query=None, kind=None, due_only=False, today=None):
    sql, args, where = "SELECT * FROM contacts", [], []
    if query:
        where.append("(name LIKE ? OR company LIKE ? OR role LIKE ? OR email LIKE ? OR notes LIKE ?)")
        args += [f"%{query}%"] * 5
    if kind:
        where.append("kind = ?")
        args.append(kind)
    if due_only:
        where.append("next_follow_up IS NOT NULL AND next_follow_up <= ?")
        args.append(today or __import__("datetime").date.today().isoformat())
    if where:
        sql += " WHERE " + " AND ".join(where)
    with closing(connect(db_path)) as conn:
        return [_with_last(conn, r) for r in conn.execute(sql + " ORDER BY name COLLATE NOCASE", args)]


def update_contact(contact_id, db_path=None, **fields):
    data = _clean(fields)
    with closing(connect(db_path)) as conn, conn:
        return update_row(conn, "contacts", contact_id, data, FIELDS, now())


def delete_contact(contact_id, db_path=None):
    """Delete the contact and its conversations. Linked tasks and projects stay."""
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT name FROM contacts WHERE id = ?", (contact_id,)).fetchone()
        if row is None:
            return False
        forget(conn, CONTACT, contact_id)
        conn.execute("DELETE FROM contacts WHERE id = ?", (contact_id,))
        activity_store.log(conn, "deleted", CONTACT, contact_id, row[0])
        return True


# --- conversations -------------------------------------------------------------------------
def add_conversation(contact_id, summary, db_path=None, date=None, channel="Gespräch"):
    summary = (summary or "").strip()
    if not summary:
        raise ValueError("What was it about?")
    if channel not in CHANNELS:
        raise ValueError(f"Unknown channel: {channel}")
    day = clean_date(date) or __import__("datetime").date.today().isoformat()
    with closing(connect(db_path)) as conn, conn:
        cid = conn.execute("INSERT INTO conversations (contact_id, date, channel, summary, created_at) "
                           "VALUES (?, ?, ?, ?, ?)", (contact_id, day, channel, summary, now())).lastrowid
        name = conn.execute("SELECT name FROM contacts WHERE id = ?", (contact_id,)).fetchone()[0]
        activity_store.log(conn, "conversation", CONTACT, contact_id, name)
        return cid


def conversations(contact_id, db_path=None):
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM conversations WHERE contact_id = ? "
                                              "ORDER BY date DESC, id DESC", (contact_id,))]


def delete_conversation(conversation_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,)).rowcount > 0


# --- follow-ups and projects --------------------------------------------------------------
def add_follow_up(contact_id, text, db_path=None, due_date=None, project_id=None):
    """A task linked to the contact (shows up in Aufgaben/Kalender as usual)."""
    task_id = task_store.add_task(text, db_path, due_date=due_date, project_id=project_id)
    link_store.add_link(CONTACT, contact_id, "task", task_id, db_path=db_path)
    return task_id


def follow_ups(contact_id, db_path=None, include_done=False):
    ids = [l["id"] for l in link_store.links_from(CONTACT, contact_id, db_path) if l["type"] == "task"]
    tasks = [t for t in (task_store.get_task(i, db_path) for i in ids) if t]
    return [t for t in tasks if include_done or not t["done"]]


def link_project(contact_id, project_id, db_path=None):
    return link_store.add_link(CONTACT, contact_id, "project", project_id, db_path=db_path)


def projects(contact_id, db_path=None):
    return [l for l in link_store.links_from(CONTACT, contact_id, db_path) if l["type"] == "project"]
