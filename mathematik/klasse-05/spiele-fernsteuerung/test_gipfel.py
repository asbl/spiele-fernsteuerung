# -*- coding: utf-8 -*-
"""Tests für „Gemeinsam zum Gipfel“: Regeln, Geheimhaltung der Lösungen und 30 simulierte Handys."""
import http.client
import json
import os
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

import pytest

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.environ.setdefault("FERN_PLUGIN_TOKEN", "test-plugin-token-0123456789abcdef")
os.environ.setdefault("FERN_PLUGIN_BASE_URL", "https://spiele.example.org")
os.environ.setdefault("FERN_ADMIN", "a" * 32)
os.environ.setdefault("FERN_CODE", "1234")

import antwortvergleich  # noqa: E402
import gipfel  # noqa: E402
import server  # noqa: E402

GEHEIM = "GEHEIMERKLAERUNG"
KOPFUEBUNG = {"titel": "Kopfübung", "aufgaben": [
    {"id": "potenz", "titel": "Potenz", "erklaerung": GEHEIM, "loesung": ["2^{−3} = 1/8"],
     "ansicht": {"typ": "eingabe", "text": "Berechne", "felder": [{"vor": "2^{−3} =", "nach": "", "art": "zahl"}]},
     "wertung": {"felder": [{"art": "zahl", "nach": "", "loesung": ["1/8"]}]}},
    {"id": "wahl", "titel": "Wahl", "erklaerung": "", "loesung": ["gut"],
     "ansicht": {"typ": "auswahl", "text": "Welche?", "optionen": ["schlecht", "gut"], "mehrere": False},
     "wertung": {"indizes": [1], "hinweise": ["Denkfehler", ""]}},
    {"id": "zeilen", "titel": "Zeilen", "erklaerung": "", "loesung": ["a → x", "b → y"],
     "ansicht": {"typ": "zuordnung", "text": "Ordne", "kategorien": ["x", "y"], "zeilen": ["a", "b"]},
     "wertung": {"indizes": [0, 1]}}]}


def _spiel(spieler=4, **start):
    st = gipfel.neu(gipfel.pruefen(json.loads(json.dumps(KOPFUEBUNG))))
    for i in range(spieler):
        gipfel.beitreten(st, str(i), f"K{i}")
    _tu(st, "start", **start)
    return st


def _tu(st, aktion, **daten):
    gipfel.steuern(st, aktion, {"stand": st["stand"], **daten})


def _antworten(st, *werte):
    for i, wert in enumerate(werte):
        gipfel.antworten(st, str(i), st["nr"], st["runde"], wert)


def test_gemeinsame_antwortfaelle():
    for fall in json.loads(Path(BASE, "antwortfaelle.json").read_text(encoding="utf-8")):
        for erwartet in ("richtig", "falsch"):
            for eingabe in fall[erwartet]:
                assert antwortvergleich.richtig(fall["art"], fall["loesung"], eingabe,
                                                fall.get("einheit", "")) == (erwartet == "richtig"), (fall, eingabe)


def test_gespraech_bringt_hoehenmeter():
    st = _spiel()
    with pytest.raises(gipfel.SpielFehler):
        _tu(st, "zeigen")                                    # noch keine Antwort
    _antworten(st, ["1/8"], ["0,125"], ["-8"], ["8"])
    _tu(st, "zeigen")
    s = gipfel.zustand(st, "bildschirm")
    assert s["empfehlung"] == "gespraech" and [x["anzahl"] for x in s["bild"]] == [2, 1, 1]
    _tu(st, "nochmal")
    gipfel.antworten(st, "2", 0, 2, ["1/8"])                 # eine Person ändert ihre Meinung, die anderen bleiben dabei
    _tu(st, "zeigen")
    assert gipfel.empfehlung(st) == "aufloesen"
    with pytest.raises(gipfel.SpielFehler):
        _tu(st, "nochmal")                                   # nur ein Gespräch je Aufgabe
    _tu(st, "aufloesen")
    s = gipfel.zustand(st, "pad", "3")
    assert (s["meter"], s["bonus"], s["teams"][0]["hoehe"]) == ([50], [25], 75) and s["du"]["felder"] == [False]


def test_loesung_erst_beim_aufloesen():
    st = _spiel()
    def sichtbar():
        return json.dumps([gipfel.zustand(st, r, p) for r, p in (("pad", "0"), ("bildschirm", None))], ensure_ascii=False)
    for aktion in (None, "zeigen", "nochmal", "zeigen"):
        if aktion:
            _tu(st, aktion)
        else:
            _antworten(st, ["7"], ["7"], ["7"], ["8"])
        assert not any(x in sichtbar() for x in ("1/8", GEHEIM, "wertung", "loesung", "quote", '"felder": [false'))
    assert "bild" not in gipfel.zustand(st, "pad", "0") and "empfehlung" not in gipfel.zustand(st, "pad", "0")
    _tu(st, "aufloesen")
    assert "1/8" in sichtbar() and GEHEIM in sichtbar()
    _tu(st, "weiter")
    _antworten(st, [0])
    assert "Denkfehler" not in sichtbar()
    _tu(st, "zeigen")
    _tu(st, "aufloesen")
    assert gipfel.zustand(st, "pad", "0")["du"]["hinweis"] == "Denkfehler"


