#!/usr/bin/env python3
"""Deploy des privaten Live-Spiele-Dienstes auf classroom.it-teaching.de.

Aufruf aus dem Materialbaum:
  python3 unterricht/mathematik/klasse-05/spiele-fernsteuerung/deploy/deploy_online.py
  python3 .../deploy_online.py --nginx

Voraussetzungen: SSH-Alias migration-new mit BatchMode und sudo -n sowie rootless
Docker über om-as-containers. Secrets bleiben auf dem Server und lokal unter
~/.config/spiele-fern/ (oder FERN_LOCAL_SECRETS), niemals im Repo.
"""

import argparse
import io
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import time
import urllib.request

BASE = Path(__file__).resolve().parents[1]
WEBROOT = BASE.parent
DEPLOY = BASE / "deploy"
SSH = os.environ.get("FERN_SSH", "migration-new")
REMOTE = Path("/home/containers/projects/spiele-fern")
REMOTE_SRC = REMOTE / "src" / "klasse-05"
COMPOSE = REMOTE_SRC / "spiele-fernsteuerung" / "deploy" / "compose.yml"
REMOTE_ENV = COMPOSE.parent / ".env"
PUBLIC_URL = os.environ.get("FERN_PUBLIC_URL", "https://classroom.it-teaching.de/spiele").rstrip("/")
CLASSROOM_URL = os.environ.get("FERN_CLASSROOM_URL", "https://classroom.it-teaching.de/classroom/spiele")
ENV_VORGABEN = {
    "PORT": "8000",
    "FERN_BASE_PATH": "/spiele",
    "FERN_PLUGIN_BASE_URL": PUBLIC_URL,
    "FERN_PUBLIC_ENTRY": "/classroom/spiele",
    "FERN_TRUST_PROXY": "1",
    "FERN_COOKIE_SECURE": "1",
    "FERN_ALLOW_QUERY_ADMIN": "0",
    "FERN_ALLOWED_ORIGINS": "https://classroom.it-teaching.de",
    "FERN_MAX_BODY": "65536",
    "FERN_MAX_RAUME": "128",
    "FERN_MAX_RAUME_PRO_OWNER": "48",
    "FERN_REQUIRE_OWNER": "1",
    "FERN_MAX_SPIELER": "128",
    "FERN_MAX_CLIENTS": "256",
    "FERN_SSE_QUEUE_MAX": "128",
    "FERN_RAUM_TTL_S": "7200",
}
FILES = [
    "spiele-fernsteuerung/server.py", "spiele-fernsteuerung/plugin.py",
    "spiele-fernsteuerung/fragen.json",
    "spiele-fernsteuerung/index.html", "spiele-fernsteuerung/quiz.html",
    "spiele-fernsteuerung/pad.html", "spiele-fernsteuerung/fern-client.js",
    "spiele-fernsteuerung/gipfel.py", "spiele-fernsteuerung/antwortvergleich.py",
    "spiele-fernsteuerung/gipfel.html", "spiele-fernsteuerung/gipfel-pad.html", "spiele-fernsteuerung/gipfel.css",
    "spiele-fernsteuerung/classroom-test.js", "spiele-fernsteuerung/classroom-test.css",
    "spiele-fernsteuerung/deploy/Dockerfile", "spiele-fernsteuerung/deploy/compose.yml",
    "potenzen/besondere-zahlen-spiele/bingo.html",
    "potenzen/besondere-zahlen-spiele/wer-bin-ich.html",
    "potenzen/besondere-zahlen-spiele/sortierspiel.html",
    "potenzen/besondere-zahlen-spiele/mathe-memory.html",
    "potenzen/besondere-zahlen-spiele/turnier-scoreboard.html",
]


def ssh(command, daten=None, check=True):
    result = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", SSH, command],
                            input=daten, capture_output=True)
    if check and result.returncode:
        meldung = result.stderr.decode("utf-8", errors="replace")[-1200:]
        raise RuntimeError("SSH-Kommando fehlgeschlagen: " + meldung)
    return result


