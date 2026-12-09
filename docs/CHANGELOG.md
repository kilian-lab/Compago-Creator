# Changelog

Compago hieß bis v0.51 **NodusOS**.

Newest first. Dates are commit dates. The entries up to 0.1.0 were backfilled from
`git log` on 2026-11-29.

## Versionen (seit 05.12.2026)

Jede größere Änderung bekommt eine Version: **v0.<Phase>.<Korrektur>**, bis zur ersten
stabilen Ausgabe mit dem Zusatz **Beta**. Die mittlere Zahl ist die Phase (v0.45 = Phase 45),
die letzte zählt kleine Korrekturen derselben Phase. Die Version steht in `compago/__init__.py` (bis v0.51: `nodusos/__init__.py`),
in Einstellungen → Über, im Namen des Versand-Pakets und als Git-Tag (`v0.45.0-beta`).
Die Tags v0.32 bis v0.44 wurden am 05.12.2026 nachträglich auf den letzten Commit der Phase gesetzt.

| Version | Datum | Was |
|---|---|---|
| v0.62.2 Beta | 09.12.2026 | Updates kommen jetzt von GitHub: Einstellungen → Über Compago → „Nach Updates suchen“ liest latest.json aus dem neuesten Release auf github.com/kilian-lab/Compago-Creator und lädt das Setup von dort (Prüfsumme wie bisher). Neue Releases werden deshalb als normale Releases veröffentlicht, nicht als Vorabversion |
| v0.62.1 Beta | 09.12.2026 | Bereit für GitHub: README neu (Funktionen, Installation, Datenablage, Dienste, Entwicklung) mit neuen Screenshots aus Demo-Daten (docs/screenshots/), LICENSE (alle Rechte vorbehalten, passend zu „Rechtliches“), THIRD_PARTY_NOTICES.md (PySide6/Qt LGPL-3.0, psutil, anthropic, PyInstaller, Inno Setup), .gitignore für Nutzerdaten, Datenbanken, Logs, OAuth-/Schlüsseldateien und Build-Ausgaben. Eigener Kanalname aus Beispieltexten entfernt (@YourChannel), Spruch Q003 neu formuliert (war zu nah an einem bekannten Zitat), Umbenennungsfehler „COMPAGOOS“ in Begrüßungen und Overlay behoben, letzte NodusOS-Namen (Thread-Name, DPAPI-Beschreibung) ersetzt. Test „Verlauf und flache Karten“ wartet jetzt auf das Ende der Einblend-Animation |
| v0.62.0 Beta | 08.12.2026 | Phase 62 – Videoschnitt: Compago findet installierte Schnittprogramme (DaVinci Resolve, Premiere Pro, CapCut, Filmora, VEGAS Pro, Shotcut, Kdenlive, HitFilm, Lightworks) oder ein selbst gewähltes Programm. „Schneiden“ auf der OBS-Karte gibt die letzte Aufnahme dorthin (direkt, oder Programm starten + Datei markiert im Explorer). Karte „Videoschnitt“ unter Integrationen |
| v0.61.0 Beta | 08.12.2026 | Phase 61 – OBS Studio verbunden (über den eingebauten OBS-WebSocket, ab OBS 28, ohne Zusatzinstallation): Karte „OBS Studio“ auf der Startseite – Aufnahme starten/stoppen/pausieren, live gehen, Szenen wechseln; fertige Aufnahmen kommen als Mitteilung. Einrichtung unter Integrationen (Adresse, Port, Passwort verschlüsselt, Test) |
| v0.60.0 Beta | 08.12.2026 | Phase 60 – „Beste Zeit zum Posten“: Compago lernt aus deinen eigenen Beiträgen, an welchem Wochentag und zu welcher Uhrzeit sie am besten laufen. Neue Karte in Analytics (Wochentag × Uhrzeit als Heatmap, jeder Beitrag fair mit seinen Nachbarn verglichen), Knopf „Beste Zeit“ im Planer setzt den nächsten guten Termin. Daten: deine letzten 50 YouTube-Videos (mit dem öffentlichen API-Schlüssel) und die Aufrufe, die du bei veröffentlichten Beiträgen im Planer einträgst (neues Feld) |
| v0.59.2 Beta | 07.12.2026 | „YouTube-Studio“ spricht jetzt die App-Sprache (war komplett deutsch): alle Texte der Seite und des Video-Fensters sowie die Fehlermeldungen von Google/YouTube übersetzt (Englisch, Spanisch, Französisch, Italienisch, Portugiesisch, Türkisch). Der Übersetzungs-Test prüft die Seite jetzt mit |
| v0.59.1 Beta | 07.12.2026 | Fix: Das installierte Compago stürzte beim Öffnen von „YouTube-Studio“ ab – die Seite fehlte seit Phase 51 im Setup (war damals geparkt). Fix: „Bearbeiten“ in Analytics stürzte bei mehr als 2,1 Mrd. Aufrufen ab; die Zahlenfelder nehmen jetzt beliebig große Zahlen |
| v0.59.0 Beta | 07.12.2026 | Updates in der App: Einstellungen → Über Compago → „Nach Updates suchen“ / „Jetzt aktualisieren“ lädt das neue Setup, prüft die SHA-256-Prüfsumme und aktualisiert still an Ort und Stelle (Daten bleiben, Compago startet von selbst neu); beim Start optional eine Mitteilung, wenn eine neue Version da ist. Das Setup-Skript schreibt dazu latest.json. Analytics zeigt jetzt schon ab dem ersten Eintrag Diagramme (animierter Verlauf mit Fadenkreuz, Plattform-Vergleich als Balken, Ziel-Ring), große Zahlen als „Mrd.“, und die öffentlichen YouTube-Zahlen kommen einmal am Tag nach dem Start von selbst dazu |
| v0.58.0 Beta | 07.12.2026 | Studio-Look: neue Farbwahl „Burgund“ (Creme-Glas, Weinrot) und eine animierte Creator-Ansicht mit Diagrammen: große Wochen-Karte mit Fortschrittsring, vier Kennzahl-Kacheln mit hochzählenden Zahlen, Verlaufslinie und Anheben unter der Maus, Flächendiagramm Wachstum (30 Tage) mit Fadenkreuz, Ring „Beitrags-Mix“ je Plattform. Eine unveränderte alte Creator-Ansicht wird einmal umgestellt |
| v0.57.1 Beta | 07.12.2026 | Echter Test mit Ollama und llama3.1:8b: Kapitel in der Beschreibung setzt jetzt Compago selbst aus den Notizen ein (das kleine Modell hatte Zeiten erfunden), Titel höchstens 10, Hinweis, dass die erste lokale Antwort bis zu einer Minute braucht |
| v0.57.0 Beta | 07.12.2026 | Lokale KI im KI-Assistenten: Auswahl „Claude (Anthropic-Schlüssel)“ oder „Lokal auf diesem PC (Ollama)“ – kostenlos und privat, nichts geht nach außen; Dialog „Lokale KI einrichten“ erkennt Ollama, listet die geladenen Modelle und lädt llama3.1:8b (4,9 GB) mit Fortschritt; die Seite sagt, dass lokale Entwürfe einfacher sind; Fehler in Worten (Ollama läuft nicht, Modell fehlt) |
| v0.56.0 Beta | 07.12.2026 | KI im Werkzeuge-Tab: neuer Chip „KI-Assistent“ (öffnet zuerst) – Claude (Anthropic, Modell claude-opus-5-5) schreibt 10 Titel zu einem Thema, eine YouTube-Beschreibung (Kapitel nur mit echten Zeiten, keine erfundenen), ein Shorts-Skript (Hook, Inhalt, Call to Action), Captions je Plattform aus einem Text und 8 Video-Ideen aus Kanal, geplanten Beiträgen und gespeicherten Ideen (direkt „Als Idee speichern“); eigener Anthropic-Schlüssel, verschlüsselt auf dem PC, Anleitung im Dialog; die Seite sagt, dass der Text an Anthropic geht; Fehler in Worten; die lokalen Werkzeuge bleiben |
| v0.55.2 Beta | 07.12.2026 | YouTube-Zahlen ohne aufwendige Anbindung: Kanalname + ein kostenloser API-Schlüssel von Google (Anleitung im Dialog, 3 Schritte) – Compago holt Abonnenten und Aufrufe selbst und trägt sie in Analytics ein, danach einmal am Tag automatisch; von Hand eingetragene Likes/Kommentare bleiben; Fehler werden in Worten gezeigt; leere YouTube-Analytics zeigt den Weg dorthin; der getippte Kanalname geht beim Schlüssel-Dialog nicht mehr verloren |
| v0.55.1 Beta | 06.12.2026 | Integrationen repariert: „Profil öffnen“ reagiert sofort nach dem Tippen (vorher blieb der Knopf gesperrt, bis man das Feld verließ – der Klick tat nichts) und speichert dabei; Zähler „n von 9 eingerichtet“ aktualisiert sich gleich; Ziel-Pfeile zählen in 100er-Schritten; gesperrte Knöpfe sehen jetzt überall gesperrt aus; „YouTube verbinden …“ wird nicht mehr abgeschnitten |
| v0.55.0 Beta | 06.12.2026 | Compago wird zur Creator- und Social-Media-App und heißt jetzt **Compago Creator** (Ordner, Daten und Compago.exe behalten den kurzen Namen): Leiste in drei Säulen Erstellen / Verwalten / Wachsen; neu Content-Planer (Board + Zeitplan für YouTube, TikTok, Instagram, X, Threads, LinkedIn, Facebook, Twitch, Pinterest; alte Video-Pipeline übernommen), Analytics (Zahlen je Plattform mit Verlauf und Ziel), Integrationen (Profile je Plattform; YouTube-Studio repariert, sein Sync füllt Analytics), Werkzeuge (Text-Check, Titel-Vorlagen, Beschreibung mit Kapiteln, Hashtag-Sets – ohne KI); Dateien heißt Mediathek (Creator-Medien zuerst, mehr Formate); Startseite mit Ansicht „Creator“; 12 frühere Bereiche (Notizen, Inbox, Ziele, Listen, Graph, Daten, Kontakte, Recherche, Entscheidungen, Workflows, Briefing, alte YouTube-Pipeline) samt Startseiten-Widgets und Suche aus der App entfernt – ihre Einträge bleiben unangetastet in der Datenbank; Strg+I legt jetzt eine Idee an; Einstellungen → Verlauf öffnen; Tabellenkopf dunkel; „&“ in Startseiten-Zeilen sichtbar |
| v0.54.3 Beta | 06.12.2026 | Fehler aus der Bewertung behoben: Workflows-Knopf „Wiederholen“ nicht mehr abgeschnitten (eigene Zeile); Graph-Häkchen stehen dicht an ihrem eigenen Wort; Erinnerung unten rechts hat ein ×, bleibt stehen solange die Maus darauf liegt; wackeliger Scroll-Test wartet jetzt auf das Ergebnis statt fest 0,6 s |
| v0.54.2 Beta | 06.12.2026 | Kleine Versionsanzeige („v0.54.2 Beta“) unten rechts im Fenster; neuer Bereich „Rechtliches“ in den Einstellungen (Urheberrechtshinweis in allen 7 Sprachen) |
| v0.54.1 Beta | 06.12.2026 | Fensterecken sauber: Windows zeichnet um das runde Fenster keine eigene kleine Ecke, keinen grauen Rand und keinen eckigen Schatten mehr; Matt-Glas nutzt nur die Windows-Ecke |
| v0.54.0 Beta | 06.12.2026 | Phase 54: neuer heller Stil „Grau-Weiß“ – hellgrauer Grund, weiße Glaskarten und -knöpfe, dunkle Schrift; feine Linien werden im hellen Stil automatisch dunkel |
| v0.53.3 Beta | 06.12.2026 | Minimieren, Maximieren, Schließen und ‹ › wieder mit eckiger Hover-Fläche (kein runder, wandernder Schein mehr) |
| v0.53.2 Beta | 06.12.2026 | Das Fenster selbst ist rund (22 px statt der kleinen Windows-Ecke), weich geglättet, mit feiner Kante; maximiert eckig wie bei Windows |
| v0.53.1 Beta | 06.12.2026 | Knöpfe sind echte Pillen (Rundung = halbe Höhe, auch die Leiste); vorher zeichnete Qt bei manchen Knöpfen gar keine Rundung |
| v0.53.0 Beta | 06.12.2026 | Runde Ecken: Fensterecken (Windows 11), Listen, Felder, Menüs, Kacheln und Karten runder (Einstellung „Rundung aller Ecken“, 135 %); neuer Stil **Matt-Glas**: mattes Glas ohne Glanz, unter Windows 11 scheint der Desktop matt durch das ganze Fenster |
| v0.52.1 Beta | 05.12.2026 | Erste fertige Setup.exe (PyInstaller 6.22, Inno Setup 6.7). Deinstallieren entfernt den Autostart nur, wenn er auf diese Installation zeigt; Test- und Demo-Starts (COMPAGO_DB) fassen den Autostart nie an |
| v0.52.0 Beta | 05.12.2026 | **NodusOS heißt jetzt Compago** (lat. „Zusammenfügung“): Name überall, Paket `compago`, Daten nach %APPDATA%\Compago übernommen (Sicherung vorher, Original bleibt), Autostart umgezogen, alte Exporte, Links und Umgebungsvariable gelten weiter. Ältere Zeilen behalten den alten Namen |
| v0.51.0 Beta | 05.12.2026 | Vorbereitung Setup.exe: Pack-Rezept (PyInstaller), Setup-Rezept (Inno Setup, ohne Adminrechte, Startmenü/Desktop, Deinstallieren, Daten bleiben), Neustart/Autostart finden das installierte Programm |
| v0.50.0 Beta | 05.12.2026 | Eigene schwarze Titelleiste statt der grauen von Windows: Nodus-Zeichen, Zurück/Vor, Fensterknöpfe im Windows-11-Stil; Snap-Layouts, Ziehen, Doppelklick, Kantenziehen und F11 bleiben |
| v0.49.0 Beta | 05.12.2026 | Aufnahme-Wächter: erkennt OBS, Streamlabs, XSplit, Bandicam; warnt einmal pro Aufnahme bei wenig Platz im OBS-Aufnahmeordner oder heißer GPU (Grenzen einstellbar), Laufzeit im Overlay |
| v0.48.0 Beta | 05.12.2026 | Desktop-Overlay: immer oben, To-do-Liste zum Abhaken und Neu-Anlegen (zählt für die Serie), CPU/RAM/GPU-Temperatur, verschiebbar, beim Sperren versteckt; Schalter in Einstellungen → Allgemein |
| v0.47.0 Beta | 05.12.2026 | Serien und Erfolge: Tage in Folge mit erledigter Aufgabe, 33 Meilensteine (Aufgaben, Serie, Videos, Fokus, Projekte, Notizen), Hinweis beim Erreichen, Home-Widget „Serie & Erfolge“, Liste in Deine Bilanz |
| v0.46.0 Beta | 05.12.2026 | F11: Vollbild an / aus (überall, auch auf dem Sperrbildschirm), in F1 und Einstellungen aufgeführt |
| v0.45.0 Beta | 05.12.2026 | Versionsnummern: eine Version für alles, Paketname `NodusOS-v0.45.0-beta.zip`, Anzeige unter Über |
| v0.44.0 Beta | 04.12.2026 | Begrüßung und Spruch nur noch beim Entsperren (Sperrbildschirm), keine Karte mehr auf Home |
| v0.43.0 Beta | 04.12.2026 | Begrüßung zeigt die 150 Sprüche in der eingestellten Sprache, Anführungszeichen je Sprache |
| v0.42.0 Beta | 04.12.2026 | Sprüche-Datenbank: 150 Sprüche in 7 Sprachen mit Prüfbericht |
| v0.41.0 Beta | 04.12.2026 | Versand-Paket per `tools/make_release.py`, ohne eigene Daten |
| v0.40.0 Beta | 04.12.2026 | Erster Start: Arbeitsbereiche nach Beruf, Sprachwahl in der Einrichtung, erstes Ziel, „Erste Schritte“ |
| v0.39.0 Beta | 03.12.2026 | Sieben Sprachen: Deutsch, Englisch, Spanisch, Französisch, Italienisch, Portugiesisch, Türkisch |
| v0.38.0 Beta | 03.12.2026 | Einstellungen-Seite über das Namenssymbol (Strg+,) |
| v0.37.0 Beta | 03.12.2026 | Weiches Scrollen überall |
| v0.36.0 Beta | 03.12.2026 | Ruhiger Hintergrund mit weichen Punkten |
| v0.35.0 Beta | 03.12.2026 | Nodus-Design in Salbeigrün als Standard, Nodus-Zeichen überall |
| v0.34.0 Beta | 03.12.2026 | Startseite mit echten Funktionen (Jetzt dran, Kurz notiert, Tagesplan …) |
| v0.33.0 Beta | 03.12.2026 | Lebendige Bewegung in der ganzen App |
| v0.32.0 Beta | 02.12.2026 | App-Passwort mit Sperrbildschirm, flüssige Bilder in Monitor-Frequenz |

