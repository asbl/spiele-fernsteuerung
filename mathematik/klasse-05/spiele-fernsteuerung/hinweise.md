# Spiele-Fernsteuerung + Abenteuer-Quiz — Hinweise (Klasse 5, Version 4)

Zentrale Steuerung für die Klassenspiele: **Handys steuern ohne App** über eine Browser-Seite,
**Bluetooth-Controller am Beamer-PC** über die Gamepad-API. Online läuft der Dienst unter
**https://classroom.it-teaching.de/spiele/** und wird über Classroom vorbereitet. Lokal bleibt der
Betrieb ohne Internet und ohne Classroom möglich. Die fünf Einzelspiele sind weiterhin allein per
Doppelklick lauffähig, wenn kein Server erreichbar ist. Hub, Pad und Abenteuer-Quiz benötigen für
den vollen Funktionsumfang einen Server.

## Online über Classroom starten

Der gemeinsame Einstieg ist **https://classroom.it-teaching.de/classroom/spiele**. Ein Aufruf von
`/spiele/` ohne Code leitet dorthin um. Beitrittscodes und Admin-Token stehen nicht in dieser
Dokumentation und werden nicht öffentlich in den Katalog geschrieben.

**Lehrkraft:**

1. Oben **Lehrkraft-Login** wählen und anmelden; danach erneut **Live-Spiele** öffnen.
2. Spiel und Raummodus wählen:
   - **Gemeinsamer Klassenraum:** alle Teilnehmer und ein Beamer verwenden denselben Basisraum.
     Der Raum erhält einen sechsstelligen Code; der bisherige vierstellige Code bleibt hier als
     Legacy-Code gültig. Ein direkter Link zur Turnier-Anzeige wird angeboten.
   - **Getrennte Gruppenräume:** **1–32 Gruppen** wählen. Der Basisname wird um `-g01`, `-g02`
     usw. ergänzt. Jede Gruppe erhält einen eigenen Raum, eigenen sechsstelligen Code, eigenen
     QR-Code und einen separaten Spielstand. Für eine Teilnahme jedes Schülers die Gruppenzahl
     entsprechend der Klassenstärke wählen.
3. Pro Gruppe den QR-Code projizieren oder den direkten Beitrittslink teilen. Das ausgewählte
   Spiel für die jeweilige Gruppe am Beamer öffnen.
4. Für ein anderes Spiel oder andere Schüler zurück zu **Live-Spiele** gehen und erneut reservieren.
   Dieselbe Lehrkraft erhält bei denselben noch aktiven Raumnamen dieselben Codes. Ein bereits
   von einer anderen Owner-ID reservierter Raum wird nicht überschrieben.

**SuS:** Den QR-Code der eigenen Gruppe scannen oder deren direkten Link öffnen. Spiel, Code und
Raum sind dann vorausgefüllt; nur noch ein **Pseudonym** statt des echten Namens eingeben. Ohne
QR-Code `/classroom/spiele` öffnen und Spiel, Code sowie vollständigen Raumnamen manuell eingeben.
Eine App-Installation ist nicht nötig. Pseudonyme müssen pro Raum und Spiel eindeutig sein;
derselbe Name darf in einer anderen Gruppe oder bei einem anderen Spiel verwendet werden. Ein
Tippfehler im Pseudonym kann mit derselben Spieler-ID korrigiert werden, solange der neue Name
frei ist. Die Spieler-ID wird pro Server, Raum, Spiel und Pseudonym lokal gespeichert.

Der Classroom-Server nutzt die vorhandene Lehrkraft-Session und holt die Admin-Session serverseitig
ab. Der Browser erhält ein **Secure-, HttpOnly-Cookie mit `Path=/spiele`**. Das Admin-Token erscheint
weder im HTML noch in Links; nach dem Cookie-Austausch wird es online nicht mehr zusätzlich in
API-Headern mitgeschickt. Schülerlinks enthalten weder Admin-Token noch Owner-ID. Lehrkraft-Links
enthalten eine pseudonyme Owner-ID, aber keinen Klarnamen.

