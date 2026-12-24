# Klassenplan: „Das verschwundene Licht“ + Fernsteuer-Spiele (45 Min, Klasse 5)

Kein Tablet nötig: Beamer mit Lehrer-Konsole, Handys der SuS als Steuerung ohne App und
optional ein Bluetooth-Controller. Themen: Grundrechenarten, Potenzen, Rechengesetze.
Online läuft der gemeinsame Dienst unter https://classroom.it-teaching.de/spiele/;
die lokale Alternative steht in [hinweise.md](hinweise.md).

## 1 Vorbereitung (vor der Stunde)

- [ ] Unter `https://classroom.it-teaching.de/classroom/spiele` zuerst **Lehrkraft-Login**,
      danach erneut **Live-Spiele** öffnen. Spiel und Modus wählen: gemeinsamer Klassenraum oder
      1–32 getrennte Gruppenräume mit eigenen Codes und QR-Codes.
- [ ] Pro Gruppe den QR-Code oder direkten Link teilen. Die SuS geben nur ein **Pseudonym** statt
      eines echten Namens ein; bei manueller Eingabe den vollständigen Raum (`…-g01`, `…-g02`)
      und den jeweils angezeigten vier- oder sechsstelligen Code verwenden.
- [ ] Das ausgewählte Spiel für die Gruppe am Beamer öffnen. Bei Gruppen müssen Lehrer- und
      Pad-Links denselben `raum=`-Parameter haben.
- [ ] Optional: Bluetooth-Controller am Beamer-PC pairen und im Spiel eine Taste drücken.
- [ ] Bei Änderungen vorher `python3 tests.py` (59 Tests) und nach einem Deployment
      `python3 deploy/verify_online.py` ausführen.

## 2 Ablauf 45 Minuten

| Zeit | Phase | Ablauf |
|---|---|---|
| 5 min | Orga | SuS öffnen `/classroom/spiele`, wählen Code, Raum und Spiel und vergeben ein Pseudonym; die Konsole zeigt verbundene Geräte. Regeln: Wege werden gemeinsam abgestimmt, falsche Lösung = Umweg (zweite Aufgabe), niemand scheidet aus. |
| 25 min | Abenteuer „Das verschwundene Licht“ | Quiz über den erzeugten Classroom-Lehrer-Link am Beamer öffnen: Klasse stimmt per Handy über den Weg ab (Brücke/Wald), Balken live; Lehrkraft bestätigt mit Enter. Pro Station eine Aufgabe unter Countdown (oder ohne Zeitdruck). Richtig → Schlüssel + Geschichte geht weiter; falsch → Umweg mit zweiter Aufgabe. Nach beiden Wegen: Zahlenschloss (Rechengesetze) → Finale mit Schlüsseln und Rangliste. |
| 10 min | Fernsteuer-Spiel nach Wahl | z. B. Zahlen-Bingo über den erzeugten Classroom-Lehrer-Link am Beamer, SuS melden „BINGO!“ per Handy; oder Sortierspiel: Beamer zeigt die Zahl, Handys tippen auf den Korb; oder Wer-bin-ich mit „Ich weiß es!“-Meldung (21 geprüfte Rätsel). |
| 5 min | Abschluss | Endstand Quiz (Schlüssel + Rangliste) + ggf. Turnier-Scoreboard über den Classroom-Lehrer-Link: Gruppennamen eintragen, Punkte per Tastatur/Controller, „Endstand“ sperrt die Eingabe. Sieger nennen. |

## 3 Varianten

- **Gruppenmodus:** eigener Raum und sechsstelliger Code pro Gruppe; Zustände bleiben getrennt.
  Die Lehrer-Konsole zeigt die reservierten Räume in der Geräteübersicht.
- **Nur ein Gerät (Kandidat):** optional **Beamer als Kandidat mitspielen** im Classroom aktivieren.
  Die Klasse berät, der Kandidat drückt unter Zeitdruck (Gamepad A/B/X/Y = Optionen A–D); die
  vorzeitige Lösung bleibt trotzdem verborgen.
- **Ohne Zeitdruck:** „Zeitdruck“ in der Konsole/Quiz-Lobby deaktivieren — volle 100 Punkte,
  kein Countdown; Tipp kostet dann 50 Punkte.
- **Ohne Server/Internet:** alle fünf Einzelspiele bleiben per Doppelklick lokal lauffähig;
  das Quiz und die Handy-Steuerung brauchen einen erreichbaren Server.

## 4 Aufräumen

Online den gemeinsamen Server **nicht** selbst stoppen. Inaktive Räume einschließlich Namen,
Punkten und Verlauf löschen sich nach zwei Stunden automatisch; ein Neustart des Dienstes
setzt den flüchtigen Spielzustand ebenfalls zurück. Lokal `server.py` mit Strg+C beenden und
gespeicherte Code-/Server-Angaben im Browser optional löschen (localStorage-Schlüssel
`fern-server`, `fern-code`, `fern-name` sowie die kontextabhängigen Schlüssel mit Präfix
`fern-pid-v2:`).
