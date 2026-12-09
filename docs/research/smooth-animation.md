# Flüssige Animationen – was die YouTube-Tutorials lehren

Angesehen am 30.11.2026 auf Wunsch des Entwicklers, **bevor** weiter animiert wurde. Ausgewertet habe ich
die Transkripte (das Gesprochene); die bewegten Bilder selbst kann ich nicht sehen. Alles hier ist
in eigenen Worten zusammengefasst. Keine Videos heruntergeladen.

Ehrlich dazu: Die erste Fassung der Animationen (Phase 26) entstand vor dem Ansehen. Die Tabelle
unten zeigt, was daran nach den Tutorials geändert wurde.

## Die Videos

| Video | Gelesen | Wichtigste Lehre |
|---|---|---|
| [9 principles of UI animation](https://www.youtube.com/watch?v=lOaTtmGE-X8) | ganz | Dauer nach Größe: Schalter ~70 ms, Aufklappen ~150, Zustandswechsel ~250, höchstens ~300. Hereinkommen schnell und lang ausbremsen. Reihenfolge lenkt den Blick. Übertreiben nur bei besonderen Momenten |
| [Material Motion 3/7: Duration and Easing](https://www.youtube.com/watch?v=IOW0be3w0JQ) | ganz | Weiter Weg = mehr Zeit, kurzer Weg = weniger. Am Desktop kürzer und dezenter als am Handy (etwa 150 statt 300 ms). Kurven unsymmetrisch. Verlassen geht schneller als Kommen |
| [Your UI Feels Cheap. 1 Line of CSS Fixes It](https://www.youtube.com/watch?v=BRrjTPRR2V8) | ganz | Die Kurve zählt mehr als das Tempo. Kommen: ease-out, Gehen: ease-in. Nur verschieben und überblenden, nie das Layout animieren. Kurz halten: man klickt öfter, als man zuschaut |
| [Motion Design with CSS: Easing and Timing](https://www.youtube.com/watch?v=PKOkW6AbjU0) | ganz | Gleichmäßiges Tempo wirkt wie ein Roboter. Teile leicht versetzt starten lassen, das gibt Tiefe |
| [SECRETS of smooth UI Animation](https://www.youtube.com/watch?v=SOBn7p3rMdc) | Mittelteil und Schluss | Versetzte Teile wirken weich – auf dem Rückweg ebenso; verschiedene Kurven für verschiedene Ebenen |
| [QPropertyAnimation (PyQt5)](https://www.youtube.com/watch?v=ylp43aXcQDg) | ganz | Handwerk in Qt: Dauer, Start- und Endwert einer Eigenschaft |
| [Smooth Animations in Python](https://www.youtube.com/watch?v=6vHHlLcUPCM) | erste Hälfte | Fortschritt 0–1 aus der verstrichenen Zeit (monotone Uhr), nicht aus der Zahl der Bilder |

„Designing Fluid Interfaces“ (gttSJA-kDmQ) bot kein Transkript an und ist deshalb **nicht** eingeflossen.

## Regeln für Compago

1. **Kommen** = steil beginnen, lang ausgleiten (Kurve 0.16, 1, 0.3, 1). **Gehen** = ease-in und kürzer.
2. **Dauer:** Zeigen/Drücken 70–110 ms · kleine Dinge 150 · Seiten ~200 · Daten (Diagramme, Ringe) bis 500.
3. **Weg bestimmt die Zeit:** weiter = etwas länger, aber nie über 300 ms.
4. **Versetzt:** erst Überschrift, dann die Karten nacheinander (je ~30 ms).
5. **Überschwingen** nur ganz klein und nur an zwei Stellen: Markierung und Symbole der Leiste.
6. **Nie das Layout animieren**, nur Bilder verschieben und überblenden.
7. **Unterbrechbar:** Eine neue Bewegung beginnt dort, wo die alte gerade ist.
8. **Abschaltbar:** „Weniger Bewegung“ schaltet alles aus.

## Phase 26 → Phase 27

| Was | Phase 26 | Nach den Tutorials | Regel |
|---|---|---|---|
| Seitenwechsel | alles gleichzeitig, OutCubic, 220 ms | Überschrift, dann Karten versetzt; steile Kurve | 1, 4 |
| Markierung in der Leiste | immer 260 ms | 150–300 ms je nach Weg, winziges Überschwingen | 3, 5 |
| Karte unter der Maus | 160 / 240 ms | 110 / 140 ms | 2 |
| Symbole der Leiste | 140 / 180 ms | 90 / 110 ms, winziges Überschwingen | 2, 5 |
| Karte drücken | nichts | gibt in 70 ms nach | 2 |
| Balken im Diagramm | wachsen gleichzeitig | nacheinander | 4 |
| CPU/GPU/RAM-Ringe | 650 ms | 500 ms | 2 |
| Mitteilung | rein 320, raus 260 ms | rein 280, raus 180 ms | 1 |

## Phase 33: Magnetic Button und Live Motion (02.12.2026)

Wieder nur die Transkripte gelesen, in eigenen Worten zusammengefasst, nichts heruntergeladen.

| Video | Gelesen | Wichtigste Lehre |
|---|---|---|
| [MAGNETIC BUTTON HOVER – Webflow Tutorial](https://www.youtube.com/watch?v=lQMadNmdxYA) | ganz | Der Knopf folgt der Maus, solange sie über ihm ist, und federt beim Verlassen mit einem kleinen Nachschwingen zurück. Die Schrift wandert **weniger weit** als der Knopf (Tiefe). Ohne Glättung ruckelt es: die Position der Maus nachziehen, nicht springen. Beim Darüberfahren füllt sich der Knopf von unten mit Farbe (~300 ms) |
| [11 Mikroanimationen, die Ihre Oberfläche aufwerten](https://www.youtube.com/watch?v=ld1zhQMXxXU) | ganz | Knopf wird beim Klicken etwas kleiner. Schimmernder Rand: ein Verlauf läuft langsam um die Kante (mit Möglichkeit zum Abschalten). Federkurven (steif, gedämpft) wirken hochwertiger als feste Kurven. Tooltips erst nach ~1 s. Mitteilungen mit kleinen Lade- und Erfolgsanimationen |

„How to Create Interactive Spotlight Effect in Figma“ (GR7ggSj4fKA) hat nur Musik, „The Secret Behind Weirdly Addictive Apps“ (Du2lkZ_cux8) bot kein Transkript an – beide sind **nicht** eingeflossen.

### Zusätzliche Regeln
9. **Magnetisch** nur in einem begrenzten Feld um den Knopf, am Desktop kleiner Ausschlag (≤ 10 px), Inhalt halb so weit (Tiefe). Nachziehen mit Glättung, Zurückfedern mit Feder (leichtes Nachschwingen).
10. **Dauerbewegung** (Schimmer, Atmen, Licht) langsam (≥ 4 s pro Runde), nur auf Bildschirmen ohne Arbeit darauf (Start/Sperre), steht still, wenn das Fenster verdeckt, minimiert oder „Weniger Bewegung“ an ist.