**Raumzugriff:** Schüler können nur von einer Lehrkraft reservierte Räume betreten. Sie können
niemals durch Raten eines Raumnamens einen neuen Raum anlegen oder ein Raumlimit verbrauchen.
Getrennte Gruppenräume akzeptieren ihren sechsstelligen Code; der globale vierstellige Code gilt
dort nicht. Nur ausdrücklich gemeinsame Legacy-Räume akzeptieren zusätzlich den Altcode.
Lehrerzugriffe sind online mit `FERN_REQUIRE_OWNER=1` an die Owner-ID gebunden. Pro Owner sind
standardmäßig 48 aktive Räume, insgesamt 128 Räume möglich. Inaktive Räume werden nach **2 Stunden**
vollständig gelöscht; ein Neustart löscht den flüchtigen Spielzustand ebenfalls.

Die Zugangsdaten liegen lokal und auf dem Server nur in Dateien mit Modus `0600`:
`~/.config/spiele-fern/classroom.env`,
`/home/containers/projects/spiele-fern/src/klasse-05/spiele-fernsteuerung/deploy/.env` und
`/home/containers/projects/online-material/.env`.

## Lokal starten (ohne Internet und ohne Classroom)

1. Im Ordner `spiele-fernsteuerung` den Befehl `python3 server.py` ausführen. Die Konsole druckt
   einen vierstelligen Beitrittscode und fertige Adressen zum Kopieren.
2. Für Handys einen Hotspot auf dem Beamer-PC aktivieren oder ein Schul-WLAN mit erlaubtem
   Client-zu-Client-Verkehr verwenden.
3. Die Lehrer-Konsole unter `http://<PC-IP>:8000/?code=XXXX#admin=...` am Beamer öffnen; SuS
   verwenden die ausgegebene Pad-Adresse.

Im lokalen Standardmodus ist `FERN_REQUIRE_OWNER` aus. Der Startraum `klasse` wird automatisch als
Legacy-Raum reserviert. Eine authentifizierte Lehrkraft darf weitere lokale Räume über Hub, Quiz
oder Spielstart initialisieren; **Schüler dürfen das weiterhin nicht**. Diese Kompatibilitätsregel
ist online mit `FERN_REQUIRE_OWNER=1` vollständig deaktiviert. Lokale Altlinks mit `?admin=` bleiben
nur als Kompatibilitätsfall möglich; online ist Query-Admin ausdrücklich deaktiviert.

## Dateien in diesem Ordner

| Datei | Zweck |
|---|---|
| `server.py` | Fernsteuer-Server v4, nur Python-Standardbibliothek |
| `index.html` | Lehrer-Konsole: Code, Themen/Stufen/Zeitdruck/Raum, Verbindungstest, Geräteübersicht und Spiel-Links |
| `quiz.html` | „Das verschwundene Licht“ — CYOA am Beamer mit Countdown, Weg-Abstimmung, Schlüsseln und Rangliste |
| `pad.html` | Handy-Steuerung für alle Spiele, ohne App |
| `fragen.json` | Quizfragen und Abenteuer-Graph; wird nicht öffentlich ausgeliefert |
| `fern-client.js` | gemeinsame Backend-, Admin-, SSE-, pid- und Controller-Logik |
| `erzeugen.py` | injiziert `fern-client.js` in Hub, Quiz, Pad und alle fünf Spiele |
| `gipfel.py`, `gipfel.html`, `gipfel-pad.html` | Klassenspiel „Gemeinsam zum Gipfel“, siehe [gipfel.md](gipfel.md) |
| `tests.py` | **59 automatisierte Tests** — `python3 tests.py` |
| `deploy/` | reproduzierbares Container-/nginx-Deployment und externe Online-Prüfung |

Die Spiele unter [../potenzen/besondere-zahlen-spiele/](../potenzen/besondere-zahlen-spiele/hinweise.md)
(`bingo`, `wer-bin-ich`, `sortierspiel`, `memory`, `scoreboard`) verwenden denselben Client.
Nach Änderungen an `fern-client.js` immer `python3 erzeugen.py` ausführen.

## Sicherheit und Rollen (serverseitig durchgesetzt)

- **Getrennte Rollen:** Der Schülercode allein erzeugt niemals Admin-Rechte. Admin-Token werden
  niemals in HTML injiziert. Spiel-HTML mit Lösungen, `/g/`-, `/f/`-Links, Bildschirm-Rolle und
  Steuerungs-APIs verlangen eine gültige Admin-Session.