## Unreleased (Master Checklist run, 2026-11-29)

### Phase 30: Templates, undo, shortcuts, alerts (Parts 5, 12, 23.8, 24)
- Projekte → **Vorlagen …**: five built-in templates, own ones from a project, import/export.
- **Ctrl+Z** brings the last deleted task or note back (with subtasks, tags, links, versions).
- Alt+←/→ through visited pages, Ctrl+1…9, **F1** shows all shortcuts.
- Alerts for full RAM and a busy processor. GPU clock and power on the System page.
- Unexpected errors are written to `fehler.log` next to the database and told in plain words.

### Phase 29: Fine-tuning of the look (Part 26)
- Darstellung got tabs: Farben, Glas, Hintergrund, Schrift, Layout, Bewegung. One table
  (`ui/appearance_options.py`) drives defaults, validation, tokens and the page; "↺" per option.
- Own wallpaper (fit, align, opacity, dim, colour veil), gradients, fonts, densities, rail size,
  flat mode without glass, animation speed and strength. Own styles can be renamed and copied.
- Fixed: a change made while an own style was active was ignored.
- 15 new tests, including random looks on every page.

### Phase 28: Ideas, versions, history, links everywhere (Parts 2, 3, 23.7)
- **Ideen** page: general and video ideas with category, priority, tags, links; become a task or project.
- **Verlauf** page (time machine): activity across all modules, per day, with milestones.
- Notes: versions with comparison and restore. Any item can be linked with any other; files
  can be attached (the file stays where it is).