def test_freier_text_kommt_nicht_auf_den_beamer():
    text = {**KOPFUEBUNG["aufgaben"][0], "wertung": {"felder": [{"art": "text", "nach": "", "loesung": ["x"]}]}}
    term = {**KOPFUEBUNG["aufgaben"][0], "wertung": {"felder": [{"art": "term", "nach": "", "loesung": ["3x"]}]}}
    for aufgabe in (KOPFUEBUNG["aufgaben"][0], text, term):
        assert gipfel.verteilung(aufgabe, [["Blödmann"], ["du da"]]) == [{"text": "andere Eingabe", "anzahl": 2}]
    assert gipfel.verteilung(term, [["x²+3x"], ["x^2 + 3·x"]]) == [{"text": "x²+3x", "anzahl": 2}]


def test_teams_werden_nach_anteil_gewertet():
    st = _spiel(spieler=5, teams=2)
    assert [s["team"] for s in st["spieler"].values()] == [0, 1, 0, 1, 0]
    gipfel.beitreten(st, "spaet", "Spät")
    assert st["spieler"]["spaet"]["team"] == 1
    _antworten(st, ["1/8"], ["1/8"], ["1/8"], ["9"], ["9"])
    _tu(st, "zeigen")
    _tu(st, "aufloesen")
    assert st["ergebnisse"][0]["meter"] == [67, 50]


def test_whiteboards_ohne_handys():
    st = _spiel(spieler=0, modus="whiteboard", klasse=25)
    for falsch in (None, [], [[26, 25]], [[None, 25]], [[0, 0]], [[1, 2], [1, 2]]):
        with pytest.raises(gipfel.SpielFehler):
            _tu(st, "zeigen", werte=falsch)
    _tu(st, "zeigen", werte=[[10, 25]])
    assert gipfel.empfehlung(st) == "gespraech" and "bild" not in gipfel.zustand(st, "bildschirm")
    _tu(st, "nochmal")
    _tu(st, "zeigen", werte=[[20, 25]])
    _tu(st, "aufloesen")
    assert (st["ergebnisse"][0]["meter"], st["ergebnisse"][0]["bonus"]) == ([40], [40])


def test_ablauf_ueberspringen_und_rueckblick():
    st = _spiel(umfang=3)
    assert gipfel.zustand(st, "pad")["ziel"] == 180
    _antworten(st, ["1/8"], ["9"])
    _tu(st, "zeigen")
    _tu(st, "aufloesen")
    _tu(st, "weiter")
    _tu(st, "ueberspringen")
    assert gipfel.zustand(st, "pad")["ziel"] == 120          # der Berg wird niedriger
    with pytest.raises(gipfel.SpielFehler):
        gipfel.steuern(st, "ende", {"stand": st["stand"] - 1})  # Doppelklick
    with pytest.raises(gipfel.SpielFehler):
        gipfel.antworten(st, "0", 0, 1, ["1/8"])             # zu spät
    for falsch in ([0], [0, 2], [0, True], "x", None, [None, 1]):
        with pytest.raises(gipfel.SpielFehler):
            gipfel.antworten(st, "0", 2, 1, falsch)
    _antworten(st, [0, 0], [0, 1])
    _tu(st, "zeigen")
    _tu(st, "aufloesen")
    _tu(st, "weiter")
    s = gipfel.zustand(st, "bildschirm")
    assert s["phase"] == "ende" and s["teams"][0]["hoehe"] == 125 and s["ziel"] == 120
    assert s["schwer"] == [{"titel": "Potenz", "quote": 50}, {"titel": "Zeilen", "quote": 75}]
    _tu(st, "neustart")
    assert st["phase"] == "lobby" and st["ergebnisse"] == [] and len(st["spieler"]) == 4


def test_ungueltige_aufgaben():
    def ohne(schluessel):
        return {k: v for k, v in KOPFUEBUNG["aufgaben"][0].items() if k != schluessel}
    for daten in (None, {}, {"titel": "T", "aufgaben": []}, {"titel": "", "aufgaben": KOPFUEBUNG["aufgaben"]},
                  *({"titel": "T", "aufgaben": [ohne(k)]} for k in ("ansicht", "wertung", "loesung", "titel")),
                  {"titel": "T", "aufgaben": [{**KOPFUEBUNG["aufgaben"][1], "wertung": {"indizes": [2], "hinweise": ["", ""]}}]}):
        with pytest.raises(gipfel.SpielFehler):
            gipfel.pruefen(daten)


