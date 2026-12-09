# Prüfbericht: Sprüche-Datenbank

Datei: `compago/data/compago_quotes_multilingual.json` (Stand 04.12.2026, Phase 42). Noch **nicht** in Compago eingebunden; Freigabe durch den Entwickler steht aus.

## Inhalt

- **Datensätze:** 150 (IDs `Q001`–`Q150`), insgesamt 1.050 Sprachfassungen
- **Sprachen:** DE, EN, ES, FR, IT, PT, TR
- **Typ:** alle 150 `original` (selbst formuliert, keine Zitate, keine Autoren)
- **Länge (Deutsch):** 37 bis 113 Zeichen, im Schnitt 73
- **Anrede:** du (DE), you (EN), tú (ES), tu (FR), tu (IT), você (PT), sen (TR); Englisch in US-Schreibweise

## Kategorien

| Kategorie | Anzahl |
|---|---|
| calm | 13 |
| psychology | 13 |
| reflection | 13 |
| relationships | 13 |
| philosophy | 13 |
| resilience | 13 |
| motivation | 12 |
| knowledge | 12 |
| creativity | 12 |
| humor | 12 |
| sadness | 12 |
| hope | 12 |

## Programmatische Prüfungen (ausgeführt mit Python `json`, `difflib`)

Die Datei wurde nach dem Schreiben erneut von der Festplatte gelesen und geprüft.

| Prüfung | Ergebnis |
|---|---|
| JSON lässt sich parsen (UTF-8) | bestanden |
| Genau 150 Einträge, `count` = 150 | bestanden |
| IDs genau Q001–Q150, lückenlos, ohne Duplikate | bestanden |
| Jeder Eintrag hat alle 7 Sprachschlüssel in fester Reihenfolge | bestanden |
| Kein leerer oder nur aus Leerzeichen bestehender Text | bestanden |
| Nur erlaubte Kategorien | bestanden |
| Keine identischen Sprüche innerhalb einer Sprache | bestanden (alle 7 Sprachen) |
| Keine Ausrufezeichen, keine Emojis | bestanden |
| Ähnlichkeitssuche innerhalb DE und EN (Zeichenähnlichkeit > 0,6 oder Wortüberschneidung > 35 %) | 0 Treffer nach Überarbeitung |
| Ähnlichkeitssuche in ES, FR, IT, PT, TR (Zeichenähnlichkeit > 0,6) | 0 Treffer nach Überarbeitung |
| Abgleich mit den 42 älteren deutschen Sprüchen in `greetings.json` | 2 Treffer, beide nur gleicher Satzbau („Man kann nicht …“, „Man muss nicht …“), inhaltlich verschieden – belassen |

## Überarbeitungen während der Prüfung

- Zwei Sprüche teilten die Schablone „… nicht nur …, sondern auch …“ (Krisen / Narben) → Narben-Spruch neu formuliert.
- Die Konstruktion „nicht X, sondern Y“ kam neunmal vor → drei Sprüche umformuliert (jetzt sechs Vorkommen; das ist im Deutschen eine normale Satzform).
- Drei Sprüche begannen mit „Was du …“ → einer umgestellt.
- Französisch: zwei Sätze mit gleicher Bauweise „… ressemble souvent à …“ → einer geändert.
- Türkisch: eine Wortstellung korrigiert (Spruch über Vermeiden und Suchen).
- Englisch auf US-Schreibweise vereinheitlicht (gray, practice).

## Inhaltliche Prüfung (von Hand, nicht programmatisch)

- Beim Schreiben wurden bekannte Zitate, die oft falsch zugeschrieben werden, bewusst vermieden oder eigenständig formuliert (z. B. kein „Hoffnung ist nicht die Überzeugung …“, kein „Wir überschätzen, was wir an einem Tag schaffen …“).
- Jede Übersetzung wurde beim Schreiben sinngemäß statt wörtlich gebildet; Wortspiele sind sinngemäß übertragen (z. B. DE „noch nicht“ → TR „henüz yapamıyorum“).
- Keine medizinischen Versprechen in den Kategorien calm und sadness.

## Offene Punkte

- Die Übersetzungen stammen von mir (Claude), nicht von Muttersprachlern. Eine Durchsicht durch Muttersprachler (vor allem Türkisch und Portugiesisch) wäre vor einer Veröffentlichung sinnvoll.
- Portugiesisch ist brasilianisch gefärbt (você, celular).
- Die Bedeutungsgleichheit über alle sieben Sprachen ist von Hand geprüft, nicht automatisch messbar.
- Einbindung in Compago (Begrüßung, Sprachwahl) folgt erst nach Freigabe.