- Tasks: category, reminder, history, timeline. Projects: history names old → new values.
- Map: ideas, sources, dependencies. Briefing: workflow runs. Home: widget Ideen.
- Fixed: a Python `event()` handler ran for every event of every card; replaced by two mouse handlers.
- Migration 16. 16 new tests.

### Phase 27: Animations reworked after YouTube tutorials (the developer's request)
- Notes and links of 7 tutorials: `docs/research/smooth-animation.md`.
- Pages: heading first, then card by card; steep arriving curve, calm leaving curve; shorter
  hover times, press feedback, rail pill timed by distance with a tiny overshoot, bars one by one.
- Page transitions measured at ~16 ms per frame (60 fps) at 1920x1080.
- Fixed: the greeting card was drawn at twice its offset during a transition. 4 new tests.

### Phase 26: No more lag, and animations (the developer's request)
- **Root cause 1:** the process list. psutil kept Python's lock, so even its background thread
  froze the window up to 0.77 s every 2 s. Now one Windows call (`system/winprocs.py`, ctypes).
- **Root cause 2:** every glass panel was redrawn from scratch on each backdrop frame. Its
  surface is now a cached picture (64 MB limit).
- Aufgaben built its rows three times when first opened; now once, 50 at a time.
- Graph: rough drawing while it moves, sharp when still; each line adjusted once per step.
- Animations (`ui/motion.py`): pages and project tabs glide in, the lit pill slides along the
  rail, icons grow under the mouse, cards light up, rings glide, charts grow, toasts slide,
  dialogs fade. All off with "Weniger Bewegung".
