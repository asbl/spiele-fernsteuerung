# Spiele-Fernsteuerung

Eigenständiger Dienst für die Live-Spiele mit dem Classroom-Remote-Plugin `lernspiele`
(Protokoll `classroom.plugin/1`) und dem weiterhin unterstützten Legacy-Broker.

Das Repository enthält den vollständigen Laufzeitbaum unter `mathematik/klasse-05/`:

- `spiele-fernsteuerung/`: Server, Plugin-API, Quiz und Pad, Tests und Deployment
- `potenzen/besondere-zahlen-spiele/`: die fünf vom Server ausgelieferten HTML-Spiele und ihre Doku

Die Pfade entsprechen bewusst dem bisherigen Unterrichtsbaum. Dadurch bleiben Server-Allowlist,
`erzeugen.py`, Docker-COPY, Compose-Kontext und Deployment-Skripte ohne Pfadumbau lauffähig.

## Tests

```sh
python3 -m pytest \
  mathematik/klasse-05/spiele-fernsteuerung/test_gipfel.py \
  mathematik/klasse-05/spiele-fernsteuerung/test_plugin.py \
  mathematik/klasse-05/spiele-fernsteuerung/tests.py
```

## Container

```sh
docker compose -f mathematik/klasse-05/spiele-fernsteuerung/deploy/compose.yml up --build
```

Vor dem produktiven Deployment `mathematik/klasse-05/spiele-fernsteuerung/deploy/env.example`
prüfen und die Secrets ausschließlich über die vorgesehene, nicht versionierte `.env`
beziehungsweise `*_FILE` bereitstellen.

Das zugehörige In-Process-Classroom-Plugin liegt im Repository `classroom-live-spiele`.

## Lizenz

Der Dienstcode steht unter der MIT-Lizenz in [`LICENSE`](LICENSE). Ausgenommen sind die Kopien aus
`classroom_core` und `classroom_frontend` (Apache-2.0), siehe `spiele-fernsteuerung/gipfel.md`.
