# Spiele zu den besonderen Zahlen — Hinweise

Turnier-Idee (mehrere Gruppen, mehrere Spiele nacheinander, Punktewertung):
siehe [klassenspiel-plan.md](klassenspiel-plan.md).

Fünf fertige Bausteine zur Forscherstunde [Besondere Zahlen](../besondere-zahlen-forscherstunde/hinweise.md).
Gedacht für die letzte Stunde vor den Ferien (Freitag, 18. Dezember 2026): kein neues Thema,
Aufbau auf Bekanntem, geringe Vorbereitung.

## Start

Alle fünf Bausteine sind eigenständige HTML-Dateien — lokal genügt ein Doppelklick ohne
Internet oder Installation. Online laufen sie über die Lehrer-Konsole am Beamer:

| Spiel | Datei | Einsatz |
|---|---|---|
| Zahlen-Bingo | `bingo.html` | Ganze Klasse am Beamer, ca. 10 min |
| Wer bin ich? | `wer-bin-ich.html` | Alle Gruppen raten, Hinweise per Klick einblenden, ca. 15 min |
| Sortier-Spiel | `sortierspiel.html` | Am Beamer, Antwort per Handy/Controller, ca. 10 min |
| MatheMemory | `mathe-memory.html` | Am Beamer, Karten per Handy/Controller, ca. 10 min |
| Turnier-Anzeige | `turnier-scoreboard.html` | Punkte und Rang live am Beamer (siehe `klassenspiel-plan.md`) |

### Fernsteuerung ohne Tablets (Handy + Bluetooth-Controller)

Online öffnen Lehrkraft und SuS gemeinsam
`https://classroom.it-teaching.de/classroom/spiele`. Die Lehrkraft meldet sich oben an, wählt
erneut **Live-Spiele**, stellt Spiel und 1–32 Gruppen ein und erzeugt die Räume. Pro Gruppe
zeigt sie einen QR-Code oder direkten Link; die SuS geben dann nur ein **Pseudonym** ein und
das Spiel wird für diese Gruppe am Beamer geöffnet.
Ein Bluetooth-Controller am Beamer-PC wird über die Gamepad-API erkannt (A/B/X/Y, Steuerkreuz,
Start). **Pads dürfen nur die vorgesehenen Aktionen** (Bingo-Buzzer, Körbe, Memory-Karten;
Scoreboard ist für Pads read-only); die Serverseite setzt diese Whitelist durch.

Ohne erreichbaren Server bleiben die HTML-Dateien lokal per Doppelklick spielbar. Für den
lokalen Server mit Hotspot, alternative Backend-Anbindung, Tastenbelegung, Sicherheit,
Deployment und Rollback gilt die Zentralanleitung:
[../../spiele-fernsteuerung/hinweise.md](../../spiele-fernsteuerung/hinweise.md).

## Kategorie „Spiel“ & Classroom

Alle Dateien dieser Einheit tragen den Tag **`Spiel`** — in `ab_bingo.qmd` und in
`einheit.yaml` sowie als Kommentar in den HTML-Dateien
(`<!-- tags: [mathematik, klasse-05, potenzen, Spiel, 26/27] -->`). Über den Filter `Spiel`
lassen sich alle Spiele in der Einheitenansicht finden.

Für Classroom im Kurs das Thema **„Spiele“** anlegen und dort den öffentlichen Link
`https://classroom.it-teaching.de/classroom/spiele` bereitstellen. Den jeweils angezeigten
vier- oder sechsstelligen Code nennt die Lehrkraft erst nach der Raumvorbereitung.
Die fünf HTML-Dateien können zusätzlich als Offline-Variante angehängt werden. Das Bingo-Blatt als PDF
unter „Arbeitsblätter“ anhängen:
`build/pdf/unterricht/mathematik/klasse-05/potenzen/besondere-zahlen-spiele/ab_bingo.pdf`.

## Einstellbar: welche Zahlenfamilien abgefragt werden

