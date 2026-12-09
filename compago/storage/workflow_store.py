"""Workflows and their runs. Triggers and steps are stored as JSON (see core/workflows.py)."""

import json
from contextlib import closing

from .database import connect, now


def _wf(r):
    d = dict(r)
    d["enabled"], d["is_template"] = bool(d["enabled"]), bool(d["is_template"])
    d["trigger_config"] = json.loads(d["trigger_config"] or "{}")
    d["steps"] = json.loads(d["steps"] or "[]")
    return d


def _run(r):
    d = dict(r)
    d["context"] = json.loads(d["context"] or "{}")
    d["log"] = [line for line in (d["log"] or "").split("\n") if line]
    return d


def add_workflow(name, db_path=None, trigger_type="manual", trigger_config=None, steps=None,
                 enabled=True, is_template=False):
    name = (name or "").strip()
    if not name:
        raise ValueError("A workflow needs a name")
    stamp = now()
    with closing(connect(db_path)) as conn, conn:
        return conn.execute(
            "INSERT INTO workflows (name, enabled, trigger_type, trigger_config, steps, is_template, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (name, 1 if enabled else 0, trigger_type, json.dumps(trigger_config or {}),
             json.dumps(steps or []), 1 if is_template else 0, stamp, stamp)).lastrowid


def get_workflow(workflow_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM workflows WHERE id = ?", (workflow_id,)).fetchone()
    return _wf(row) if row else None


def list_workflows(db_path=None, templates=False, trigger_type=None, enabled_only=False):
    sql, args = "SELECT * FROM workflows WHERE is_template = ?", [1 if templates else 0]
    if trigger_type:
        sql += " AND trigger_type = ?"
        args.append(trigger_type)
    if enabled_only:
        sql += " AND enabled = 1"
    with closing(connect(db_path)) as conn:
        return [_wf(r) for r in conn.execute(sql + " ORDER BY name COLLATE NOCASE", args)]


def update_workflow(workflow_id, db_path=None, **fields):
    allowed = {"name", "enabled", "trigger_type", "trigger_config", "steps"}
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(f"Unknown workflow field(s): {', '.join(sorted(unknown))}")
    if "name" in fields and not (fields["name"] or "").strip():
        raise ValueError("A workflow needs a name")
    values = {}
    for key, value in fields.items():
        if key in ("trigger_config", "steps"):
            value = json.dumps(value)
        elif key == "enabled":
            value = 1 if value else 0
        elif key == "name":
            value = value.strip()
        values[key] = value
    if not values:
        return False
    sets = ", ".join(f"{k} = ?" for k in values)
    with closing(connect(db_path)) as conn, conn:
        return conn.execute(f"UPDATE workflows SET {sets}, updated_at = ? WHERE id = ?",
                            list(values.values()) + [now(), workflow_id]).rowcount > 0


def duplicate_workflow(workflow_id, db_path=None, name=None, as_template=False):
    wf = get_workflow(workflow_id, db_path)
    if wf is None:
        return None
    return add_workflow(name or f"{wf['name']} (Kopie)", db_path, wf["trigger_type"], wf["trigger_config"],
                        wf["steps"], enabled=False if not as_template else True, is_template=as_template)


def delete_workflow(workflow_id, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM workflows WHERE id = ?", (workflow_id,)).rowcount > 0


# --- runs ------------------------------------------------------------------------------
def start_run(workflow_id, trigger, context, db_path=None):
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("INSERT INTO workflow_runs (workflow_id, trigger, context, started_at) "
                            "VALUES (?, ?, ?, ?)", (workflow_id, trigger, json.dumps(context, default=str),
                                                     now())).lastrowid


def update_run(run_id, db_path=None, status=None, step=None, log_lines=(), error=None, context=None,
               resume_at=None):
    with closing(connect(db_path)) as conn, conn:
        row = conn.execute("SELECT log FROM workflow_runs WHERE id = ?", (run_id,)).fetchone()
        if row is None:
            return False
        log = row[0] + "".join(f"{line}\n" for line in log_lines)
        sets, args = ["log = ?"], [log]
        if status:
            sets.append("status = ?")
            args.append(status)
            if status in ("ok", "skipped", "failed", "cancelled"):
                sets.append("finished_at = ?")
                args.append(now())
        if step is not None:
            sets.append("step = ?")
            args.append(step)
        if resume_at is not None:
            sets.append("resume_at = ?")
            args.append(resume_at)
        if error is not None:
            sets.append("error = ?")
            args.append(error)
        if context is not None:
            sets.append("context = ?")
            args.append(json.dumps(context, default=str))
        conn.execute(f"UPDATE workflow_runs SET {', '.join(sets)} WHERE id = ?", args + [run_id])
        return True


def get_run(run_id, db_path=None):
    with closing(connect(db_path)) as conn:
        row = conn.execute("SELECT r.*, w.name AS workflow_name FROM workflow_runs r JOIN workflows w "
                           "ON w.id = r.workflow_id WHERE r.id = ?", (run_id,)).fetchone()
    return _run(row) if row else None


def list_runs(db_path=None, workflow_id=None, status=None, limit=50):
    sql = ("SELECT r.*, w.name AS workflow_name FROM workflow_runs r JOIN workflows w "
           "ON w.id = r.workflow_id")
    where, args = [], []
    if workflow_id is not None:
        where.append("r.workflow_id = ?")
        args.append(workflow_id)
    if status:
        where.append("r.status = ?")
        args.append(status)
    if where:
        sql += " WHERE " + " AND ".join(where)
    with closing(connect(db_path)) as conn:
        return [_run(r) for r in conn.execute(sql + " ORDER BY r.id DESC LIMIT ?", args + [limit])]


def stats(workflow_id=None, db_path=None):
    """{'ok': n, 'failed': n, 'skipped': n, 'waiting': n, 'running': n, 'cancelled': n}"""
    sql = "SELECT status, COUNT(*) FROM workflow_runs"
    args = []
    if workflow_id is not None:
        sql += " WHERE workflow_id = ?"
        args.append(workflow_id)
    out = {k: 0 for k in ("ok", "failed", "skipped", "waiting", "running", "cancelled")}
    with closing(connect(db_path)) as conn:
        for status, count in conn.execute(sql + " GROUP BY status", args):
            out[status] = count
    return out


def last_run(workflow_id, db_path=None):
    runs = list_runs(db_path, workflow_id, limit=1)
    return runs[0] if runs else None
