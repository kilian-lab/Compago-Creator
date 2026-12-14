"""Screenshots of the main pages into docs/checklist-run/, using a TEMPORARY database.

The sample entries below are demo data for the pictures only. They live in a temp file
and never touch the real database in %APPDATA%.

    .venv\\Scripts\\python.exe tools\\screenshots.py
"""

import os
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "docs" / "checklist-run"
DB = Path(tempfile.mkdtemp(prefix="compago-shots-")) / "demo.db"
os.environ["COMPAGO_DB"] = str(DB)          # belt and braces: nothing may use the real db

from PySide6.QtCore import QTimer                                     # noqa: E402

from compago.storage import (event_store, inbox_store, link_store, list_store, note_store, profile_store,  # noqa: E402
                             project_store, tag_store, task_store)
from compago.ui.main_window import MainWindow                         # noqa: E402
from compago.ui.qt import application                                 # noqa: E402


def d(days):
    return (date.today() + timedelta(days=days)).isoformat()


def seed():
    profile_store.save_profile("Alex", "Creator", "Mehr Videos", DB)
    solar = project_store.add_project("Solar Motor Miniatur", DB, deadline=d(12), priority=2,
                                      description="Kleiner Motor, der nur mit Licht läuft.")
    kanal = project_store.add_project("YouTube Kanal 2027", DB, deadline=d(40), status="aktiv",
                                      description="Upload-Rhythmus und Formate planen.")
    project_store.add_project("Schule: Biologie", DB, status="pausiert")
    for text, kw in [("Solarzelle bestellen", dict(project_id=solar, due_date=d(-1), priority=3)),
                     ("Gehäuse zeichnen", dict(project_id=solar, due_date=d(0), priority=2)),
                     ("Spule wickeln", dict(project_id=solar)),
                     ("Thumbnail testen", dict(project_id=kanal, due_date=d(2), priority=1)),
                     ("Skript Folge 3", dict(project_id=kanal, due_date=d(0))),
                     ("Bio-Referat lesen", dict(due_date=d(5)))]:
        task_store.add_task(text, DB, **kw)
    done = task_store.add_task("Magnete kaufen", DB, project_id=solar)
    task_store.set_done(done, True, DB)
    gear = list_store.add_list("Equipment", DB)
    for t in ("Mikrofon-Arm", "Softbox", "SD-Karte 256 GB"):
        list_store.add_item(gear, t, DB)
    list_store.add_list("Einkauf", DB)
    a = note_store.add_note("Solarzelle Funktionsprinzip",
                            "# Solarzelle\n\nLicht löst **Elektronen** aus dem Silizium.\n\n"
                            "- [x] Grundlagen\n- [ ] Wirkungsgrad messen\n\nSiehe [[Gleichstrom DC]] "
                            "und [[Motor Aufbau]].", DB, folder="Projekte/Solar", project_id=solar)
    note_store.add_note("Gleichstrom DC", "Strom fließt in eine Richtung. Zurück zu "
                        "[[Solarzelle Funktionsprinzip]].", DB, folder="Projekte/Solar", project_id=solar)
    note_store.add_note("Motor Aufbau", "Rotor, Stator, Kommutator. [[Gleichstrom DC]]", DB,
                        folder="Projekte/Solar")
    note_store.add_note("Videoideen", "- Setup-Tour\n- Solar-Motor bauen [[Motor Aufbau]]", DB,
                        folder="Kanal", project_id=kanal)
    note_store.add_note("Zellatmung", "Glukose + O2 → CO2 + H2O", DB, folder="Schule/Biologie")
    tag_store.set_tags("note", a, "physik, solar", DB)
    link_store.add_link("note", a, "project", kanal, db_path=DB)
    event_store.add_event("Dreh Folge 3", d(1), DB, start_time="10:00", end_time="13:00", project_id=kanal)
    event_store.add_event("Upload-Tag", d(-10), DB, recurrence="weekly", start_time="18:00")
    event_store.add_event("Bio-Klausur", d(6), DB)
    from compago.storage import goal_store
    goal = goal_store.add_goal("Kanal auf 15.000 Abonnenten", DB, deadline=d(120),
                               description="Regelmäßig hochladen, Thumbnails verbessern.")
    for title, done in (("2.500 Abos", True), ("5.000 Abos", True), ("10.000 Abos", True), ("15.000 Abos", False)):
        mid = goal_store.add_milestone(goal, title, DB)
        if done:
            goal_store.set_milestone_done(mid, True, DB)
    goal_store.add_task(goal, "Upload-Rhythmus festlegen", DB)
    goal_store.link(goal, "project", kanal, DB)
    from datetime import datetime, timedelta as td
    from compago.storage import time_store
    monday = date.today() - td(days=date.today().weekday())
    for day, hour, minutes, pid in ((0, 9, 120, solar), (0, 14, 45, kanal), (1, 10, 90, kanal), (2, 16, 60, solar),
                                    (3, 9, 150, solar), (4, 11, 30, None)):
        when = datetime.combine(monday + td(days=day), datetime.min.time()).replace(hour=hour)
        if when < datetime.now():
            time_store.add_manual(when, when + td(minutes=minutes), DB, project_id=pid, note="Demo")
    from compago.storage import record_store
    record_store.add("decision", "Nur noch ein Video pro Woche", DB, status="entschieden", decided_on=d(-12),
                     context="Qualität statt Menge. Mehr Zeit für Skript und Schnitt.", project_id=kanal)
    record_store.add("decision", "Neues Mikrofon?", DB, context="Rode PodMic vs. Shure MV7 – noch offen.")
    for title, url, coll, status in (("Wie Solarzellen funktionieren", "https://example.org/solar", "Solar", "gelesen"),
                                     ("Mini-Motor bauen (Anleitung)", "https://example.org/motor", "Solar", "neu"),
                                     ("Thumbnail-Studie", "https://example.org/thumbs", "Kanal", "verarbeitet")):
        record_store.add("source", title, DB, url=url, collection=coll, status=status)
    from compago.storage import contact_store
    lena = contact_store.add_contact("Demo: Lena Berg", DB, company="Studio Nord", role="Cutterin",
                                     email="lena@example.org", kind="Partner", next_follow_up=d(0),
                                     notes="Schneidet Shorts, mag klare Briefings.")
    contact_store.add_conversation(lena, "Shorts-Paket besprochen, Preis offen.", DB, date=d(-6), channel="Telefon")
    contact_store.add_follow_up(lena, "Briefing für Folge 3 schicken", DB, due_date=d(1))
    contact_store.link_project(lena, kanal, DB)
    contact_store.add_contact("Demo: Tom Graf", DB, company="Graf Media", kind="Kunde")
    from compago.storage import dataset_store
    dataset_store.add_dataset("Demo: Aufrufe pro Woche", [{"name": "Woche", "type": "date"},
                              {"name": "Aufrufe", "type": "number"}, {"name": "Likes", "type": "number"}], DB,
                              rows=[{"Woche": d(-7 * i), "Aufrufe": v, "Likes": l}
                                    for i, (v, l) in enumerate([(1800, 140), (1500, 120), (1650, 98), (900, 70),
                                                                (1200, 85), (700, 40)])])
    inbox_store.capture("https://www.youtube.com/watch?v=solar-motor", DB, category="Kanal")
    inbox_store.capture("Idee: Zeitraffer vom Löten", DB, category="Kanal")
    inbox_store.capture("Mikrofon-Arm vergleichen: Rode PSA1 vs. Elgato", DB, source="Home")
    showcase(kanal, solar)


