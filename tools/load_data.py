"""Fill a (temporary!) database with a LOT of realistic-looking test data – for load tests.

Every module gets data: projects, tasks, notes with [[links]], lists, inbox, appointments,
goals, contacts, decisions, sources, datasets, time entries, files, workflows.
Everything is clearly test data ("Last-Test …"). Never point this at the real database.
"""

import os
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from compago.storage import (contact_store, dataset_store, event_store, file_store, goal_store,
                             inbox_store, link_store, list_store, note_store, project_store,
                             record_store, task_store, time_store, workflow_store)
from compago.core import workflows as wf_rules

SIZES = {"small": dict(projects=20, tasks=300, notes=150, links_per_note=3, inbox=60, events=60,
                       lists=10, items=10, goals=10, contacts=30, records=30, datasets=3, rows=200,
                       time=150, files=30),
         "full": dict(projects=150, tasks=2000, notes=500, links_per_note=4, inbox=300, events=300,
                      lists=40, items=20, goals=40, contacts=150, records=150, datasets=8, rows=1000,
                      time=800, files=150)}


def _guard(db_path):
    real = Path(os.environ.get("APPDATA", "")) / "Compago" / "compago.db"
    if db_path is None or Path(db_path).resolve() == real.resolve():
        raise RuntimeError("Load data only into a temporary database, never into the real one")


def fill(db_path, size="full", seed=42, file_dir=None):
    """Returns a dict with how many of each thing were created."""
    _guard(db_path)
    n = SIZES[size]
    rnd = random.Random(seed)
    today = date.today()
    d = lambda days: (today + timedelta(days=days)).isoformat()   # noqa: E731
    projects = [project_store.add_project(f"Last-Test Projekt {i}", db_path,
                                          status=rnd.choice(["idee", "aktiv", "aktiv", "pausiert", "fertig"]),
                                          deadline=d(rnd.randint(-30, 120)) if rnd.random() < 0.6 else None,
                                          priority=rnd.randint(0, 3))
                for i in range(n["projects"])]
    tasks = []
    for i in range(n["tasks"]):
        tid = task_store.add_task(f"Last-Test Aufgabe {i}", db_path, project_id=rnd.choice(projects + [None]),
                                  priority=rnd.randint(0, 3),
                                  due_date=d(rnd.randint(-20, 60)) if rnd.random() < 0.5 else None)
        if rnd.random() < 0.35:
            task_store.set_done(tid, True, db_path)
        tasks.append(tid)
    titles = [f"Last-Test Notiz {i}" for i in range(n["notes"])]
    notes = []
    for i, title in enumerate(titles):
        targets = rnd.sample(titles, k=min(n["links_per_note"], len(titles)))
        body = "## Inhalt\n\n" + " ".join(f"Siehe [[{t}]]." for t in targets if t != title) + "\n\n- [ ] Punkt"
        notes.append(note_store.add_note(title, body, db_path, folder=f"Last/{i % 12}",
                                         project_id=rnd.choice(projects + [None] * 3)))
    for i in range(n["inbox"]):
        inbox_store.capture(rnd.choice([f"https://example.org/{i}", f"Idee: Last-Test Idee {i}",
                                        f"Last-Test Text {i}"]), db_path)
    for i in range(n["events"]):
        event_store.add_event(f"Last-Test Termin {i}", d(rnd.randint(-30, 60)), db_path,
                              start_time=f"{rnd.randint(7, 20):02d}:{rnd.choice(['00', '30'])}",
                              recurrence=rnd.choice(["none"] * 8 + ["weekly", "monthly"]),
                              reminder_minutes=rnd.choice([None, 10, 30]), project_id=rnd.choice(projects + [None]))
    for i in range(n["lists"]):
        lid = list_store.add_list(f"Last-Test Liste {i}", db_path)
        for j in range(n["items"]):
            list_store.add_item(lid, f"Eintrag {j}", db_path)
    for i in range(n["goals"]):
        gid = goal_store.add_goal(f"Last-Test Ziel {i}", db_path, deadline=d(rnd.randint(10, 300)))
        for j in range(3):
            mid = goal_store.add_milestone(gid, f"Meilenstein {j}", db_path)
            if rnd.random() < 0.4:
                goal_store.set_milestone_done(mid, True, db_path)
        goal_store.link(gid, "task", rnd.choice(tasks), db_path)
    for i in range(n["contacts"]):
        cid = contact_store.add_contact(f"Last-Test Kontakt {i}", db_path, company=f"Firma {i % 20}",
                                        next_follow_up=d(rnd.randint(-5, 30)) if rnd.random() < 0.3 else None)
        contact_store.add_conversation(cid, "Testgespräch", db_path, date=d(-rnd.randint(1, 90)))
    for i in range(n["records"]):
        record_store.add("decision", f"Last-Test Entscheidung {i}", db_path, context="Test")
        record_store.add("source", f"Last-Test Quelle {i}", db_path, url=f"https://example.org/s/{i}",
                         collection=f"Sammlung {i % 6}")
    for i in range(n["datasets"]):
        rows = [{"Datum": d(-k), "Wert": float(rnd.randint(0, 5000)), "Notiz": "x"} for k in range(n["rows"])]
        dataset_store.add_dataset(f"Last-Test Daten {i}", [{"name": "Datum", "type": "date"},
                                                           {"name": "Wert", "type": "number"},
                                                           {"name": "Notiz", "type": "text"}], db_path, rows=rows)
    now = datetime.now().replace(microsecond=0)
    for i in range(n["time"]):
        start = now - timedelta(days=rnd.randint(0, 30), hours=rnd.randint(1, 10))
        time_store.add_manual(start, start + timedelta(minutes=rnd.randint(10, 180)), db_path,
                              project_id=rnd.choice(projects + [None]))
    file_count = 0
    if file_dir is not None:
        file_dir = Path(file_dir)
        file_dir.mkdir(parents=True, exist_ok=True)
        for i in range(n["files"]):
            path = file_dir / f"last_test_{i}.{rnd.choice(['md', 'png', 'mp4', 'pdf'])}"
            path.write_bytes(os.urandom(64) if i % 10 else b"same content")    # some duplicates
            file_store.add_file(path, db_path, project_id=rnd.choice(projects + [None]))
            file_count += 1
    for name, trigger, config, steps in wf_rules.templates():
        workflow_store.add_workflow(name, db_path, trigger, config, steps, enabled=False)
    for _ in range(n["notes"] // 4):                    # some manual cross-module links
        link_store.add_link("note", rnd.choice(notes), "task", rnd.choice(tasks), db_path=db_path)
    return {"projects": len(projects), "tasks": len(tasks), "notes": len(notes), "inbox": n["inbox"],
            "events": n["events"], "lists": n["lists"], "goals": n["goals"], "contacts": n["contacts"],
            "records": 2 * n["records"], "datasets": n["datasets"], "dataset_rows": n["datasets"] * n["rows"],
            "time_entries": n["time"], "files": file_count, "links": len(link_store.all_links(db_path))}
