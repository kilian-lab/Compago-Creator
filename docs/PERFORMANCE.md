# Performance – Lasttest (full)

_Erzeugt mit `tools/load_report.py full` auf dem Entwickler-PC, temporäre Datenbank. Zeiten hängen von der Auslastung des PCs ab._

## Datenmenge

| Was | Anzahl |
|---|---:|
| projects | 150 |
| tasks | 2000 |
| notes | 500 |
| inbox | 300 |
| events | 300 |
| lists | 40 |
| goals | 40 |
| contacts | 150 |
| records | 300 |
| datasets | 8 |
| dataset_rows | 8000 |
| time_entries | 800 |
| files | 150 |
| links | 2162 |
| Knoten in der Wissenskarte (alle Typen) | 1200 |
| Verbindungen in der Wissenskarte | 3149 |

## Zeiten

| Schritt | Sekunden |
|---|---:|
| Testdaten anlegen (Datenbank füllen) | 86.98 |
| Hauptfenster bauen | 0.34 |
| Fenster zeigen + Home füllen | 0.92 |
| Seite öffnen: Briefing | 0.16 |
| Seite öffnen: Fokus | 0.02 |
| Seite öffnen: Zeit | 0.10 |
| Seite öffnen: Inbox | 0.40 |
| Seite öffnen: Projekte | 1.16 |
| Seite öffnen: Ziele | 0.08 |
| Seite öffnen: Aufgaben | 1.15 |
| Seite öffnen: Kalender | 0.13 |
| Seite öffnen: Notizen | 0.11 |
| Seite öffnen: Graph | 0.35 |
| Seite öffnen: Dateien | 0.13 |
| Seite öffnen: Daten | 0.14 |
| Seite öffnen: Kontakte | 0.06 |
| Seite öffnen: Recherche | 0.06 |
| Seite öffnen: Entscheidungen | 0.05 |
| Seite öffnen: Listen | 0.06 |
| Seite öffnen: Workflows | 0.05 |
| Seite öffnen: Mitteilungen | 0.12 |
| Seite öffnen: System | 0.78 |
| Seite öffnen: YouTube-Pipeline | 0.03 |
| Seite öffnen: Darstellung | 0.03 |
| Seite öffnen: Schnellstart | 0.02 |
| Home erneut (Karten neu laden) | 0.82 |
| Globale Suche „Last“ | 0.05 |
| Globale Suche „Notiz 4“ | 0.06 |
| Globale Suche „Projekt 1“ | 0.03 |
| Globale Suche „Ziel“ | 0.04 |
| Notiz-Graph (Notizen + Projekte) fertig layouten | 1.69 |
| Wissenskarte mit ALLEN Typen bauen | 0.24 |
| Wissenskarte fertig layouten | 7.45 |
| Wissenskarte zeichnen (ein Bild) | 0.08 |
| Briefing neu laden | 0.04 |
| Mitteilungen prüfen (Erinnerungen) | 0.37 |
| Aufgaben: Ansicht „Überfällig“ | 0.10 |
| Aufgaben: Suche | 0.03 |
| Notizen: Suche | 0.01 |
| Kalender: Monat | 0.03 |
| Duplikate in der Datei-Sammlung | 0.15 |

## Vorher / Nachher (gleiche Datenmenge)

| Schritt | Vorher | Nachher | Was geändert wurde |
|---|---:|---:|---|
| Seite öffnen: Aufgaben (2000 Aufgaben) | 74.8 s | 1.2 s | 150 Zeilen auf einmal + „Weitere anzeigen“ |
| Wissenskarte mit allen Typen fertig layouten | 86 s | 7.5 s | höchstens 1200 bestverbundene Knoten, weniger Layout-Schritte |
| Mitteilungen prüfen (Erinnerungen) | 5.2 s | 0.37 s | ab 4 überfälligen Aufgaben eine Sammel-Mitteilung |
| Seite öffnen: Briefing (erste Seite) | 9 s | 0.16 s | Folge der schnelleren Erinnerungen |

## Ruckeln (Phase 26, `tools/lag_report.py`, 1920×1080, kleine Testdaten)

Ein Stocken ist eine Pause von mehr als 33 ms. Nachher = zwei Läufe.

| Was | Vorher | Nachher |
|---|---:|---:|
| Home ohne Eingabe: Anteil der Zeit eingefroren | 41,4 % | 1,4–1,5 % |
| Home ohne Eingabe: längstes Stocken | 767 ms | 36–37 ms |
| Home ohne Eingabe: CPU (ein Kern = 100 %) | 64,5 % | 17 % |
| Aufgaben öffnen | 443 ms | 112 ms |
| System öffnen | 612 ms | 130–186 ms |
| Graph öffnen: Anteil der Zeit eingefroren | 86 % | 14–19 % |
| Graph öffnen: längstes Stocken | 73 ms | 143–156 ms |
| Zurück zu Home: längstes Stocken | 642 ms | 78–79 ms |
| Dateien öffnen | 75 ms | 127–128 ms |

Das Bild für die Einblendung kostet beim Öffnen einer Seite etwas Zeit; einige Seiten (Graph,
Dateien) brauchen deshalb für den ersten Moment länger als vorher.

Nachtrag Phase 27: Drei weitere Läufe auf Home lagen bei 1,0 / 2,8 / 4,3 % (längstes Stocken 41–109 ms),
je nachdem, was der PC nebenbei tut. Seitenwechsel: rund 16 ms pro Bild, schlechtestes 24 ms.