- `tools/lag_report.py` measures stalls of the real window. 15 new tests.

### Phase 25: Customizable Home (Part 1)
- "Anpassen" on Home: move (drag or arrows), resize, add, remove and configure widgets; up to
  8 views, 6 templates, reset. 14 new widget types (Kalender, Fristen, Ziele, Listen,
  Aktivität, Dateien, Schnellstart, Text …). The standard view shows the same cards as before.
- Home adapts to narrow windows; the clock shows weekday and date.
- Long titles in Home cards get "…" and no longer stretch their card.
- A damaged layout setting falls back to the standard view. 13 new tests.

### Phase 24: Projects (Part 4), picture gallery, centred rail
- Projects: milestones, board, plan (bars, milestones, dependency lines), statistics,
  search, related projects, category, colour, icon, cover image.
- Tasks and projects can wait for each other (a hint only; circles are refused).
- **Dateien:** gallery with picture thumbnails, loaded in the background and only for what is
  on screen; "Liste"/"Galerie" switch. Phone photos are shown upright. The collection
  entries are now called "Bilder (gesammelt)" etc., and an empty collection explains itself.
  The places use Windows' real folders, even when they were moved.
- The N logo and the house icon are centred in the rail (they were 4 px too far left).
- Migration 15. 9 new tests.

