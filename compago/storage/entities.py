"""Shared facts about the item types that tags, links and the activity log point to.

Tags, links and activity rows use the pair (item_type, item_id), so any item can be
connected to any other. Because SQLite cannot put a foreign key on such a pair, every
delete calls `forget()`, which removes the item's tags and links in the same transaction.
"""

from compago.i18n import tr

PROJECT, TASK, NOTE, LIST, LIST_ITEM = "project", "task", "note", "list", "list_item"
INBOX, EVENT, FILE, DATASET, GOAL = "inbox", "event", "file", "dataset", "goal"
DECISION, SOURCE, CONTACT, IDEA = "decision", "source", "contact", "idea"
TYPES = (PROJECT, TASK, NOTE, LIST, LIST_ITEM, INBOX, EVENT, FILE, DATASET, GOAL, DECISION, SOURCE, CONTACT,
         IDEA)

# table and the column that holds the item's display name
_TITLE = {
    PROJECT: ("projects", "name"),
    TASK: ("tasks", "text"),
    NOTE: ("notes", "title"),
    LIST: ("lists", "name"),
    LIST_ITEM: ("list_items", "text"),
    INBOX: ("inbox_items", "title"),
    EVENT: ("events", "title"),
    FILE: ("files", "name"),
    DATASET: ("datasets", "name"),
    GOAL: ("goals", "title"),
    DECISION: ("decisions", "title"),
    SOURCE: ("research_sources", "title"),
    CONTACT: ("contacts", "name"),
    IDEA: ("content_items", "title"),
}

LABEL = {PROJECT: tr("Projekt"), TASK: tr("Aufgabe"), NOTE: tr("Notiz"), LIST: tr("Liste"),
         LIST_ITEM: tr("Listeneintrag"), INBOX: tr("Inbox"),
         EVENT: tr("Termin"), FILE: tr("Datei"), DATASET: tr("Datensatz"), GOAL: tr("Ziel"),
         DECISION: tr("Entscheidung"), SOURCE: tr("Quelle"), CONTACT: tr("Kontakt"), IDEA: tr("Idee")}


def check_type(item_type):
    if item_type not in TYPES:
        raise ValueError(f"Unknown item type: {item_type}")
    return item_type


def title_of(conn, item_type, item_id):
    """Display name of an item, or None if it no longer exists."""
    table, column = _TITLE[check_type(item_type)]
    row = conn.execute(f"SELECT {column} FROM {table} WHERE id = ?", (item_id,)).fetchone()
    return row[0] if row else None


def exists(conn, item_type, item_id):
    return title_of(conn, item_type, item_id) is not None


def forget(conn, item_type, item_id):
    """Remove an item's tags and links in both directions. Call it inside the delete."""
    conn.execute("DELETE FROM item_tags WHERE item_type = ? AND item_id = ?", (item_type, item_id))
    conn.execute("DELETE FROM links WHERE (source_type = ? AND source_id = ?) "
                 "OR (target_type = ? AND target_id = ?)",
                 (item_type, item_id, item_type, item_id))


def update_row(conn, table, row_id, fields, allowed, stamp):
    """UPDATE only the allowed columns; sets updated_at. Returns True if a row changed."""
    unknown = set(fields) - set(allowed)
    if unknown:
        raise ValueError(f"Unknown field(s) for {table}: {', '.join(sorted(unknown))}")
    if not fields:
        return False
    names = list(fields)
    sql = f"UPDATE {table} SET " + ", ".join(f"{n} = ?" for n in names) + ", updated_at = ? WHERE id = ?"
    cur = conn.execute(sql, [fields[n] for n in names] + [stamp, row_id])
    return cur.rowcount > 0