Am Startbildschirm jedes Spiels per Häkchen wählbar (Voreinstellung: **Zweierpotenzen und
Quadratzahlen an, Dreieck- und Rechteckzahlen aus**, weil in der Klasse noch nicht behandelt —
aktivieren, sobald sie dran waren):

- `bingo.html`: nur Hinweiskarten zu den ausgewählten Familien; eine Karte mit zwei Familien
  (z. B. „Quadrat- und Dreieckzahl“) nur, wenn beide ausgewählt sind. Auswählbar: Zweierpotenz,
  Quadratzahl, Dreieckzahl, Rechteckzahl, Andere Zahlen (Primzahlen).
- `wer-bin-ich.html`: nur Runden zu den ausgewählten Familien (gleiche Regel für kombinierte Runden).
- `sortierspiel.html`: nur die ausgewählten Körbe erscheinen; Zahlen, die nur zu einer nicht
  ausgewählten Familie gehören, kommen nicht vor (bzw. gelten als „Andere Zahl“, wenn aktiv).
  Auswählbar: Zweierpotenz, Quadratzahl, Dreieckzahl, Rechteckzahl, Andere Zahl.
- `mathe-memory.html`: 8 Paare (Zahl ↔ Darstellung: Potenzschreibweise, Produkt oder Summe) aus
  den ausgewählten Familien, Zahlen von 2 bis 100.

Dazu nur noch das Bingo-Blatt drucken: `ab_bingo.qmd` bauen
(`inv build --source unterricht/mathematik/klasse-05/potenzen/besondere-zahlen-spiele/ab_bingo.qmd`),
PDF liegt unter `build/pdf/unterricht/mathematik/klasse-05/potenzen/besondere-zahlen-spiele/ab_bingo.pdf`.

## Vorbereitung

- `ab_bingo.qmd` einmal pro Kind bzw. Gruppe drucken (zwei 3×3-Felder für zwei Runden auf einer Seite).
- `/classroom/spiele` vor der Stunde einmal mit Lehrkraft-Login und Schüler-Codeformular
  durchklicken; online müssen Hub und alle fünf Spiele „Fernsteuerung aktiv“ melden. Lokal
  stattdessen die HTML-Dateien einmal durchklicken.

## 1 Zahlen-Bingo (`bingo.html`)