### Phase 23: Subtasks, repeating tasks, Kanban, workflow stability (Parts 3 and 15)
- Subtasks (one level; they share the parent's project and are deleted with it), repeating
  tasks (daily to yearly; one follow-up when ticked off), Kanban board on the Aufgaben page.
- Fixed: after a restart every waiting workflow delay resumed after 1 s instead of at its time.
- Fixed: a workflow run cut off by a crash stayed "running" for ever; it is now "failed" and repeatable.
- Delays over 24 days no longer overflow Qt's timer.
- Migration 14 (the database is backed up first, as before every migration). 11 new tests.

### Phase 22: Backups and stability (Parts 15/16)
- **Sicherung** feature (`storage/backup.py`): back up now, one automatic copy on the first
  start of a day, restore (the state before is saved first), integrity check, export a copy.
  Only automatic copies beyond the newest 14 are deleted. Damaged or newer files are refused.
- System page shows NodusOS's own CPU and RAM.
- Fixed: ghost buttons were drawn with square corners (radius larger than half the height).
- 7 new tests, including two restarts with data in every module.

### After Phase 21: the developer's three wishes (load tests, darker background, simpler start card)
- **Start card:** only the greeting ("Guten Abend, Alex.") and the quote. The bold caps line
  and "Was möchtest du als Nächstes tun?" are gone.
- **Darker background** like the developer's reference screenshot: base colour #020203, colour glows
  at about 40 % of their old strength. The dot grid is slightly brighter (alpha 16 → 20).
- **Load tests:** `tools/load_data.py` fills a temporary database with test data in every
  module (full size: 150 projects, 2000 tasks, 500 linked notes, 300 inbox items, 300
  appointments, 8000 data rows …). It refuses the real database. `tools/load_report.py`
  times every page and writes `docs/PERFORMANCE.md`. `tests/test_load.py` (8 tests) keeps the fixes in.
- **Fixes for what the load test found:**
  - Tasks page builds 150 rows at a time, Inbox 200, with a "Weitere anzeigen" button.
    A task or item opened from elsewhere is always shown. (2000 tasks: 75 s → see PERFORMANCE.md)
  - Knowledge Map shows at most the 1200 best-connected nodes ("… ausgeblendet" in the
    info line), and big graphs use fewer, faster-cooling layout steps.
  - Reminders: 4 or more overdue (or due-today) tasks become one notification
    ("500 Aufgaben überfällig") instead of one per task.

### Phase 21: Appearance engine (Part 26)
- **Darstellung** feature: 8 styles (Liquid Glass – the default and unchanged, Frosted
  Glass, Minimal Dark, Pure Black, Monochrom, Warm Workspace, Neon, Hoher Kontrast).
  - Accent colour (9 swatches, colour dialog, HEX).
  - Glass strength 30–250 %, blur 4–20, text size 85–135 %.
  - Background animation on/off, "Weniger Bewegung" (no slide/fade, still background).
  - Own styles (save/delete), export/import as JSON (validated, unknown values replaced
    by defaults), "Zurücksetzen".
  - A readability check (WCAG contrast of text on glass, accent on background, warnings).
- Everything applies **live** to the whole app and is restored at start. One token
  pipeline: `ui/appearance.py` resolves the settings, `ui/theme.py` is rebuilt from
  them, the window gets the new stylesheet, and the backdrop and rail repaint.
- Light mode is not built: every page is designed for dark glass (noted in the checklist).
  Ring and chart colours change after a restart.
- 4 new tests.
- **Faster start:** feature pages are now built the first time they are opened
  (`LazyPages` in `ui/shell.py`). Only Fokus and Zeit are built at start, because their
  timers may still be running. Building the main window went from ~1.5 s to ~0.2 s with 23
  features.

### Phase 20: Personal CRM (P4)
- **Kontakte** feature: name, company, role, e-mail (checked), phone, kind (Kunde,
  Kollege, Partner …), notes and "Nachfassen am".
  - A conversation log (channel + summary; right-click deletes).
  - Follow-up tasks (normal tasks linked to the contact) and linked projects.
  - "Zuletzt Kontakt" is shown. Search, a kind filter, "Nur Nachfassen fällig".
- A follow-up that is due creates a notification ("Nachfassen: …"); clicking it opens
  the contact.
- Contact data stays in the local database only.
- **Rail:** with 20+ features the icons now sit in an invisible scroll area (mouse
  wheel). Before, they overlapped in small windows. The active icon is always scrolled
  into view.
- Migration 13 (`contacts`, `conversations`). 4 new tests.

### Phase 19: Decision Log + Research Center (P4)
- **Entscheidungen**: title, context/options/reasons, "entschieden am", status (offen →
  entschieden → Ergebnis geprüft / verworfen), outcome, project. Status changes go into
  the history. Search and a status filter.
- **Recherche**: sources with a link, description, collection and reading status (neu /
  gelesen / verarbeitet / verworfen) and a project. Pasting a link fills the link and a
  readable title. Related sources are linked to each other. "Bericht als Notiz"
  summarises a collection (grouped by status) as a note in the folder "Recherche".
- Both: link existing notes or create a new note right there; everything saves while you type.
- One shared page (`features/records/view.py`) and store (`storage/record_store.py`).
  Migration 12. 4 new tests.

### Phase 18: Time Tracker (P4)
- **Zeit** feature:
  - A timer per project/task with a note (one at a time; starting another stops the
    old one). Home shows "Zeit 0:12:03" while it runs.
  - Manual entries: date, start and duration ("1:30", "90", "1,5h"; at most 24 h,
    the end after the start).
  - Week view (◀ ▶, calendar week) of every entry; Focus sessions count automatically.
    Right-click deletes manual and timer entries.
  - Report: total, time per project (bars), hours per day (chart), CSV export of the week.
- Fixed before commit: right after a timer started (0 s) the project bars divided by zero.
- The chart's y-axis shows decimals for small values (it used to show "1, 1" for 0.75 and 1.5).
- Migration 11 (`time_entries`). 4 new tests.

### Phase 17: Goal Center (P4)
- **Ziele** feature: goals with status (aktiv / pausiert / erreicht / aufgegeben), a
  deadline and a description.
  - Milestones (tick off, right-click deletes) and tasks for the goal (linked goal → task).
  - Linked projects, and a history (created, milestones, reached).
  - Progress = done milestones + done tasks / all of them. Statistics: active,
    reached, average progress.
- Goals appear in the Briefing (section "Ziele") and as nodes in the Knowledge Map.
- Fixed before commit: loading a goal wrote a "geändert" entry, because the date field
  reported its own value when it was filled. A test now makes sure loading never writes.
- Migration 10 (`goals`, `goal_milestones`). 4 new tests.

### Phase 16: Data Center (P3)
- **Daten** feature: your own tables with typed columns (Text / Zahl / Datum).
  - Edit cells directly. Invalid input is rejected with a message.
  - + Zeile, delete a row, "Spalten …" (add, rename, change type; values are converted),
    rename, delete, belongs to a project.
  - Search, and a column filter (contains, =, >, <).
  - CSV import (`;` or `,`, types detected, German numbers/dates) and export
    (`;`, decimal comma).
  - A chart (line or bars, painted with QPainter, no library): X column, Y column
    plus a comparison column, and sum / average / count for equal X values.
  - Statistics: count, sum, average, min, median, max.
- Number parsing: "1.234,5" = 1234.5, and "2.000" = 2000 (German thousands separator;
  documented).
- Migration 9 (`datasets`, `dataset_rows`). 4 new tests.

### Phase 15: customizable rail (Part 12.2 / 26.11)
- Profile button → **"Leiste anpassen …"**: show or hide features, drag to reorder, and
  ★ pins favourites right below Home (with a thin line). "Zurücksetzen" restores the default.
- Hidden features stay reachable via Ctrl+K. Focus Mode's distraction-free rail restores
  *your* rail afterwards. Saved in `rail_prefs`.
- `core/navigation.py` (pure), `ui/rail_dialog.py`. 3 new tests.

### Phase 14: Workflow Automation (P3)
- **Workflows** feature: one trigger plus a list of steps.
  - Triggers: manual, schedule (daily / weekly / every N minutes), new task, task done,
    new note, new project, project status changed (optionally to a given status),
    new Inbox item (optionally of a kind), new file in a watched folder.
  - Steps:
    - **action** (12 kinds: create task/note, notification, put in Inbox, set the
      project status, archive, "project done when all tasks are", convert an Inbox
      item, collect a file, project report, creator report, daily overview)
    - **condition** (if false: skip N steps or stop)
    - **wait** (delay)
    - **approval** (the run waits for "Freigeben")
  - Actions have retries and "ignore the error". `{task.text}`, `{project.name}` …
    placeholders.
- Runs are stored (`workflow_runs`, migration 8) with status, duration, a log and the
  error in plain words. Failed runs can be retried from the step that failed. Waiting
  runs are approved or rejected on the page. Statistics per workflow.
- Notifications (new category "Workflows") for "Freigabe nötig" and "fehlgeschlagen".
- Safety:
  - Actions only touch NodusOS data: no programs, no deleting or moving files, no internet.
  - A workflow never triggers itself, and chains stop after 3 levels.
  - Templates start switched off.
- 9 templates covering the checklist examples (7.4). Duplicate, "Als Vorlage" (own
  templates), delete.
- `storage/events.py` (the stores announce new/finished items), `core/workflows.py`
  (pure rules), `automation/actions.py`, `automation/runner.py`.
- Fixed while testing: at first the loop guard also blocked legitimate chains
  ("Projektfortschritt" → status fertig → "Fertige Projekte archivieren").
- 9 new tests.

### Phase 13: File Manager (P3)
- **Dateien** feature:
  - Places (personal folders, drives) and folder browsing with breadcrumbs, ↑ and
    "+ Ordner". Search below the current folder (with subfolders) by name.
  - Double-click opens a folder or the file with its Windows program. Details show an
    image/text preview and the metadata.
  - The **collection** (`files` table, migration 7) stores the path and your info about a
    file, never the file itself. It can be a favourite, get tags, a note, and a project
    (shown on the project page and in the Knowledge Map).
  - "In Notiz verlinken" adds a link entry plus a clickable Markdown link to the note.
    "Kopie" exports a copy.
  - Views: Alle / Favoriten / Zuletzt geöffnet / per category. Storage use per category,
    and "Doppelte suchen" (size + SHA-256). Drop files from Explorer to add them.
- NodusOS never deletes or moves your files (no delete button on purpose).
- Fixed before commit: the details buttons passed Qt's `checked` flag into
  `export_copy(folder)`.
- 4 new tests.

### Phase 12: System Monitor page (P3)
- **System** feature (pulse icon). Clicking the System card on Home opens it too.
  - CPU (model from the registry, clock, utilisation), GPU (nvidia-smi: load, VRAM,
    temperature), RAM (used/free) and network (▾/▴, connection), each with a 2-minute graph.
  - Every CPU core as a bar, all drives (free/total) with read/write speed, uptime and
    system info.
  - All programs grouped like Task Manager, searchable, sorted by CPU (click a column to re-sort).
  - The interval can be 1/2/5 s. "Bericht exportieren" saves a plain-text system report.
- It reuses the shell's monitors (no second sampler). They now run while Home **or**
  the System page is visible, and pause everywhere else.
- `system/details.py` (psutil + standard library, no new dependency).
  `processes.scan()` also returns the full grouped list.
- Not built on purpose: ping, packet loss and latency. They would send packets to the
  internet, and NodusOS so far makes no internet requests. This needs your OK.
- 4 new tests.

### Phase 11: Knowledge Map (P2)
- The **Graph** is now the Knowledge Map. Notes and projects are shown by default;
  tasks, appointments, lists, Inbox items and video ideas can be switched on. Each type
  has its own colour, and the checkboxes double as the legend.
- Edges: every stored link, "belongs to project" (notes, tasks, appointments),
  appointment → task, list → task/project made from an entry, Inbox item → what it became.
- **Filter by project:** the project plus everything that belongs or links to it.
  Clicking any node opens it in its module (ideas open the YouTube-Pipeline).
- `core/graph.build_map()` and `by_project()`. The choices are saved in `graph_prefs`.
- **Bug fixed:** nodes added later sometimes started on exactly the same spot as an
  earlier node (the same random draw). They then stuck together and were flung to the
  edge, which zoomed the whole graph far out. Each node now gets its own start position,
  and overlapping nodes are pushed apart in opposite directions. Lone nodes are also
  pulled toward the middle more strongly.
- 5 new tests.

### Phase 10: Focus Mode (P2)
- **Fokus** feature (target icon). To start, pick a project (or none), a timer
  (25/50/90 min or none), "Ablenkungsfrei" (the rail only shows Home, Fokus and
  Mitteilungen) and a break reminder.
- While a session runs: a large timer, the project's open tasks (tick them off right
  there), its notes, deadlines and linked items. Home shows a "Fokus 12:34" chip.