- **Admin-Session:** Der Broker setzt nach dem Lehrkraft-Login ein Secure-HttpOnly-Cookie. Lokale
  Direktlinks tauschen `#admin=...` per POST in dasselbe Cookie. `FERN_ALLOW_QUERY_ADMIN=0`
  deaktiviert Admin-Parameter in der Query. Online nutzt auch SSE das Cookie.
- **Backend-Allowlist:** Online sind nur Same-Origin-Backends zulässig. `?server=` und gespeicherte
  Adressen werden validiert und per `/api/ping` geprüft, nicht ungeprüft übernommen. Nur `file://`
  darf zusätzliche private HTTP-Backends verwenden.
- **Code-Rate-Limit:** Nach 10 falschen Code-Eingaben pro Client-IP folgt eine 60-sekündige Sperre
  mit HTTP 429. Online bewertet der Server die von nginx übermittelte IP nur, weil
  `FERN_TRUST_PROXY=1` ausdrücklich gesetzt ist.
- **Registrierte Clients:** Der Server vergibt zufällige 128-Bit-pids. Antworten und Tasten von
  unbekannten, reaktivierten oder fremden pids werden abgelehnt; Spielerlisten enthalten keine
  pids. Kurze Verbindungsunterbrechungen aktive Quizspieler überstehen, ohne dass eine fremde pid
  deren Identität übernehmen kann.
- **Pad-Whitelist:** Erlaubt sind nur Antwort, Abstimmung, Tipp sowie die spielspezifischen
  Aktionen aus der Tabelle unten. Lehrkraft-Aktionen und beliebige andere Tasten erhalten 403.
- **Exakte Datei-Allowlist:** Nur Hub, Quiz, Pad, Client und die fünf vorgesehenen Spieldateien
  sind auslieferbar. Servercode, `fragen.json`, Bytecode, Markdown/YAML und andere Unterrichtsdateien
  sind gesperrt.
- **Ressourcenlimits:** Body-, Raum-, Owner-, Spieler-, Client- und SSE-Queue-Größen sind begrenzt.
  Raumnamen, Owner-IDs und Header-Werte werden validiert; CORS ist online auf die Classroom-Origin
  eingeschränkt. Die Limits stehen in `deploy/env.example`.
- **Raum-TTL:** Pro `?raum=` bestehen getrennte Zustände. Nach zwei Stunden Inaktivität werden
  Raum, Namen, Punkte und Verlauf gelöscht; gleichzeitig werden inaktive Clients und SSE-Queues
  aufgeräumt.

## Backend-Auflösung — überall gleich

1. `?server=` in der URL, nach Allowlist-Prüfung und Ping,
2. eigene Origin inklusive konfiguriertem Basispfad wie `/spiele` per `/api/ping`,
3. gespeicherte Server-Adresse aus `localStorage`, ebenfalls nach Allowlist-Prüfung und Ping.

Ohne erreichbaren Server bleiben die fünf Spiele lokal spielbar; der Bluetooth-Controller wird
unabhängig von der Serververbindung initialisiert. Ein anderes Backend muss dieselben Routen
bedienen (`/api/ping`, `/api/raum/reservieren`, `/api/quiz/*`, `/api/fern/*`,
`/api/admin/session`, SSE mit unbenannten `data:`-Events) und dieselben Rollen- und
Authentifizierungsregeln einhalten. Die API-Version ist **4**.

## Handy-Steuerung (Pad)

Online: `https://classroom.it-teaching.de/spiele/pad?spiel=<name>&code=XXXXXX&raum=...`.
Lokal: `http://<PC-IP>:8000/pad?spiel=<name>&code=XXXX&raum=...`.
`<name>` ist `quiz`, `bingo`, `wer-bin-ich`, `sortierspiel`, `memory` oder `scoreboard`.
Pseudonym und Code werden lokal im Browser gespeichert. Der Zoom ist auf dem Handy nicht gesperrt.

| Spiel | Pad darf |
|---|---|
| quiz | A–D antworten, bei Weg-Entscheidungen abstimmen, Tipp anfordern (50 statt 100 Punkte) |
| bingo | „BINGO!“ melden; Blättern und Lösung bleiben Lehrkraft/Controller vorbehalten |
| wer-bin-ich | „Ich weiß es!“ melden |
| sortierspiel | auf freigegebene Körbe tippen, solange die vorige Zahl nicht ausgewertet wird |
| memory | Karten aufdecken; verdeckte Inhalte werden nicht übertragen |
| scoreboard | nur Anzeige; Punkte gibt die Lehrkraft ein |

