#!/usr/bin/env python3
"""HTTPS-Rollen- und Ablaufprüfung für die veröffentlichte Live-Spiele-Instanz.

Liest CODE/ADMIN aus ~/.config/spiele-fern/classroom.env (oder FERN_LOCAL_SECRETS).
Gibt ausschließlich Prüfergebnisse aus, keine Tokens, Cookies oder Seiteninhalte.
"""

import http.client
import json
import os
from pathlib import Path
import re
import ssl
import time
from urllib.parse import urlparse

SEKRETARIAT = Path(os.environ.get("FERN_LOCAL_SECRETS", str(Path.home() / ".config" / "spiele-fern")))
WERTE = dict(zeile.split("=", 1) for zeile in (SEKRETARIAT / "classroom.env").read_text().splitlines()
             if zeile and not zeile.startswith("#") and "=" in zeile)
CODE = WERTE["FERN_CODE"]
ADMIN = WERTE["FERN_ADMIN"]
ZIEL = urlparse(os.environ.get("FERN_PUBLIC_URL", "https://classroom.it-teaching.de/spiele"))
PREFIX = ZIEL.path.rstrip("/")
OWNER = "online-audit"
RAUM = "audit%d" % time.time_ns()


def req(method, route, body=None, code=True, admin=False, cookie=None, headers=None, owner=False):
    verb = {"Content-Type": "application/json"}
    if code is True:
        code = CODE
    if code:
        verb["X-Code"] = str(code)
    if admin:
        verb["X-Admin"] = ADMIN
    if cookie:
        verb["Cookie"] = cookie
    if owner is True:
        owner = OWNER
    if owner:
        verb["X-Owner"] = str(owner)
    if headers:
        verb.update(headers)
    conn = http.client.HTTPSConnection(ZIEL.hostname, ZIEL.port or 443,
                                       timeout=15, context=ssl.create_default_context())
    conn.request(method, PREFIX + route, json.dumps(body) if body is not None else None, verb)
    antwort = conn.getresponse()
    roh = antwort.read()
    response_headers = {k.lower(): v for k, v in antwort.getheaders()}
    status = antwort.status
    conn.close()
    return status, response_headers, roh


def json_req(*args, **kwargs):
    status, headers, roh = req(*args, **kwargs)
    try:
        daten = json.loads(roh)
    except json.JSONDecodeError:
        daten = None
    return status, headers, daten


def pruefe(name, bedingung, status=None):
    if not bedingung:
        raise AssertionError("%s fehlgeschlagen%s" % (name, " (HTTP %s)" % status if status else ""))
    print("OK", name)


def control(action, cookie, **extra):
    body = {"action": action, "raum": RAUM}
    body.update(extra)
    return json_req("POST", "/api/quiz/control", body, cookie=cookie, owner=True)


