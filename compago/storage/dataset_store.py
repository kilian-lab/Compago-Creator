"""Data Center storage: datasets (name + typed columns, optional project) and their rows."""

import json
from contextlib import closing

from ..core import datasets as rules
from . import activity_store
from .database import connect, now
from .entities import DATASET, forget


def _ds(r):
    d = dict(r)
    d["columns"] = json.loads(d["columns"] or "[]")
    return d


def _check_columns(columns):
    names = [c["name"].strip() for c in columns]
    if any(not n for n in names):
        raise ValueError("Every column needs a name")
    if len({n.lower() for n in names}) != len(names):
        raise ValueError("Column names must be unique")
    for c in columns:
        if c.get("type", "text") not in rules.TYPE_LABEL:
            raise ValueError(f"Unknown column type: {c.get('type')}")
    return [{"name": c["name"].strip(), "type": c.get("type", "text")} for c in columns]


def add_dataset(name, columns, db_path=None, project_id=None, rows=()):
    name = (name or "").strip()
    if not name:
        raise ValueError("A dataset needs a name")
    columns = _check_columns(columns)
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        ds_id = conn.execute("INSERT INTO datasets (name, columns, project_id, created_at, updated_at) "
                             "VALUES (?, ?, ?, ?, ?)", (name, json.dumps(columns), project_id, stamp, stamp)).lastrowid
        for row in rows:
            conn.execute("INSERT INTO dataset_rows (dataset_id, data, created_at) VALUES (?, ?, ?)",
                         (ds_id, json.dumps(row), stamp))
        activity_store.log(conn, "created", DATASET, ds_id, name)
        return ds_id


def get_dataset(ds_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT d.*, p.name AS project_name FROM datasets d LEFT JOIN projects p "
                           "ON p.id = d.project_id WHERE d.id = ?", (ds_id,)).fetchone()
    return _ds(row) if row else None


def list_datasets(db_path=None, project_id=None):
    sql = ("SELECT d.*, p.name AS project_name, (SELECT COUNT(*) FROM dataset_rows r WHERE r.dataset_id = d.id) "
           "AS row_count FROM datasets d LEFT JOIN projects p ON p.id = d.project_id")
    args = []
    if project_id is not None:
        sql += " WHERE d.project_id = ?"
        args.append(project_id)
    with closing(connect(db_path)) as conn:
        return [_ds(r) for r in conn.execute(sql + " ORDER BY d.name COLLATE NOCASE", args)]


def update_dataset(ds_id, db_path=None, name=None, project_id=False):
    sets, args = [], []
    if name is not None:
        if not name.strip():
            raise ValueError("A dataset needs a name")
        sets.append("name = ?")
        args.append(name.strip())
    if project_id is not False:
        sets.append("project_id = ?")
        args.append(project_id or None)
    if not sets:
        return False
    with closing(connect(db_path)) as conn, conn:
        return conn.execute(f"UPDATE datasets SET {', '.join(sets)}, updated_at = ? WHERE id = ?",
                            args + [now(), ds_id]).rowcount > 0


def set_columns(ds_id, columns, db_path=None, renames=None):
    """Change the columns. Values are converted to the new types (unreadable -> empty);
    `renames` {old: new} keeps values of renamed columns."""
    columns = _check_columns(columns)
    renames = renames or {}
    with closing(connect(db_path)) as conn, conn:
        for r in conn.execute("SELECT id, data FROM dataset_rows WHERE dataset_id = ?", (ds_id,)).fetchall():
            old = json.loads(r["data"])
            old = {renames.get(k, k): v for k, v in old.items()}
            new = {}
            for c in columns:
                try:
                    new[c["name"]] = rules.parse(old.get(c["name"]), c["type"]) if old.get(c["name"]) not in (None, "") else (
                        "" if c["type"] == "text" else None)
                except (ValueError, TypeError):
                    new[c["name"]] = None
            conn.execute("UPDATE dataset_rows SET data = ? WHERE id = ?", (json.dumps(new), r["id"]))
        conn.execute("UPDATE datasets SET columns = ?, updated_at = ? WHERE id = ?",
                     (json.dumps(columns), now(), ds_id))


def delete_dataset(ds_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT name FROM datasets WHERE id = ?", (ds_id,)).fetchone()
        if row is None:
            return False
        forget(conn, DATASET, ds_id)
        conn.execute("DELETE FROM datasets WHERE id = ?", (ds_id,))
        activity_store.log(conn, "deleted", DATASET, ds_id, row[0])
        return True


def rows(ds_id, db_path=None):
    """[{"_id": row id, column: value, …}] in insertion order."""
    with closing(connect(db_path)) as conn:
        return [dict(json.loads(r["data"]), _id=r["id"]) for r in conn.execute(
            "SELECT id, data FROM dataset_rows WHERE dataset_id = ? ORDER BY id", (ds_id,))]


def add_row(ds_id, values=None, db_path=None):
    ds = get_dataset(ds_id, db_path)
    data = {c["name"]: rules.parse((values or {}).get(c["name"]), c["type"]) for c in ds["columns"]}
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("INSERT INTO dataset_rows (dataset_id, data, created_at) VALUES (?, ?, ?)",
                            (ds_id, json.dumps(data), now())).lastrowid


def set_cell(row_id, column, text, db_path=None):
    """Parse and store one cell. Raises ValueError for e.g. 'abc' in a number column."""
    with closing(connect(db_path)) as conn, conn:
        r = conn.execute("SELECT dataset_id, data FROM dataset_rows WHERE id = ?", (row_id,)).fetchone()
        ds = conn.execute("SELECT columns FROM datasets WHERE id = ?", (r["dataset_id"],)).fetchone()
        kind = next(c["type"] for c in json.loads(ds[0]) if c["name"] == column)
        data = json.loads(r["data"])
        data[column] = rules.parse(text, kind)
        conn.execute("UPDATE dataset_rows SET data = ? WHERE id = ?", (json.dumps(data), row_id))
        return data[column]


def delete_row(row_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM dataset_rows WHERE id = ?", (row_id,)).rowcount > 0


def import_csv(path, db_path=None, name=None, project_id=None):
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        columns, data = rules.read_csv(f.read())
    from pathlib import Path
    return add_dataset(name or Path(path).stem, columns, db_path, project_id, data)


def export_csv(ds_id, path, db_path=None):
    ds = get_dataset(ds_id, db_path)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(rules.write_csv(ds["columns"], rows(ds_id, db_path)))
    return path