## Bluetooth-Controller am Beamer-PC

Pairen über die Bluetooth-Einstellungen des Betriebssystems; im Spiel einmal eine Taste drücken,
damit die Gamepad-API aktiviert wird. Belegung überall gleich: **A/B/X/Y → a/b/c/d**,
**Steuerkreuz → Richtung**, **Start → weiter**, **Select → zurück**.
Pro Spiel: bingo `→/←` blättern, `a` Lösung, `b` BINGO · wer-bin-ich `a/b/c` Hinweise, `d`
Auflösung, `weiter` nächste Runde · sortierspiel `a–d` = Körbe 1–4, `Start` = 5. Korb ·
memory Steuerkreuz = Cursor, `a` deckt auf · scoreboard `hoch/runter` Gruppe wählen,
`a/b` +/−, `weiter` nächstes Spiel · quiz `a–d` Antwort, `weiter` weiter/bestätigen.

## Das Abenteuer „Das verschwundene Licht“ (CYOA)

Graph in `fragen.json` (`geschichte`): Burg → Wahl der Klasse (Brücke = Grundrechenarten /
Wald = Potenzen) → Burgtor (restliche Wege oder direkt Zahlenschloss = Rechengesetze) → Finale.

- **Abstimmung:** jedes Pad stimmt über den nächsten Weg ab; Balken live am Beamer. Die Lehrkraft
  bestätigt die Mehrheit (Enter) oder wählt direkt (Klick/Taste).
- **Umweg statt Ausscheiden:** wird eine Station nicht gelöst, folgt eine zweite Aufgabe am
  selben Ort, danach geht es weiter.
- **Gemeinsamer Fortschritt:** drei Schlüssel (Brücke, Wald, Schloss); zusätzlich persönliche
  Punkte und Rangliste unter Pseudonymen.
- **Wertung:** 100 Punkte richtig, Zeitbonus max. +20 (abschaltbar), mit Tipp nur 50.
  Schwierigkeitsstufen 1–3 sind filterbar.
- **Tippfreigabe:** Ein Tipp wird erst nach ausdrücklicher Hilfe-Anforderung und nur für diese
  Spieler-ID übertragen. Die Bildschirmrolle erhält Tipps und Lösungen; Pads sehen die richtige
  Option erst im Feedback.
- **Beamer-Rolle:** Der reine Beamer zählt nicht als Spieler, nicht im Nenner und nicht in der
  Rangliste und darf nicht antworten. Optional kann im Classroom ausdrücklich der Kandidatenmodus
  aktiviert werden; dann darf der Beamer mitspielen, sieht aber weiterhin keine vorzeitige Lösung.
- **Fragenvorrat:** 24 handgeschriebene Fragen plus Generatoren in `server.py` für neue Varianten.

## Turnier-Anzeige

Gruppenzahl und Namen sind frei einstellbar; Plus/Minus haben gruppen- und spielspezifische
ARIA-Namen. **Endstand** sperrt Plus, Minus, Reset und Undo. Ein erneutes Starten oder Zurücksetzen
hebt die Sperre auf und synchronisiert auch den Buttontext. Die fachliche Grenze von 32 Gruppen ist
in Broker, Scoreboard und dieser Doku bewusst synchron gehalten.

## Deployment und Rollback

Voraussetzungen für das vorhandene Setup: SSH-Alias `migration-new` mit BatchMode und `sudo -n`,
rootless Docker über `om-as-containers`. Secrets werden weder ausgegeben noch ins Repo kopiert.

```bash
python3 unterricht/mathematik/klasse-05/spiele-fernsteuerung/deploy/deploy_online.py --nginx
python3 unterricht/mathematik/klasse-05/spiele-fernsteuerung/deploy/verify_online.py
```

