# Klassenspiel „Besondere Zahlen“ — Plan mit Beamer + Handys

Vier Spiele plus Turnier-Anzeige: `bingo.html`, `wer-bin-ich.html`, `sortierspiel.html`,
`mathe-memory.html` und `turnier-scoreboard.html`. Ohne Tablets steuern die Gruppen per
Handy-Browser ohne App; optional übernimmt ein Bluetooth-Controller am Beamer-PC die Eingabe.

## 1 Grundidee

- **1–32 Gruppen oder Einzelteilnehmende** (bei 24–28 SuS beispielsweise 4 × 6–7 oder eine
  Zeile pro Kind). Namen bzw. Pseudonyme wählen die Gruppen selbst.
- **Punkte pro Spiel nach Platzierung** (bei n Teilnehmenden n/n−1/…/1, also bei 4 Gruppen
  4/3/2/1; Gleichstand teilt sich die Punkte). Eintragen in die Turnier-Anzeige am Beamer.
- **Gesamtsieger:** höchste Punktsumme nach allen Spielen. Tie-Break: bestes Einzelergebnis,
  dann Los.
- Online öffnen beide `/classroom/spiele`: Die Lehrkraft meldet sich an, wählt Spiel und
  Gruppenzahl und erzeugt pro Gruppe einen QR-Code und direkten Link; die SuS geben danach nur
  ein Pseudonym ein. Details und lokale Alternative:
  [../../spiele-fernsteuerung/hinweise.md](../../spiele-fernsteuerung/hinweise.md).

## 2 Gemeinsame und Gruppenrunden — wichtige Grenze

| Spiel | Modus mit einem Beamer | Wertung |
|---|---|---|
| Zahlen-Bingo | **alle Gruppen gleichzeitig**: jedes Team hat ein Bingo-Blatt und streicht mit, während die Lehrkraft Karten zeigt; Meldung per Pad | erstes Team mit drei in einer Reihe ruft „Bingo!“ und begründet eine Zahl mit Rechnung; zweites Feld als Tie-Break |
| Wer bin ich? | **alle Gruppen gleichzeitig** raten; Hinweise für alle am Beamer, Meldung per Pad | 3/2/1 Punkte nach Hinweis 1/2/3; Platz nach Punkten |
| Sortier-Spiel | **eine Gruppe nach der anderen** am gemeinsamen Beamer; die Gruppe sortiert per Pad, die anderen schauen zu | höchste Punktzahl in der Gruppenrunde |
| MatheMemory | **eine Gruppe nach der anderen** am gemeinsamen Beamer; Karten per Pad/Controller aufdecken | wenigste Züge; weniger ist besser |
| Turnier-Anzeige | Lehrkraft trägt Punkte ein; Pads sind read-only | Gesamt und Rang automatisch |

Sortierspiel und Memory besitzen **pro Raum einen gemeinsamen Spielzustand**. Faire gleichzeitige
Gruppenrunden benötigen deshalb getrennte `raum=`-Werte **und** getrennte Displays. Mit nur einem
Beamer sind die Gruppenrunden nacheinander die saubere Variante; ein gemeinsamer Raum für alle
würde sonst Eingaben und Punkte der Gruppen vermischen.

Vor den Runden in allen Spielen dieselbe Familien-Auswahl einstellen (Voreinstellung:
Zweierpotenzen + Quadratzahlen; siehe `hinweise.md`).

## 3 Zeitplan

### 45 Minuten: Klassenrunde + Kurzturnier

| Zeit | Phase |
|---|---|
| 5 min | Gruppen bilden, Pseudonyme, Regeln, `/classroom/spiele` öffnen, Familien-Auswahl prüfen |
| 8 min | Zahlen-Bingo für alle Gruppen |
| 2 min | Punkte eintragen |
| 8 min | Wer bin ich? für alle Gruppen |
| 2 min | Punkte eintragen |
| 15 min | Sortier-Spiel **oder** Memory als kurze Gruppenrunden nacheinander |
| 5 min | Endstand, Siegerehrung und Rückblick |

### 90 Minuten: vollständiges Turnier

Alle vier Spiele einplanen; Bingo und Wer bin ich? gemeinsam, Sortierspiel und Memory als
Gruppenrunden nacheinander. Pro Spiel etwa 15 min, dazwischen 3 min Wechsel/Punkte, dazu 10 min
Orga und Siegerehrung sowie Puffer für eine Revanche. Bei mehreren Displays können Sortier- und
Memory-Gruppen stattdessen in getrennten Räumen parallel spielen.

## 4 Turnier-Anzeige (`turnier-scoreboard.html`)

- Startbildschirm: Anzahl Gruppen oder Schüler (1–32) und Namen eingeben.
- Pro Spiel und Gruppe Punkte per −/+ eintragen (Platzierungspunkte).
- Gesamt und Rang werden automatisch berechnet, der Führende ist hervorgehoben.
- „Punkte zurücksetzen“ für eine Revanche, „Namen/Anzahl ändern“ zum Zurückgehen.

## 5 Material und Vorbereitung

- [ ] `/classroom/spiele` am Beamer öffnen, Lehrkraft-Login durchführen, Spiel und Gruppenzahl
      wählen und die Gruppen-QR-Codes bzw. direkten Links bereitstellen.
- [ ] Für jede Gruppe dasselbe Spiel und denselben vollständigen `raum=`-Parameter an Beamer
      und Pads verwenden; Pseudonyme statt echter Namen verwenden.
- [ ] Online prüfen, dass das gewählte Spiel „Fernsteuerung aktiv“ meldet; optional Controller
      pairen und eine Taste drücken.
- [ ] `ab_bingo.pdf`: ein Blatt pro Gruppe drucken (zwei Felder = zwei Runden).
- [ ] Scoreboard mit Gruppennamen vorbereiten; Stoppuhr für die Gruppenrunden bereithalten.
- [ ] Nur für Parallelrunden: zusätzliche Displays und unterschiedliche Räume einrichten.

## 6 Regeln

- Innerhalb der Gruppe leise beraten; Meldungen einstimmig.
- Bingo-Ruf zählt nur mit Rechen-Begründung einer gestrichenen Zahl.
- Bei Gruppenrunden an einem Beamer wartet die nächste Gruppe, bis die vorige Runde beendet ist.
- Fair Play: keine Absprachen zwischen Gruppen während einer laufenden Wertung.

## 7 Abschluss und Erweiterungen

- Endstand ablesen, Siegergruppe nennen und kurz zurückblicken: „Was war die spannendste Zahl?“
  (z. B. 36 = Quadrat- und Dreieckzahl).
- **Revanche:** Gleichstand → eine Schnellrunde Wer bin ich? (eine Runde, 3/2/1 Punkte).
- **Eigenes Spiel:** jede Gruppe erfindet eine Hinweiskarte/ein Rätsel fürs nächste Turnier.
- **Differenzierung:** Sortier-Level 1–3 und Familien-Auswahl an den Unterrichtsstand anpassen.