Ablauf: Jedes Kind trägt neun verschiedene Zahlen von 1 bis 100 in das Feld ein (Tipp auf dem
Blatt: Zahlen aus verschiedenen Familien wählen). Du zeigst am Beamer eine Hinweiskarte nach der
anderen (Button „Nächste" oder Taste →). Wer eine passende Zahl im Feld hat, streicht sie an. Wer
drei in einer Reihe hat (waagerecht, senkrecht, diagonal), ruft „Bingo!". Pro Karte lässt sich
die Lösung einblenden (Taste L) — die Kinder begründen mit Rechnung. Zweite Runde mit dem zweiten
Feld auf dem Blatt.

Bedienung: „Neu mischen" (Taste M) mischt die Karten neu — praktisch für die zweite Runde;
„Familien ändern" bringt zurück zur Auswahl; die aktiven Familien werden im Spiel angezeigt.

Hinweiskarten und Lösungen (in `bingo.html` pro Karte per Button oder Taste L einblendbar):

| Karte | Hinweis (Reihenfolge wie in `bingo.html`) | Lösung (Zahlen im Feld) |
|---|---|---|
| 1 | Die 3. Dreieckzahl | 6 |
| 2 | Quadratzahl, kleiner als 10 | 1, 4, 9 |
| 3 | Die Rechteckzahl 5 · 6 | 30 |
| 4 | Quadratzahl zwischen 30 und 50 | 36 und 49 |
| 5 | Zweierpotenz, größer als 8 und kleiner als 100 | 16, 32, 64 |
| 6 | Quadratzahl mit Quersumme 9 | 9, 36, 81 |
| 7 | Zugleich Quadrat- und Dreieckzahl, größer als 10 | 36 |
| 8 | Die Zweierpotenz 2⁶ | 64 |
| 9 | Dreieckzahl, größer als 40 | 45, 55, 66, 78, 91 |
| 10 | Primzahl zwischen 10 und 20 (gehört zu keiner der vier Familien) | 11, 13, 17, 19 |
| 11 | Zweierpotenz und zugleich Quadratzahl | 1, 4, 16, 64 |
| 12 | Rechteckzahl (Produkt zweier aufeinanderfolgender Zahlen), kleiner als 20 | 2, 6, 12 |

Karten, deren Familien nicht ausgewählt sind, werden übersprungen (s. oben). Bei der
Voreinstellung (nur Zweierpotenzen + Quadratzahlen + Andere) bleiben die Karten 2, 4, 5, 6, 8, 10, 11.

Beobachtung: Ob eine Zahl passt, sollen die Kinder selbst mit einer Rechnung begründen
(z. B. 6 = 1+2+3). Beispiele allein begründen noch keine Regel — das wurde in der Forscherstunde erarbeitet.

## 2 Wer bin ich? (`wer-bin-ich.html`)

**21 geprüfte Rätsel** (statt früher 4). Pro Runde werden die drei Hinweise einzeln per Klick
eingeblendet (Tasten 1–3), dann die Auflösung (Taste A); nach jedem Hinweis zeigt die App,
wie viele Kandidaten (1–100) noch übrig sind. Die Paare raten nach jedem Hinweis; wer nach
Hinweis 1 löst, bekommt 3 Punkte, nach Hinweis 2 noch 2 Punkte, nach Hinweis 3 noch 1 Punkt
(Punkte-Buttons in der App — pro Runde nur einmal wertbar, danach gesperrt).
„Familien ändern“ bringt zurück zur Auswahl; die aktiven Familien werden im Spiel angezeigt.

Jedes Rätsel verengt den Lösungsraum schrittweise auf **genau eine** Zahl — die
Kandidatenlisten (`auswahl` je Hinweis) stehen in der Datei und werden von
`../../spiele-fernsteuerung/tests.py` auf Eindeutigkeit geprüft. Bei der Voreinstellung
(Zweierpotenzen + Quadratzahlen) sind alle 21 Rätsel spielbar; die Hinweise nennen die
Rechnung zur Lösung erst in der Auflösung.

## 3 Sortier-Spiel (`sortierspiel.html`)

Läuft offline im Browser (Doppelklick) oder online per Klick, Taste 1–4 bzw. Handy-Pad.
Eine Zahl kommt oben herein, ein Klick/eine Pad-Eingabe auf einen Korb sortiert sie:
Zweierpotenz, Quadratzahl, Dreieckzahl oder Andere Zahl. Eine Zahl darf zu mehreren Familien
gehören — jeder passende Korb zählt (z. B. ist 36 Quadrat- und Dreieckzahl; die 1 zählt als
Zweierpotenz 2⁰, Quadratzahl 1² und Dreieckzahl). Drei Level: 1–30, 1–60, 1–100, mit mehr Tempo
und 3 Leben. Punkte pro richtiger Zahl, Streak-Bonus ab 3 Treffern in Folge.

Einsatz: Am Beamer für die ganze Klasse oder in Kleingruppen; eine Person tippt bzw. steuert
per Handy, die Gruppe berät. Anzeige im Spiel: Level, Fortschritt, Punkte, aktuelle Serie
(Streak) und Leben; am Ende die Trefferquote in Prozent. Die Datei ist bewusst ohne externe
Abhängigkeiten, damit sie auch offline überall läuft.

## 4 MatheMemory (`mathe-memory.html`)

Memory mit 8 Paaren (16 Karten): eine Karte zeigt die Zahl, die andere ihre Darstellung —
Zweierpotenz als Potenzschreibweise (2⁶), Quadratzahl als k², Dreieckzahl als 1+2+…+k,
Rechteckzahl als k·(k+1), Andere als „keine Familie“. Die Familien sind am Start wählbar
(s. oben). Züge werden gezählt, nicht gefundene Karten drehen sich nach kurzer Zeit wieder um.
Am Beamer kann die Klasse mitraten; online deckt die jeweilige Gruppe die Karten per Handy
oder Controller auf, lokal funktioniert dasselbe per Maus/Tastatur.