Das Deployment überträgt nur die Laufzeitdateien, legt fehlende Secrets mit Modus `0600` an und
aktualisiert nicht geheime Vorgaben idempotent. Dazu gehören `FERN_MAX_RAUME=128`,
`FERN_MAX_RAUME_PRO_OWNER=48` und `FERN_REQUIRE_OWNER=1`. Es baut den gehärteten Container und
bindet ihn ausschließlich an `127.0.0.1:18006`. nginx liefert `/spiele/` per HTTPS aus, strippt das
Prefix und puffert SSE nicht. Vor jeder nginx-Änderung entsteht eine Sicherungskopie; ihr Pfad wird
ausgegeben. Vor einem Container-Build wird das bisherige Image als
`spiele-fern:vorher-<Zeitstempel>` markiert. Schlägt die externe Prüfung nach dem nginx-Reload fehl,
stellt das Skript die nginx-Ausgangsdatei automatisch wieder her.

Für einen manuellen Rollback auf dem Server die ausgegebenen Zeitstempel einsetzen:

```bash
sudo cp /etc/nginx/sites-available/online-material-classroom.before-spiele-ZEITSTEMPEL \
        /etc/nginx/sites-available/online-material-classroom
sudo nginx -t && sudo systemctl reload nginx
sudo om-as-containers sh -c 'cd /home/containers/projects/spiele-fern/src/klasse-05/spiele-fernsteuerung/deploy && docker tag spiele-fern:vorher-ZEITSTEMPEL spiele-fern:local && docker compose -f compose.yml up -d'
```

Danach `verify_online.py` erneut ausführen. Die Online-Prüfung verwendet API v4, reserviert einen
eigenen Audit-Raum und testet Owner-Trennung, sechsstellige Schülercodes, Admin-Abwehr, Secure-Cookie,
CORS, Header-Injektion, Bytecode-Schutz, Tippfreigabe und einen vollständigen Lehrer-/Schüler-Ablauf,
ohne Secrets auszugeben.

## Tests

`python3 tests.py` — **59 Tests**: Quizfragen und Generatoren (je 500 Stichproben), eindeutige
Optionen und Rätsel, Bingo-/Memory-Lösungen, API-Sicherheit, Raumreservierung und Owner-Schutz,
lokaler Kompatibilitätsmodus, Rollen und Pad-Whitelist, Registrierung und pid-Schutz, eindeutige
Pseudonyme, Limits, Raum-TTL, Themen-Filter, SSE, Tippfreigabe, Beamer-/Kandidatenrollen,
kompletter Abenteuer-Durchlauf sowie Client-, Zoom-, ARIA- und Endstand-Regressionen.
Die Classroom-Broker-Tests prüfen zusätzlich Modi, QR/Links und einen echten `create_app`-Ablauf
mit Lehrkraft-Login und Gruppen-POST. `verify_online.py` prüft die veröffentlichte Instanz.
Browser-Smoke-Tests decken Hub, Quiz, Pad und alle fünf Spiele sowie mehrere Schüler am selben
Browserprofil, Reconnect, getrennte Gruppen/Spiele und variable Scoreboard-Zeilen ab.

## Fehlersuche

- **„Ungültiger Code“:** Den aktuell angezeigten QR-Code oder Link der eigenen Gruppe verwenden.
  Bei getrennten Gruppen gilt nicht der vierstellige Legacy-Code. Nach einem Server-Neustart müssen
  die Räume über Classroom neu reserviert werden.
- **Pad findet die Seite nicht:** online `/classroom/spiele` verwenden; lokal Hotspot, PC-IP,
  Port `8000` und Code prüfen.
- **„Admin-Anmeldung erforderlich“:** im Classroom anmelden, **Live-Spiele** erneut öffnen und den
  Raum reservieren. SuS erhalten absichtlich keine Lehrer-Rechte.
- **„Raum ist nicht reserviert“:** Über Classroom denselben Basisnamen und Modus erneut reservieren;
  lokal die Lehrkraft-Konsole statt eines Schüler-Pads zum Initialisieren verwenden.
- **„Nicht erlaubt“ am Pad:** die Aktion ist Lehrkraft/Controller vorbehalten (Tabelle oben).
- **Controller reagiert nicht:** einmal eine Taste drücken und Seite neu laden; Tastatur und Maus
  funktionieren immer.
- **HTTP 429:** nach zehn Fehlversuchen 60 Sekunden warten; auch Raum- und Owner-Limits prüfen.
- **Nach Server-Neustart sind Räume leer:** Zustand liegt nur im Arbeitsspeicher. Online über
  Classroom neu reservieren; lokal bleibt der Startraum `klasse` automatisch nutzbar.