def remote_python(script, als_containers=False):
    prefix = "sudo -n -u containers python3 -" if als_containers else "sudo -n python3 -"
    return ssh(prefix, script.encode("utf-8"))


def kopiere_dateien():
    verzeichnisse = [REMOTE, REMOTE_SRC, REMOTE_SRC / "spiele-fernsteuerung" / "deploy",
                     REMOTE_SRC / "potenzen" / "besondere-zahlen-spiele"]
    for verzeichnis in verzeichnisse:
        ssh("sudo -n install -d -o containers -g containers -m 700 %s" % verzeichnis)
    puffer = io.BytesIO()
    with tarfile.open(fileobj=puffer, mode="w") as archiv:
        for rel in FILES:
            quelle = WEBROOT / rel
            info = archiv.gettarinfo(str(quelle), arcname=rel)
            info.uid = info.gid = 0
            info.uname = info.gname = "root"
            info.mode = 0o644
            with quelle.open("rb") as datei:
                archiv.addfile(info, datei)
    ssh("sudo -n tar -x -C %s" % REMOTE_SRC, puffer.getvalue())
    ssh("sudo -n chown -R containers:containers %s" % REMOTE)


def env_sicherstellen():
    if ssh("sudo -n test -f %s" % REMOTE_ENV, check=False).returncode:
        script = """from pathlib import Path
import secrets
p = Path(__PATH__)
werte = __DEFAULTS__
werte['FERN_CODE'] = '%04d' % secrets.randbelow(10000)
werte['FERN_ADMIN'] = secrets.token_hex(32)
p.write_text(''.join('%s=%s\\n' % (key, wert) for key, wert in werte.items()), encoding='utf-8')
p.chmod(0o600)
""".replace("__PATH__", repr(str(REMOTE_ENV))).replace("__DEFAULTS__", repr(ENV_VORGABEN))
        remote_python(script, als_containers=True)
    script = """from pathlib import Path
p = Path(__PATH__)
vorgaben = __DEFAULTS__
lines = p.read_text(encoding='utf-8').splitlines()
neu = []
gesehen = set()
for line in lines:
    key = line.split('=', 1)[0]
    if key in vorgaben:
        if key not in gesehen:
            neu.append(key + '=' + vorgaben[key])
            gesehen.add(key)
    else:
        neu.append(line)
for key, wert in vorgaben.items():
    if key not in gesehen:
        neu.append(key + '=' + wert)
p.write_text(chr(10).join(neu) + chr(10), encoding='utf-8')
p.chmod(0o600)
""".replace("__PATH__", repr(str(REMOTE_ENV))).replace("__DEFAULTS__", repr(ENV_VORGABEN))
    remote_python(script, als_containers=True)
    return ssh("sudo -n cat %s" % REMOTE_ENV).stdout.decode("utf-8")


def lokale_secrets(env_text):
    ziel = Path(os.environ.get("FERN_LOCAL_SECRETS", str(Path.home() / ".config" / "spiele-fern")))
    ziel.mkdir(mode=0o700, parents=True, exist_ok=True)
    dateien = {
        "classroom.env": env_text,
        "lehrkraft-url.txt": CLASSROOM_URL + "\n",
        "schueler-url.txt": CLASSROOM_URL + "\n",
    }
    for name, inhalt in dateien.items():
        pfad = ziel / name
        pfad.write_text(inhalt, encoding="utf-8")
        pfad.chmod(0o600)
    return ziel


