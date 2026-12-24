#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Selbsttest der Plugin-API der Live-Spiele (classroom.plugin/1).

Aufruf:  python3 test_plugin.py   (im Ordner spiele-fernsteuerung)
Nur Standardbibliothek. Startet den Server auf einem freien Port (127.0.0.1).
"""
import hashlib
import http.client
import json
import os
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)

# Vor dem Import von server setzen: Die Konfiguration wird beim Import gelesen.
os.environ["FERN_PLUGIN_TOKEN"] = "test-plugin-token-0123456789abcdef"
os.environ["FERN_PLUGIN_BASE_URL"] = "https://spiele.example.org"
os.environ.setdefault("FERN_ADMIN", "a" * 32)
os.environ.setdefault("FERN_CODE", "1234")

import plugin  # noqa: E402
import server  # noqa: E402

TOKEN = os.environ["FERN_PLUGIN_TOKEN"]


def anfrage(method, port, pfad, token=None, body=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    roh = json.dumps(body).encode() if body is not None else None
    conn.request(method, pfad, body=roh, headers=headers)
    resp = conn.getresponse()
    daten = resp.read()
    ergebnis = (resp.status, dict(resp.getheaders()), daten)
    conn.close()
    return ergebnis


def main():
    srv = server.make_server(0)
    port = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        # Manifest ist öffentlich.
        status, _, roh = anfrage("GET", port, "/.well-known/classroom-plugin.json")
        assert status == 200, status
        m = json.loads(roh)
        assert m["protocol"] == "classroom.plugin/1" and m["id"] == "lernspiele"
        assert set(m["capabilities"]) == {"status", "launch"}
        assert m["api_base"].endswith("/plugin/api/v1")
        assert m["join_url"].endswith("/pad")

        # Status nur mit Token; Antwort mit plugin-eigenen Zusatzfeldern.
        status, _, _ = anfrage("GET", port, "/plugin/api/v1/status")
        assert status == 401, status
        status, _, _ = anfrage("GET", port, "/plugin/api/v1/status", "falsch")
        assert status == 401, status
        status, _, roh = anfrage("GET", port, "/plugin/api/v1/status", TOKEN)
        assert status == 200, status
        s = json.loads(roh)
        assert s["ok"] is True and s["protocol"] == "classroom.plugin/1"
        assert "raeume" in s and "spiele" in s and "bingo" in s["spiele"]

        # Launch: Auth und Eingabeprüfungen.
        status, _, _ = anfrage("POST", port, "/plugin/api/v1/launch", body={"user": "lehrkraft1"})
        assert status == 401, status
        status, _, _ = anfrage("POST", port, "/plugin/api/v1/launch", TOKEN, {"user": "<script>"})
        assert status == 400, status
        status, _, _ = anfrage("POST", port, "/plugin/api/v1/launch", TOKEN,
                               {"user": "lehrkraft1", "optionen": {"spiel": "gibts-nicht"}})
        assert status == 400, status
        status, _, _ = anfrage("POST", port, "/plugin/api/v1/launch", TOKEN,
                               {"user": "lehrkraft1", "optionen": {"raum": "un gueltig!"}})
        assert status == 400, status

        # Launch ok: Raum reserviert, Ticket geminted, same-origin Link.
        status, _, roh = anfrage("POST", port, "/plugin/api/v1/launch", TOKEN,
                                 {"user": "lehrkraft1", "optionen": {"raum": "klasse"}})
        assert status == 200, roh
        launch = json.loads(roh)
        assert launch["protocol"] == "classroom.plugin/1" and launch["expires_in"] == 300
        url = urlparse(launch["launch_url"])
        assert url.path == "/plugin/launch"
        ticket = parse_qs(url.query)["ticket"][0]
        assert "klasse" in server.raum_rechte

        # Owner-ID identisch zur bisherigen Broker-Ableitung (Migration bleibt stabil).
        assert plugin.owner_id(server.ADMIN, "lehrkraft1") == hashlib.sha256(
            (server.ADMIN + "\0" + "lehrkraft1").encode("utf-8")).hexdigest()[:16]

        # Ticket einlösen: Admin-Cookie + Bereitschaftsseite mit Raumcode.
        status, headers, roh = anfrage("GET", port, "/plugin/launch?ticket=" + ticket)
        assert status == 200, status
        assert "fern_admin=" in headers.get("Set-Cookie", "")
        seite = roh.decode("utf-8")
        assert "Raum bereit" in seite and "klasse" in seite
        assert server.raum_rechte["klasse"]["code"] in seite
        assert server.ADMIN not in seite  # Admin-Token niemals im HTML
        assert TOKEN not in seite and ticket not in seite
        if plugin._qr_code("https://spiele.example.org/pad"):
            assert "QR-Code zum Beitritt" in seite and "data:image/svg+xml" in seite

        # Single-Use: zweites Einlösen desselben Tickets schlägt fehl.
        status, _, _ = anfrage("GET", port, "/plugin/launch?ticket=" + ticket)
        assert status == 403, status

        # Gruppen-Modus: ein Ticket, mehrere Räume auf der Bereitschaftsseite.
        status, _, roh = anfrage("POST", port, "/plugin/api/v1/launch", TOKEN,
                                 {"user": "lehrkraft2", "optionen": {
                                     "raum": "gruppe", "modus": "gruppen", "gruppen": 2}})
        assert status == 200, roh
        ticket2 = parse_qs(urlparse(json.loads(roh)["launch_url"]).query)["ticket"][0]
        assert "gruppe-g01" in server.raum_rechte and "gruppe-g02" in server.raum_rechte
        status, _, roh = anfrage("GET", port, "/plugin/launch?ticket=" + ticket2)
        assert status == 200, status
        seite2 = roh.decode("utf-8")
        assert "gruppe-g01" in seite2 and "gruppe-g02" in seite2

        # Abgelaufenes Ticket wird abgelehnt.
        alt = server.TICKETS.minten({"owner": "x", "raeume": []})
        server.TICKETS._tickets[alt]["expires"] = time.time() - 1
        status, _, _ = anfrage("GET", port, "/plugin/launch?ticket=" + alt)
        assert status == 403, status

        # Brute-Force-Schutz: ab FEHL_MAX falschen Token wird die IP für SPERR_S gesperrt.
        server._failed.clear()
        for _ in range(server.FEHL_MAX):
            status, _, _ = anfrage("GET", port, "/plugin/api/v1/status", "falsch")
            assert status == 401, status
        status, _, _ = anfrage("GET", port, "/plugin/api/v1/status", "falsch")
        assert status == 429, status
        status, _, _ = anfrage("GET", port, "/plugin/api/v1/status", TOKEN)
        assert status == 429, status  # die Sperre gilt auch für das richtige Token
        server._failed.clear()
    finally:
        srv.shutdown()

    # Ohne konfiguriertes Token ist die API zu.
    assert not plugin.token_stimmt("Bearer x", "")
    assert not plugin.token_stimmt("Basic x", "geheim")
    print("ok")


if __name__ == "__main__":
    main()
