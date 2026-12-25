# Gemeinsam zum Gipfel

Klassenspiel zu den veröffentlichten Kopfübungen. Die Klasse steigt gemeinsam auf einen Berg, jede Aufgabe ist eine Etappe.

## Ablauf

1. Im Classroom **Live-Spiele** öffnen, „Gemeinsam zum Gipfel (Kopfübung)“ und die Kopfübung wählen, Spiel am Beamer öffnen.
2. Am Beamer einstellen: mit Handys oder Mini-Whiteboards, alle gemeinsam oder 2 bis 4 Teams, Zahl der Aufgaben.
3. **Rechnen:** Alle tippen ihr Ergebnis selbst ein. Die Lehrkraft gibt das Tempo vor, es läuft keine Uhr.
4. **Antworten zeigen:** Der Beamer zeigt die häufigsten Antworten ohne Namen und ohne zu verraten, welche stimmt.
5. **Mit dem Nachbarn besprechen:** hervorgehoben, wenn 30 bis 70 % richtig liegen. Danach antworten alle noch einmal.
   Wer nichts ändert, bleibt bei der ersten Antwort.
6. **Auflösen:** Lösung und Erklärung auf Beamer und Handy.
7. **Rückblick:** die zwei schwersten Aufgaben.

**Whiteboards:** Alle halten ihr Ergebnis hoch, die Lehrkraft trägt ein, wie viele stimmen.

## Höhenmeter

100 % richtig bringt 100 m. Die Verbesserung nach dem Gespräch zählt dazu: erst 50 %, dann 75 % ergibt 50 m und 25 m.
Der Gipfel liegt bei 60 m je Aufgabe. Übersprungene und nicht mehr gespielte Aufgaben machen ihn niedriger. Teams werden nach
Anteil gewertet, ein kleines Team ist also nicht im Nachteil. Niemand scheidet aus, es gibt keine Einzelrangliste.

## Technik

- `gipfel.py` enthält die Regeln, `server.py` die Adressen, `gipfel.html` den Beamer, `gipfel-pad.html` das Handy.
- Classroom schickt die gezogenen Aufgaben mit Lösungen beim Start von Server zu Server: `optionen.kopfuebung` beim
  Plugin-Start oder `kopfuebung` bei `/api/raum/reservieren`. Format: `spielaufgaben` in `classroom_core/kompetenztest.py`.
- Lösungen gehen erst beim Auflösen an Beamer und Handys. Freier Text erscheint nie auf dem Beamer.
- Namen und Antworten stehen nur im Arbeitsspeicher und verfallen mit dem Raum.

**Unveränderte Kopien** (Apache-2.0, Andreas Siebel), nach Änderungen dort hier ersetzen:

| Datei | Quelle |
|---|---|
| `antwortvergleich.py` | `classroom_core/src/classroom_core/` |
| `antwortfaelle.json` | `classroom_core/tests/` |
| `classroom-test.js`, `classroom-test.css` | `classroom_frontend/src/classroom_frontend/static/` |