- "Beenden" stores the session and returns to the page you were on before.
- When the timer ends: a "Fokus-Zeit vorbei – Pause?" notification (once).
- Statistics: today, this week, time per project, recent sessions.
- Migration 6 (`focus_sessions`), `core/focus.py`, `storage/focus_store.py`. 5 new tests.

### Phase 9: Daily Briefing (P2)
- **Briefing** feature (sun icon, first after Home): the date, a one-line summary
  ("Heute: 1 Termin, 3 Aufgaben (1 überfällig) …") and the sections Termine, Aufgaben,
  Deadlines (7 days), active projects, Inbox, unread notifications, recent activity,
  System (CPU/RAM/disk, measured) and YouTube-Pipeline (counts; channel stats only
  once YouTube is connected, never invented).
- Every row opens its item, and "Öffnen" opens the module. "Aktualisieren" reloads.
- "Anpassen": sections on/off, only selected projects, "Beim ersten Start des Tages
  zeigen" (off by default) (`briefing_prefs`).
- `core/briefing.py` (pure). 4 new tests.

### Phase 8: notifications (P2)
- **Mitteilungen** feature: all reminders and alerts. Filters Ungelesen/Alle and by
  category. "Alle gelesen", "Gelesene ausblenden". A click marks the row read and opens the item.