def main():
    status, _h, daten = json_req("GET", "/api/ping", code=False)
    pruefe("öffentlicher Ping mit API v4", status == 200 and daten and daten.get("version") == 4, status)

    status, headers, _roh = req("GET", "/", code=False)
    pruefe("Einstieg verweist auf Classroom", status == 302
           and headers.get("location") == "/classroom/spiele", status)

    status, headers, roh = req("GET", "/pad?spiel=quiz", code=False)
    pruefe("Pad ohne Code und ohne Admin-Token erreichbar", status == 200
           and b'window.FERN_ADMIN="' not in roh and ADMIN.encode() not in roh
           and "set-cookie" not in headers, status)

    status, headers, roh = req("GET", "/quiz?code=" + CODE)
    pruefe("Schülercode liefert kein Admin und kein Token im HTML", status == 200
           and b'window.FERN_ADMIN="' not in roh and ADMIN.encode() not in roh
           and "set-cookie" not in headers, status)
    status, _h, _d = json_req("POST", "/api/quiz/control", {"action": "reset", "raum": RAUM})
    pruefe("Steuerung ohne Admin abgelehnt", status == 403, status)
    status, _h, _d = json_req("GET", "/f/potenzen/besondere-zahlen-spiele/bingo.html?code=" + CODE)
    pruefe("Spiel-HTML mit Lösungen nur mit Admin", status == 403, status)

    # Schüler dürfen keinen Raum lazy anlegen; nur der Broker reserviert mit Admin.
    status, _h, _d = json_req("POST", "/api/quiz/hallo", {"name": "Audit-Gast", "raum": RAUM})
    pruefe("Nicht reservierten Schülerraum ablehnen", status == 403, status)
    status, _h, daten = json_req("POST", "/api/raum/reservieren",
                                 {"raum": RAUM, "owner": OWNER, "legacy": False}, admin=True)
    raum_code = daten and str(daten.get("code") or "")
    pruefe("Admin-Reservierung mit sechsstelligem Code", status == 200
           and daten and daten.get("ok") and re.fullmatch(r"[0-9]{6}", raum_code)
           and "owner" not in daten, status)
    status, _h, daten2 = json_req("POST", "/api/raum/reservieren",
                                  {"raum": RAUM, "owner": OWNER, "legacy": False}, admin=True)
    pruefe("Reservierung ist idempotent", status == 200 and daten2
           and daten2.get("code") == raum_code, status)
    status, _h, _d = json_req("POST", "/api/raum/reservieren",
                              {"raum": RAUM, "owner": "fremder-owner", "legacy": False}, admin=True)
    pruefe("Fremder Owner konfliktiert", status == 409, status)
    status, _h, _d = json_req("GET", "/api/quiz/state?raum=" + RAUM)
    pruefe("Globaler Altcode gilt nicht im Gruppenraum", status == 403, status)
    status, _h, daten = json_req("GET", "/api/quiz/state?raum=" + RAUM, code=raum_code)
    pruefe("Sechsstelliger Schülercode wird akzeptiert", status == 200
           and daten and daten.get("raum") == RAUM, status)

    status, _h, _d = json_req("OPTIONS", "/api/quiz/hallo", code=False, headers={
        "Origin": "https://classroom.it-teaching.de", "Access-Control-Request-Method": "POST"})
    pruefe("CORS-Preflight", status == 204, status)
    status, headers, _d = json_req("GET", "/g/bingo?raum=x%0d%0aX-Audit%3A%20injiziert",
                                   admin=True, owner=True)
    pruefe("Raum-Header-Injektion abgewehrt", status == 400 and "x-audit" not in headers, status)
    status, _h, _d = json_req(
        "GET", "/f/spiele-fernsteuerung/__pycache__/server.pyc?raum=" + RAUM,
        admin=True, owner=True)
    pruefe("Bytecode nicht öffentlich", status == 403, status)

    status, _h, _d = json_req("POST", "/api/admin/session", {}, admin=False,
                              headers={"X-Admin": "falsch"})
    pruefe("Falsche Admin-Session abgelehnt", status == 403, status)
    status, headers, _d = json_req("POST", "/api/admin/session", {}, admin=True, owner=True)
    cookie_roh = headers.get("set-cookie", "")
    pruefe("Admin-Session mit Secure-Cookie", status == 200 and "HttpOnly" in cookie_roh
           and "Secure" in cookie_roh and "Path=/spiele" in cookie_roh, status)
    cookie = cookie_roh.split(";", 1)[0]

    status, _h, roh = req("GET", "/quiz?code=" + CODE + "&raum=" + RAUM, cookie=cookie, owner=True)
    pruefe("Lehrer-Cookie ohne Token im HTML", status == 200
           and b'window.FERN_ADMIN="' not in roh and ADMIN.encode() not in roh, status)
    status, _h, _d = json_req("POST", "/api/quiz/control",
                              {"action": "reset", "raum": RAUM}, admin=True, owner="fremder-owner")
    pruefe("Fremder Owner erhält keine Lehrerrechte", status == 403, status)
    status, _h, daten = control("reset", cookie)
    pruefe("Lehrer-Reset mit Owner", status == 200 and daten and daten.get("ok"), status)
    control("start", cookie, zeitdruck=False)
    control("choose", cookie, ziel="bruecke")
    control("weiter", cookie)
    status, _h, daten = json_req("GET", "/api/quiz/state?raum=%s&rolle=bildschirm" % RAUM,
                                 cookie=cookie, owner=True)
    pruefe("Lehrer sieht Frage und Lösung", status == 200 and daten and "richtig" in daten, status)
    richtig, qid = daten["richtig"], daten["qid"]

    status, _h, daten = json_req("POST", "/api/quiz/hallo",
                                 {"name": "Audit-Gast", "raum": RAUM, "pid": "client-alt"},
                                 code=raum_code)
    pid = daten and daten.get("pid") or ""
    pruefe("Schüler-Anmeldung mit Server-pid", status == 200 and len(pid) == 32, status)
    status, _h, daten = json_req("GET", "/api/quiz/state?raum=%s&rolle=pad&pid=%s" % (RAUM, pid),
                                 code=raum_code)
    pruefe("Tipp vor Hilfe verborgen", status == 200 and daten
           and "tipp" not in daten.get("frage", {}) and "richtig" not in daten, status)
    status, _h, daten = json_req("POST", "/api/quiz/answer",
                                 {"pid": pid, "wahl": richtig, "qid": qid, "raum": RAUM},
                                 code=raum_code)
    pruefe("Schüler-Antwort akzeptiert", status == 200 and daten and daten.get("ok"), status)
    status, _h, daten = json_req("GET", "/api/quiz/state?raum=%s&rolle=pad&pid=%s" % (RAUM, pid),
                                 code=raum_code)
    pruefe("Pad-Rolle ohne Lösung", status == 200 and daten
           and "richtig" not in daten and daten.get("beantwortet") == 1, status)
    control("end", cookie)
    print("Online-Prüfung bestanden; Audit-Raum:", RAUM)


if __name__ == "__main__":
    main()