def test_auslieferung_enthaelt_alle_dateien():
    docker = Path(BASE, "deploy/Dockerfile").read_text(encoding="utf-8")
    deploy = Path(BASE, "deploy/deploy_online.py").read_text(encoding="utf-8")
    for datei in ("gipfel.py", "antwortvergleich.py", "gipfel.html", "gipfel-pad.html", *server.STATISCH):
        assert Path(BASE, datei).is_file()
        assert f"spiele-fernsteuerung/{datei} " in docker and f'"spiele-fernsteuerung/{datei}"' in deploy, datei


# ---------------------------------------------------------------- über HTTP

@pytest.fixture
def port():
    server._failed.clear()
    srv = server.make_server(0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv.server_port
    srv.shutdown()
    server.gipfel_spiele.clear()
    server.raum_rechte.clear()


def _http(port, method, pfad, body=None, **kopf):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request(method, pfad, json.dumps(body) if body is not None else None, {"Content-Type": "application/json", **kopf})
    r = c.getresponse()
    roh = r.read().decode()
    c.close()
    return r.status, roh


class _Handy(threading.Thread):
    """Offene Ereignisverbindung; `alles` sammelt, was beim Gerät ankam."""

    def __init__(self, port, **query):
        super().__init__(daemon=True)
        self.c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        self.c.request("GET", "/api/gipfel/events?" + urlencode(query))
        self.r = self.c.getresponse()
        assert self.r.status == 200
        self.alles, self.z = [], None
        self.start()

    def run(self):
        try:
            while zeile := self.r.readline():
                if zeile.startswith(b"data: "):
                    self.alles.append(zeile.decode())
                    self.z = json.loads(zeile[6:])
        except (OSError, ValueError, AttributeError):
            pass

    def warte(self, **soll):
        ende = time.time() + 10
        while time.time() < ende:
            if self.z and all(self.z.get(k) == v for k, v in soll.items()):
                return self.z
            time.sleep(.01)
        raise AssertionError((soll, self.z))


def test_dreissig_handys(port):
    token = {"Authorization": "Bearer " + server.PLUGIN_TOKEN}
    launch = {"user": "lehrkraft", "optionen": {"spiel": "gipfel", "raum": "k5"}}
    assert _http(port, "POST", "/plugin/api/v1/launch", launch, **token)[0] == 400       # ohne Aufgaben
    launch["optionen"]["kopfuebung"] = KOPFUEBUNG
    status, roh = _http(port, "POST", "/plugin/api/v1/launch", launch, **token)
    assert status == 200 and GEHEIM not in roh
    status, seite = _http(port, "GET", "/plugin/launch?" + json.loads(roh)["launch_url"].split("?")[1])
    assert "/gipfel?code=" in seite and "spiel=gipfel" in seite
    code = server.raum_rechte["k5"]["code"]
    admin = {"X-Admin": server.ADMIN}

    assert _http(port, "GET", f"/api/gipfel/events?raum=k5&code={code}&rolle=bildschirm")[0] == 403
    assert _http(port, "GET", f"/api/gipfel/events?raum=k5&code={code}")[0] == 400        # nicht angemeldet
    assert _http(port, "GET", f"/gipfel?raum=k5&code={server.CODE}")[0] == 403
    assert _http(port, "GET", f"/gipfel?raum=k5&code={server.CODE}", **admin)[0] == 200
    assert _http(port, "POST", "/api/gipfel/control", {"raum": "k5", "code": server.CODE, "aktion": "start", "stand": 0})[0] == 403
    for datei in ("classroom-test.js", "classroom-test.css", "gipfel.css", "fern-client.js"):
        assert _http(port, "GET", "/s/" + datei)[0] == 200
    for datei in ("fragen.json", "gipfel.py", "../server.py", "%2e%2e/server.py"):
        assert _http(port, "GET", "/s/" + datei)[0] in (403, 404)
    assert "gipfel" in _http(port, "GET", "/pad?spiel=gipfel")[1]
    server._failed.clear()

    def tu(aktion, **daten):
        stand = server.gipfel_spiele["k5"]["stand"]
        status, roh = _http(port, "POST", "/api/gipfel/control",
                            {"raum": "k5", "code": server.CODE, "aktion": aktion, "stand": stand, **daten}, **admin)
        assert status == 200, roh

    beamer = _Handy(port, raum="k5", code=server.CODE, rolle="bildschirm", admin=server.ADMIN)
    pids = []
    for i in range(30):
        status, roh = _http(port, "POST", "/api/gipfel/hallo", {"raum": "k5", "code": code, "name": f"Tier {i}"})
        pids.append(json.loads(roh)["pid"])
    handys = [_Handy(port, raum="k5", code=code, pid=p) for p in pids]
    assert _http(port, "POST", "/api/gipfel/hallo", {"raum": "k5", "code": code, "name": "tier 3"})[0] == 409
    beamer.warte(verbunden=30, phase="lobby")
    tu("start", teams=3)

    def antwort(i, runde, wert):
        return _http(port, "POST", "/api/gipfel/antwort", {"raum": "k5", "code": code, "pid": pids[i], "nr": 0, "runde": runde,
                                                           "antwort": [wert]})[0]
    faeden = [threading.Thread(target=antwort, args=(i, 1, "1/8" if i % 2 else "-8")) for i in range(30)]
    [f.start() for f in faeden]
    [f.join() for f in faeden]
    beamer.warte(beantwortet=30)
    assert _http(port, "POST", "/api/gipfel/antwort", {"raum": "k5", "code": code, "pid": "f" * 32, "nr": 0, "runde": 1,
                                                       "antwort": ["1"]})[0] == 403
    tu("zeigen")
    assert beamer.warte(phase="bild")["empfehlung"] == "gespraech"
    assert antwort(0, 1, "1/8") == 409                       # Antworten sind geschlossen
    tu("nochmal")
    assert antwort(0, 2, "1/8") == 200
    tu("zeigen")
    beamer.warte(phase="bild", runde=2)
    time.sleep(.2)
    for geraet in (*handys, beamer):
        assert not any(GEHEIM in x or '"loesung"' in x or "wertung" in x for x in geraet.alles)
    for geraet in handys:                                    # auch das Antwortbild bleibt vorn
        assert not any('"bild":' in x or "empfehlung" in x for x in geraet.alles)
    tu("aufloesen")
    assert handys[0].warte(phase="aufloesung")["du"]["felder"] == [True]
    assert handys[2].warte(phase="aufloesung")["du"]["felder"] == [False]
    assert len(handys[2].z["teams"]) == 3 and pids[0] not in handys[2].alles[-1]

    # Funkloch: Dasselbe Handy meldet sich mit seiner Kennung zurück.
    status, roh = _http(port, "POST", "/api/gipfel/hallo", {"raum": "k5", "code": code, "name": "Tier 0", "pid": pids[0]})
    assert json.loads(roh)["pid"] == pids[0] and len(server.gipfel_spiele["k5"]["spieler"]) == 30

    # Neuer Tab ohne gespeicherte Kennung: Das Pseudonym kehrt zurück, sobald die alte Verbindung weg ist.
    allein = {"raum": "k5", "code": code, "name": "Allein"}
    erste = json.loads(_http(port, "POST", "/api/gipfel/hallo", allein)[1])["pid"]
    assert json.loads(_http(port, "POST", "/api/gipfel/hallo", allein)[1])["pid"] == erste
    _Handy(port, raum="k5", code=code, pid=erste)
    assert _http(port, "POST", "/api/gipfel/hallo", allein)[0] == 409

    # Neue Kopfübung im selben Raum: Alle bleiben angemeldet. Danach verfällt der Raum mit allen Namen.
    assert _http(port, "POST", "/plugin/api/v1/launch", launch, **token)[0] == 200
    handys[5].warte(phase="lobby")
    with server.lock:
        server.gipfel_clients.clear()
        server.ablauf_pruefen(time.time() + server.RAUM_TTL_S + 60)
        assert "k5" not in server.gipfel_spiele and "k5" not in server.raum_rechte


def test_eine_ganze_klasse_tippt_gleichzeitig():
    """Verbindungen warten, solange der Server beschäftigt ist, statt abgewiesen zu werden."""
    import socket
    srv = server.make_server(0)                              # nimmt noch nichts an
    offen = []
    try:
        for _ in range(60):
            s = socket.create_connection(("127.0.0.1", srv.server_port), timeout=.5)
            offen.append(s)
    finally:
        for s in offen:
            s.close()
        srv.server_close()


def test_legacy_broker_reserviert_mit_aufgaben(port):
    body = {"raum": "k5", "owner": "o1", "legacy": True, "kopfuebung": {"titel": "T"}}
    kopf = {"X-Code": server.CODE, "X-Admin": server.ADMIN}
    assert _http(port, "POST", "/api/raum/reservieren", body, **kopf)[0] == 400 and "k5" not in server.raum_rechte
    assert _http(port, "POST", "/api/raum/reservieren", {**body, "kopfuebung": KOPFUEBUNG}, **kopf)[0] == 200
    assert server.gipfel_spiele["k5"]["titel"] == "Kopfübung"