- `core/reminders.py` (pure) decides what is due:
  - appointment reminders (at start − minutes, all day at 08:00, at most 12 h late)
  - tasks due today or overdue (once per day)
  - project deadlines within 3 days or overdue
  - low disk space (< 10 GB)
- The **Notifier** checks once a minute. It stores new notifications only once (dedupe
  key, also across restarts), so the calendar reminders now really pop up.
- A **glass toast** in the bottom right opens the item on click. Home shows "n neu"
  next to the clock. An optional Windows pop-up uses Qt's QSystemTrayIcon (no new
  dependency, off by default).
- Settings: which categories, toast on/off, desktop pop-ups (`notification_prefs`).
- Migration 5 (`notifications`). 5 new tests.

### Phase 7: Calendar (P2)
- **Kalender** feature with Monat / Woche / Tag views, ◀ Heute ▶ and the calendar week.
- Appointments: title, date, all day or a time range, repetition (daily, weekly,
  monthly with the end of month handled, yearly) until a date, a reminder time, a
  project and a note. Create one by double-clicking a day or with "+ Termin". Click to
  edit or delete.
- Task due dates and project deadlines show up automatically (no copies). Clicking
  one opens the task or project. "Erledigte Aufgaben" also shows done tasks.
- **Drag & drop:** drag an appointment or a task onto another day to move it.
- Home "Heute" also lists today's appointments. Appointments are searchable in the command bar.
- Migration 4 (`events`), `core/calendar.py` (pure rules), `storage/event_store.py`.
- 6 new tests.

### Phase 6: Universal Inbox (P2)
- **Inbox** feature (first rail icon after Home). Type or paste, then Enter, and it's
  saved. Links, file paths, ideas ("Idee: …" / "!…") and text are recognised
  automatically; "+ Datei" picks a file.
- **Strg+I** from anywhere opens the Inbox with the cursor in the capture field.
- Filters Offen/Erledigt/Archiv, category, period (Heute/7/30 Tage) and search.
  Right-click: edit (kind, content, description, category, tags), open the link/file, mark
  done, pin, archive or delete. "Erledigte archivieren" archives in one go.
- Turn an item into a **Notiz, Aufgabe, Projekt or Video-Idee** (YouTube-Pipeline). The
  original content and its source go with it, and the item remembers what it became.
  Items can be linked to a project.
- Home: an **Inbox card** (open items); its "+" captures without leaving Home.
  Command bar: inbox items are searchable, plus "In die Inbox: „…“".
- Migration 3 (`inbox_items`); `inbox` is a new item type for tags and links.
- 5 new tests.

### Phase 5: notes graph (P1)
- **Graph** feature: notes and projects as nodes. Edges are [[links]], manual links and
  "belongs to project". Several links between the same two notes draw a thicker line.
  Nodes with more connections are bigger.
- Zoom (wheel, + / −, "fit"), pan (drag the background) and drag nodes. Hover lights up
  a node's neighbours, click opens the note or project, and search highlights matches
  (Enter centres the first one).
- Global and Lokal view (1 or 2 steps around a note; "Graph" button in Notizen).
  Folder and tag filters, show projects, hide isolated nodes. The choices are saved
  (`graph_prefs`).