def backend_deployen():
    stempel = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    ssh("sudo -n om-as-containers sh -c 'docker image inspect spiele-fern:local >/dev/null 2>&1 && "
        "docker tag spiele-fern:local spiele-fern:vorher-%s || true'" % stempel)
    compose = "cd %s && docker compose -f compose.yml" % COMPOSE.parent
    ssh("sudo -n om-as-containers sh -c '%s config -q'" % compose)
    ssh("sudo -n om-as-containers sh -c '%s up -d --build'" % compose)
    for _ in range(30):
        probe = ssh("python3 -c \"import urllib.request; urllib.request.urlopen("
                    "'http://127.0.0.1:18006/api/ping', timeout=2).read()\"", check=False)
        if probe.returncode == 0:
            return
        time.sleep(2)
    raise RuntimeError("Backend-Healthcheck nach 60 s fehlgeschlagen")


def nginx_aktualisieren():
    snippet = (DEPLOY / "nginx-spiele.conf").read_text(encoding="utf-8").strip()
    script = """from pathlib import Path
import subprocess
import time
site = Path('/etc/nginx/sites-available/online-material-classroom')
alt = site.read_text()
backup = site.with_name(site.name + '.before-spiele-' + time.strftime('%Y%m%dT%H%M%SZ'))
backup.write_text(alt)
block = __SNIPPET__
start, ende = '# BEGIN spiele-fern', '# END spiele-fern'
if start in alt:
    neu = alt.split(start, 1)[0] + block + alt.split(ende, 1)[1]
else:
    marker = ' location /api/ {'
    if marker not in alt:
        raise SystemExit('nginx-Einfügepunkt nicht gefunden; keine Änderung')
    neu = alt.replace(marker, block + '\\n' + marker, 1)
site.write_text(neu)
if subprocess.run(['nginx', '-t']).returncode:
    site.write_text(alt)
    subprocess.run(['nginx', '-t'])
    raise SystemExit('nginx -t fehlgeschlagen; Ausgangsdatei wiederhergestellt')
subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
time.sleep(1)
print(backup)
""".replace("__SNIPPET__", repr(snippet))
    return remote_python(script).stdout.decode("utf-8").strip().splitlines()[-1]


def nginx_zurueck(backup):
    script = """from pathlib import Path
import subprocess
site = Path('/etc/nginx/sites-available/online-material-classroom')
site.write_text(Path(__BACKUP__).read_text())
subprocess.run(['nginx', '-t'], check=True)
subprocess.run(['systemctl', 'reload', 'nginx'], check=True)
""".replace("__BACKUP__", repr(backup))
    remote_python(script)


def externe_pruefung():
    letzter_fehler = None
    for _ in range(10):
        try:
            with urllib.request.urlopen(PUBLIC_URL + "/api/ping", timeout=5) as antwort:
                daten = antwort.read().decode("utf-8")
            if '"app": "spiele-fern"' in daten and '"version": 4' in daten:
                print("HTTPS-Ping: OK")
                return
            letzter_fehler = RuntimeError("Unerwartete externe Ping-Antwort")
        except Exception as fehler:
            letzter_fehler = fehler
        time.sleep(2)
    raise RuntimeError("Externer Ping nach Reload nicht erfolgreich: %s" % letzter_fehler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nginx", action="store_true", help="nach dem Backend auch die Classroom-nginx-Site umstellen")
    args = parser.parse_args()
    try:
        print("1/4 Laufzeitdateien übertragen")
        kopiere_dateien()
        print("2/4 Secrets prüfen und lokal geschützt ablegen")
        sekretariat = lokale_secrets(env_sicherstellen())
        print("3/4 Container bauen und starten")
        backend_deployen()
        print("Backend-Healthcheck: OK")
        if args.nginx:
            print("4/4 nginx-Backup, Konfiguration und Reload")
            backup = nginx_aktualisieren()
            try:
                externe_pruefung()
            except Exception:
                nginx_zurueck(backup)
                raise
            print("nginx-Backup:", backup)
        else:
            print("4/4 nginx unverändert (für Umstellung --nginx verwenden)")
        print("Lehrer- und Schüler-URLs:", sekretariat)
    except Exception as fehler:
        print("FEHLER:", fehler, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