def showcase(kanal, solar):
    """A busy creator week, so Home shows what Compago looks like in use (download page, README)."""
    import math
    import random
    from compago.core import dashboard as rules
    from compago.storage import content_store, post_store, settings_store, stats_store
    from compago.ui.home import dashboard_board as board
    rnd = random.Random(7)
    today = date.today()
    for platform, start, end, views in (("youtube", 9400, 12850, 21000), ("tiktok", 21300, 28900, 64000),
                                        ("instagram", 7800, 9450, 12500)):
        for i in range(90, -1, -1):
            t = (90 - i) / 90
            grow = start + (end - start) * (t ** 1.4) + rnd.randint(-40, 40)
            wave = 1 + .35 * math.sin((90 - i) / 3.2) + rnd.uniform(-.12, .12)
            stats_store.record(platform, today - timedelta(days=i), db_path=DB, followers=int(grow),
                               views=int(views * (.6 + t) * wave), likes=int(views * .06 * wave),
                               comments=int(views * .008 * wave))
    monday = today - timedelta(days=today.weekday())
    done_days = [(monday + timedelta(days=i)).isoformat() for i in range(today.weekday() + 1)]
    for n, (title, platform, fmt) in enumerate((
            ("Solar-Motor in 60 Sekunden", "tiktok", "short"), ("Setup-Tour 2027", "youtube", "video"),
            ("Löten im Zeitraffer", "instagram", "story"), ("3 Fehler beim Wickeln", "tiktok", "short"),
            ("Behind the Scenes: Dreh", "instagram", "carousel"))):
        post_store.add_post(title, platform, fmt, "published", DB, publish_date=done_days[n % len(done_days)],
                            publish_time=f"{8 + 2 * n:02d}:00", views=rnd.randint(1200, 9800), project_id=kanal)
    for n, (title, platform, fmt, status) in enumerate((
            ("Folge 3: Der Motor läuft", "youtube", "video", "editing"),
            ("Thumbnail-Abstimmung", "instagram", "post", "scheduled"),
            ("Q&A Livestream", "youtube", "live", "scheduled"))):
        post_store.add_post(title, platform, fmt, status, DB, publish_date=d(min(n + 1, 6 - today.weekday())
                            if today.weekday() < 6 else 0), publish_time=f"{17 + n}:00", project_id=kanal)
    for n, (title, platform, fmt, status) in enumerate((
            ("Wirkungsgrad gemessen", "tiktok", "short", "production"),
            ("Werkstatt-Rundgang", "instagram", "carousel", "script"),
            ("Solarzellen im Vergleich", "youtube", "video", "script"))):
        post_store.add_post(title, platform, fmt, status, DB, publish_date=d(7 - today.weekday() + n),
                            publish_time="18:00", project_id=kanal)
    titles = iter(("Mein Werkstatt-Setup", "Lötkolben im Test", "Solarzelle zerlegt", "Was ist Gleichstrom?",
                   "Motor Teil 1", "Motor Teil 2", "Fail-Compilation", "5 Tools unter 20 €", "Q&A mit euch",
                   "Spule wickeln in 60 s", "Ein Tag ohne Strom", "Licht für Videos", "Mikrofon-Vergleich",
                   "Werkstatt-Tour", "Upcycling-Lampe", "Kabelsalat lösen", "Thumbnail-Fehler", "Schnitt-Workflow",
                   "Kamera-Einstellungen", "Unboxing Solarpanel", "Live-Bau", "Behind the Scenes", "Projekt-Update",
                   "Fragen aus den Kommentaren", "Mini-Motor läuft!", "Lichtsensor-Hack", "Energie sparen",
                   "Schaltplan erklärt", "Reaktion auf Kommentare", "Mein erstes Video", "Outtakes", "Ideen-Brainstorm",
                   "Akkus im Vergleich", "Werkzeug-Hacks", "Sommer-Projekt", "Winter-Projekt", "Challenge", "Recap"))
    for week in range(1, 9):                           # earlier weeks: post curves and "best time" get a history
        for k in range(4):
            day = monday - timedelta(days=7 * week - (k * 2 % 7))
            hour = rnd.choice((12, 15, 18, 18, 20))
            lift = (1.7 if hour == 18 else 1) * (1.4 if day.weekday() in (3, 5) else 1)
            post_store.add_post(next(titles, "Recap"), ("youtube", "tiktok", "instagram", "youtube")[k],
                                ("video", "short", "carousel", "short")[k], "published", DB,
                                publish_date=day.isoformat(), publish_time=f"{hour}:00",
                                views=int(rnd.randint(2500, 6000) * lift), project_id=kanal)
    for title, platform, fmt in (("Solar-Boot: erste Skizze", "youtube", "video"), ("Duett mit Studio Nord", "tiktok", "short"),
                                 ("Karussell: 5 Lötfehler", "instagram", "carousel")):
        post_store.add_post(title, platform, fmt, "idea", DB, project_id=kanal)
    for platform, goal in (("youtube", 15000), ("tiktok", 35000), ("instagram", 12000)):
        stats_store.save_profile(platform, "@alexbaut", goal, DB)
    for title, cat, prio in (("Solar-Boot für den Teich", "Video", 3), ("Mini-Doku: Ein Tag in der Werkstatt", "Video", 2),
                             ("Kooperation mit Studio Nord", "Partner", 2), ("Short: Fehler, die ich gemacht habe", "Short", 1),
                             ("Livestream: Zuschauer bauen mit", "Live", 1), ("Merch: Sticker-Set", "Shop", 0)):
        content_store.add_idea(DB, title=title, category=cat, priority=prio)
    for title, day, start, end in (("Schnitt Folge 3", 0, "09:00", "11:30"), ("Call mit Lena", 0, "14:00", "14:30"),
                                   ("Thumbnail-Shooting", 0, "16:00", "17:00"), ("Materiallieferung", 2, "11:00", None),
                                   ("Livestream", 3, "19:00", "20:30"), ("Werkstatt aufräumen", 4, "10:00", "12:00"),
                                   ("Kooperation Studio Nord", 8, "15:00", "16:00"), ("Dreh Folge 4", 9, "10:00", "14:00"),
                                   ("Schnitt Folge 4", 11, "09:00", "12:00"), ("Creator-Treffen Köln", 15, "18:00", "22:00"),
                                   ("Jahresrückblick drehen", 16, "11:00", "15:00")):
        event_store.add_event(title, d(day), DB, start_time=start, end_time=end, project_id=kanal)
    for text in ("Intro schneiden", "Musik lizenzieren", "Shorts-Briefing an Lena", "Licht testen",
                 "Kommentare beantworten", "Hashtags recherchieren", "Rohmaterial sichern"):
        task_store.set_done(task_store.add_task(text, DB, project_id=kanal, due_date=d(0)), True, DB)
    from compago.storage import workspace_store
    workspace_store.ensure_defaults(DB)
    apps = DB.parent / "Programme"
    for ws, items, project, focus in (
            ("Aufnahme", (("OBS Studio", "obs64.exe"), ("Elgato Camera Hub", "CameraHub.exe"), ("Rohmaterial", None)), kanal, None),
            ("Schnitt", (("DaVinci Resolve", "Resolve.exe"), ("Audacity", "audacity.exe"), ("Projekte", None)), kanal, None),
            ("Upload", (("YouTube Studio", "https://studio.youtube.com"), ("TikTok Studio", "https://www.tiktok.com/tiktokstudio"),
                        ("Thumbnails", None)), kanal, None),
            ("Fokus", (("Notizen", None),), solar, 25)):
        wid = next(w["id"] for w in workspace_store.list_workspaces(DB) if w["name"] == ws)
        for name, path in items:
            if path and path.startswith("http"):
                workspace_store.add_item(wid, "url", name, path, DB)
                continue
            target = apps / (path or name)
            target.mkdir(parents=True, exist_ok=True) if not path else (apps.mkdir(exist_ok=True), target.touch())
            workspace_store.add_item(wid, "app" if path else "folder", name, target, DB)
        workspace_store.set_link(wid, project, True, focus, DB)
    settings_store.set(board.KEY, rules.default(), DB)              # open on the Creator view, not "Erste Schritte"
    for key in (board.UPGRADED_KEY, board.CREATOR_KEY, board.STUDIO_KEY):
        settings_store.set(key, True, DB)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    seed()
    app = application()
    from compago.ui import notifier
    notifier.FIRST_CHECK_MS = 24 * 3600 * 1000     # no reminder toasts over the pictures
    window = MainWindow(db_path=DB)
    window.shell.notifier.timer.stop()
    window.resize(1440, 900)
    window.show()
    shell = window.shell
    shots = [("home", lambda: shell.show_view("home"))]
    for key in [f.id for f in __import__("compago.features", fromlist=["FEATURES"]).FEATURES]:
        shots.append((key, lambda k=key: shell.show_view(k)))
    if "projects" in shell.pages:
        solar = project_store.list_projects(DB)[0]["id"]
        shots.append(("project-workspace", lambda: shell.open_item("project", solar)))
    if "graph" in shell.pages:
        shots = [(n, (lambda: (shell.show_view("graph"), shell.pages["graph"].settle()))
                  if n == "graph" else a) for n, a in shots]
    if "graph" in shell.pages:
        def _map():
            shell.show_view("graph")
            gp = shell.pages["graph"]
            for kind in ("task", "event", "inbox"):
                gp.kind_boxes[kind].setChecked(True)
            gp.settle()
        shots.append(("knowledge-map", _map))
    if "files" in shell.pages:
        demo = DB.parent / "Demo-Ordner"            # demo files in the temp folder, not your own
        for name, data in (("Skript Folge 3.md", "# Folge 3 - Intro, Hook, Bau des Motors."),
                           ("Thumbnail final.png", ""), ("Rohmaterial/A001.mp4", "0" * 4096),
                           ("Rohmaterial/A002.mp4", "1" * 8192), ("Musik/ambient.mp3", "2" * 2048),
                           ("Projekt.drp", "3" * 512)):
            path = demo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf-8")
        from compago.storage import file_store
        kanal = project_store.list_projects(DB)[1]["id"]
        file_store.add_file(demo / "Skript Folge 3.md", DB, project_id=kanal)
        file_store.add_file(demo / "Projekt.drp", DB)

        def _files():
            shell.show_view("files")
            fp = shell.pages["files"]
            fp.show_folder(demo)
            fp.select_path(str(demo / "Skript Folge 3.md"))
        shots = [(n, _files if n == "files" else a) for n, a in shots]
    if "workflows" in shell.pages:
        def _workflows():
            shell.show_view("workflows")
            wp = shell.pages["workflows"]
            wp.from_template("Aufgabe bei neuem Projekt")
            wp.from_template("Täglicher Überblick")
            wp.run_now()
        shots = [(n, _workflows if n == "workflows" else a) for n, a in shots]
    if "appearance" in shell.pages:
        def _preset(name):
            def go():
                shell.pages["appearance"].choose_preset(name)
                shell.show_view("home")
            return go
        shots.append(("home-warm", _preset("warm")))
        shots.append(("home-high-contrast", _preset("high_contrast")))
        shots.append(("appearance-reset", lambda: (shell.pages["appearance"].reset(), shell.show_view("appearance"))))
    if "focus" in shell.pages:
        first = project_store.list_projects(DB)[0]["id"]
        shots.append(("focus-session", lambda: (shell.show_view("focus"),
                                                 shell.pages["focus"].start(first, 25))))
    if "notes" in shell.pages:
        note = note_store.find_by_title("Solarzelle Funktionsprinzip", DB)["id"]
        shots.append(("note-open", lambda: shell.open_item("note", note)))
    def _board():                                  # the download page: the Creator view with its numbers
        from PySide6.QtWidgets import QScrollArea
        window.resize(1440, 1000)
        shell.show_view("home")
        home = shell.home

        def scroll():
            area = home.findChild(QScrollArea)
            top = home.dashboard.mapTo(area.widget(), home.dashboard.rect().topLeft()).y()
            area.verticalScrollBar().setValue(top - 24)
        QTimer.singleShot(300, scroll)
    shots.append(("home-board", _board))
    only = set(sys.argv[1:])
    queue = [s for s in shots if not only or s[0] in only]

    def step():
        if not queue:
            window.close()
            app.quit()
            return
        name, action = queue.pop(0)
        action()
        QTimer.singleShot(1800, lambda: (window.grab().save(str(OUT / f"{name}.png")),
                                        print("saved", OUT / f"{name}.png"), step()))

    QTimer.singleShot(1200, step)
    app.exec()
    print("temp database:", DB)


if __name__ == "__main__":
    main()