- `core/graph.py`: a pure model plus a force layout whose repulsion uses a grid, so a few
  hundred nodes stay fast. The view runs it in 12 ms slices per frame (animated, and no
  freezing) and stops while the page is hidden.
- 6 new tests; 124 tests in total.

### Phase 4: global search + Home information (P1)
- The **command bar is now the global search**. It finds projects, tasks, notes (also
  inside the text), lists, workspaces and features, grouped by category. No second search
  was built.
- Quick-create from the command bar: "Neue Aufgabe / Notiz / Projekt: „…“". New tasks
  are due today.
- An empty command bar shows the recently run commands (deleted items drop out).
- **Home** has three new cards: **Heute** (overdue + today's tasks), **Projekte** (active,
  with progress and deadline) and **Notizen** (pinned first, then newest). Clicking a row
  opens the item. "+" creates a task, project or note right from Home.
- Fixed while testing: quick-create kept the lowercased text ("musik" instead of "Musik").
- The greeting UI tests now wait for the animation instead of fixed times.
- 7 new tests; 118 tests in total.

### Phase 3: Notes (P1)
- **Notizen** feature: a folder tree with subfolders, search, the filters
  Alle/Angeheftet/Favoriten/Archiv, a tag filter and sorting. Notes can be created,
  renamed, duplicated, moved, pinned, made favourites, archived/restored and deleted (asks first).
- Markdown editor with a live preview (Schreiben / Geteilt / Vorschau), using Qt's own
  Markdown support, so no new dependency. Headings, bold/italic, checklists, code, tables
  and local images all work.
- `[[Wikilinks]]` become clickable. Clicking a link to a missing note creates it.
  Panels: Verlinkt von (backlinks), Links in dieser Notiz, Verknüpft (project + linked
  tasks/projects).
- Autosave 0.6 s after typing, and on leaving a note or the page. Import/export `.md`.
  Shortcuts Ctrl+N/S/E/F.
- Notes are tied to projects (the project workspace lists them, and "+ Notiz" creates one there).
- The greeting Ctrl+K test now waits for the animation instead of a fixed 400 ms (it was
  flaky once more pages slowed down the window start).
- 6 new tests; 111 tests in total.

### Phase 2: Projects, Tasks, Lists (P1)
- **Projekte** feature (rail 📁): cards with status, deadline and progress, plus the
  filters Aktiv/Alle/Archiv. "+ Neues Projekt", edit, archive/restore, and delete
  (asks first; tasks and notes stay).
- **Project workspace:** the project's tasks with quick add, its notes, linked items,
  activity and progress.
- **Aufgaben** upgraded: views (Alle, Heute, Überfällig, Erledigt, Nach Priorität,
  Pro Projekt), search, sorting, an edit dialog (description, priority, start/due date,
  project, tags), Duplizieren, and reopening done tasks.
- **Listen** feature: custom lists (pin, reorder, rename, delete). Items have priority,
  date and description, and can be turned into a task or a project.
- Cross-module navigation: `AppShell.open_item(type, id)` opens any project, task or
  list in its feature.
- `tools/screenshots.py` takes screenshots with a temporary demo database
  (`docs/checklist-run/`).
- 6 new UI tests; 105 tests in total.

### Phase 1: data architecture (P0)
- Schema versions + numbered migrations (`storage/migrations.py`). Each migration runs
  in a transaction, and the database is backed up automatically before it migrates.
- Migration 2 extends the `tasks` table in place (description, priority, start/due
  date, project, completed_at, archived) and adds projects, lists + items, notes + folders,
  tags, generic links and an activity log.
- New stores: project, list, note, tag, link and activity; `task_store` extended
  (old calls still work).
- New pure helpers: `core/dates.py`, `core/wikilinks.py`.
- 14 new tests (`tests/test_data_architecture.py`); 99 tests in total.

### Phase 0: audit
- Added `docs/MASTER_CHECKLIST.md` (the developer's checklist V1, copied unchanged) and
  `docs/CHECKLIST_STATUS.md`, which gives every one of its 1323 items a status and evidence.
  The status file is generated by `tools/checklist_status.py`.
- Added `docs/CHANGELOG.md`, `docs/BUGS.md` and `docs/TECH_DEBT.md`.
- No code changes.

## 0.1.0 (2026-11-29)

- Liquid Glass design across the app (`2999aca`)
- Home: Wi-Fi and network status (`e0f671d`)

## 2026-11-28

- YouTube-Pipeline as a standalone feature, plus the feature registry (`1080aa3`)
- Startup greeting and motivation system (`9ea0254`)
- Home: Concept F "Workspaces" as the start screen; Studio as a second view (`53ded89`, docs `e9fcc40`)
- System: top processes in a background thread, GPU temperature (`5e1be6b`)
- Core: launching items and command-bar matching, pure and tested (`4c39118`)
- Storage: workspaces and workspace items, seeded once with 4 empty defaults (`1aabc1d`)
- Theme: white accent (Concept F) for the whole app (`bb3e1d7`)
- Dashboard UI: Studio Deck with live PC tiles, pipeline, quick start, tasks (`5fe7c3c`, docs `f96bd4d`)
- Storage: content pipeline, tasks and launchers tables (`d95db5d`)
- System monitor: CPU/RAM/disk via psutil, GPU via nvidia-smi (`403d329`)
- Theme: welcome screen retuned to black/grey (`5205a78`), design idea images (`f900277`)
- Docs: refocus on creator + PC dashboard (`7c7657c`)
- Onboarding questions and local profile storage (`c7e1f30`)
- Aurora Glass welcome screen (`dd1552c`)
- Phase 1 foundation: package layout, venv, tests (`66ee9d9`)
- Initial commit: original `Main.py` (`2ee2edf`)
