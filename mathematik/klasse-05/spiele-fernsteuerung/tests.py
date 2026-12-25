#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Automatisierte Tests fuer die Mathe-Klassenspiele (Audit-Befund 37).

Aufruf:  python3 tests.py        (im Ordner spiele-fernsteuerung)
Nur Standardbibliothek. Startet den Server auf einem freien Port (127.0.0.1).

Geprueft werden u. a.:
  - alle handgeschriebenen Quizfragen (Option[richtig] == loesung_wert)
  - alle Fragengeneratoren (200 Zufallsstichproben je Generator)
  - Bingo-Loesungsmengen gegen die Familienpraedikate
  - Eindeutigkeit aller "Wer bin ich?"-Raetsel (auswahl-Listen)
  - Eindeutigkeit aller Memory-Darstellungen (2..100)
  - API: Code/Admin-Pflicht, Rollen (Pad sieht keine Loesungen),
    kompletter Quiz-Durchlauf inkl. Umweg und Endstand, Raeume getrennt,
    Deadline-/Runden-ID-Pruefung, SSE-Format (unbenannte Events),
    statische Allowlist (keine Loesungen/Servercode auslieferbar)
"""

import ast
import http.client
import json
import os
import queue
import random
import re
import socket
import sys
import threading
import time
import unittest
from urllib.parse import parse_qs, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
WEBROOT = os.path.dirname(BASE)
SPIELE_DIR = os.path.join(WEBROOT, "potenzen", "besondere-zahlen-spiele")
sys.path.insert(0, BASE)

import server  # noqa: E402  (laedt fragen.json, erzeugt CODE/ADMIN)

CODE = server.CODE
ADMIN = server.ADMIN


def lies(name):
    with open(os.path.join(SPIELE_DIR, name), encoding="utf-8") as f:
        return f.read()


def js_array_aus_html(html, marker):
    """Extrahiert 'var MARKER = [...];' und wandelt JS-Objektliterale in Python um."""
    m = re.search(re.escape(marker) + r"\s*=\s*(\[.*?\]);", html, re.S)
    if not m:
        raise AssertionError("Array nicht gefunden: " + marker)
    txt = m.group(1)
    # JS-Schluessel quoten: { hinweis: "x" } -> { "hinweis": "x" }
    txt = re.sub(r"([{,]\s*)([A-Za-z_][A-Za-z0-9_]*)\s*:", r'\1"\2":', txt)
    return ast.literal_eval(txt)


# ---------------------------------------------------------------- Mathe-Tests

class TestQuizfragen(unittest.TestCase):
    def test_handgeschriebene_fragen(self):
        with open(os.path.join(BASE, "fragen.json"), encoding="utf-8") as f:
            fr = json.load(f)
        n = 0
        for thema, th in fr["themen"].items():
            for f in th["fragen"]:
                n += 1
                self.assertEqual(len(f["optionen"]), 4, f["frage"])
                self.assertIn(f["richtig"], range(4), f["frage"])
                self.assertEqual(f["optionen"][f["richtig"]], str(f["loesung_wert"]),
                                 "Frage: " + f["frage"])
                self.assertIn(f.get("stufe", 2), (1, 2, 3), f["frage"])
                self.assertEqual(len(set(f["optionen"])), 4, "Optionen nicht eindeutig: " + f["frage"])
        self.assertGreaterEqual(n, 20, "zu wenige handgeschriebene Fragen")

    def test_generatoren(self):
        rng = random.Random(42)
        for thema, gens in server.GENERATOREN.items():
            for gen in gens:
                for _ in range(500):
                    g = gen(rng)
                    self.assertEqual(len(g["optionen"]), 4, g["frage"])
                    self.assertEqual(len(set(g["optionen"])), 4, "doppelte Option: " + g["frage"])
                    self.assertEqual(g["optionen"][g["richtig"]], str(g["loesung_wert"]),
                                     "Generator falsch: " + g["frage"])
                    for o in g["optionen"]:
                        # Audit 2, Befund 4: keine negativen/Null-Optionen
                        v = float(str(o).replace("−", "-").replace(",", "."))
                        self.assertGreater(v, 0, "Option nicht positiv: %s (%s)" % (o, g["frage"]))


class TestBingo(unittest.TestCase):
    def test_loesungsmengen(self):
        karten = js_array_aus_html(lies("bingo.html"), "var ALLE_KARTEN")

        def ist_zweier(n): return n >= 1 and (n & (n - 1)) == 0
        def ist_quadrat(n): s = int(n ** 0.5); return s * s == n
        def ist_dreieck(n):
            k = int((8 * n + 1) ** 0.5 - 1) // 2
            return k >= 1 and k * (k + 1) // 2 == n
        def ist_rechteck(n):
            k = int((4 * n + 1) ** 0.5 - 1) // 2
            return k >= 1 and k * (k + 1) == n
        pred = {"zweier": ist_zweier, "quadrat": ist_quadrat,
                "dreieck": ist_dreieck, "rechteck": ist_rechteck,
                "andere": lambda n: not (ist_zweier(n) or ist_quadrat(n)
                                         or ist_dreieck(n) or ist_rechteck(n))}
        self.assertGreaterEqual(len(karten), 10)
        for k in karten:
            self.assertTrue(k.get("alle"), "Karte ohne alle: " + k["hinweis"])
            for n in k["alle"]:
                for kat in k["kat"]:
                    self.assertTrue(pred[kat](n),
                                    "%d erfuellt %s nicht (%s)" % (n, kat, k["hinweis"]))
                self.assertIn(str(n), k["loesung"],
                              "Lösungstext nennt %d nicht: %s" % (n, k["loesung"]))

    def test_bekannte_fehler_behoben(self):
        karten = js_array_aus_html(lies("bingo.html"), "var ALLE_KARTEN")
        zwischen = [k for k in karten if "zwischen 30 und 50" in k["hinweis"]][0]
        self.assertEqual(sorted(zwischen["alle"]), [36, 49])  # 49 fehlte früher
        zweifach = [k for k in karten if k["kat"] == ["zweier", "quadrat"]][0]
        self.assertEqual(sorted(zweifach["alle"]), [1, 4, 16, 64])  # die 1 fehlte früher


class TestWerBinIch(unittest.TestCase):
    def test_raetsel_eindeutig(self):
        html = lies("wer-bin-ich.html")
        m = re.search(r"var ALLE_RUNDEN = (\[.*?\]);", html, re.S)
        self.assertIsNotNone(m)
        runden = json.loads(m.group(1))
        self.assertGreaterEqual(len(runden), 20, "zu wenige Rätsel")
        for r in runden:
            self.assertEqual(len(r["hinweise"]), 3, r["zahl"])
            self.assertEqual(r["auswahl"][-1], [int(r["zahl"])],
                             "Rätsel nicht eindeutig: " + r["zahl"])
            for i in range(1, 3):
                self.assertLessEqual(set(r["auswahl"][i]), set(r["auswahl"][i - 1]),
                                     "Auswahl wächst: " + r["zahl"])
            self.assertTrue(set(r["kat"]) <= {"zweier", "quadrat", "dreieck"}, r["kat"])

    def test_falsche_gleichung_weg(self):
        html = lies("wer-bin-ich.html")
        self.assertNotIn("8 · 8²", html)  # 8·8² = 512, war früher falsch für 64


class TestMemory(unittest.TestCase):
    def test_darstellungen_eindeutig(self):
        def ist_zweier(n): return n >= 1 and (n & (n - 1)) == 0
        def ist_quadrat(n): s = int(n ** 0.5); return s * s == n
        def ist_dreieck(n):
            k = int((8 * n + 1) ** 0.5 - 1) // 2
            return k >= 1 and k * (k + 1) // 2 == n
        def ist_rechteck(n):
            k = int((4 * n + 1) ** 0.5 - 1) // 2
            return k >= 1 and k * (k + 1) == n
        HOCH = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵",
                "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}
        def hoch(n): return "".join(HOCH[z] for z in str(n))
        def darstellung(n):
            if ist_zweier(n): return "2" + hoch(round(__import__("math").log2(n)))
            if ist_quadrat(n): return str(int(n ** 0.5)) + "²"
            if ist_dreieck(n):
                k = int((8 * n + 1) ** 0.5 - 1) // 2
                return ("1+…+" if k <= 4 else "1+2+…+") + str(k)
            if ist_rechteck(n):
                r = int((4 * n + 1) ** 0.5 - 1) // 2
                return "%d·%d" % (r, r + 1)
            return "%d − 7" % (n + 7)
        dars = [darstellung(n) for n in range(2, 101)]
        self.assertEqual(len(dars), len(set(dars)), "Memory-Darstellungen nicht eindeutig")

    def test_andere_standard_aus(self):
        html = lies("mathe-memory.html")
        m = re.search(r'data-kat="andere"[^>]*', html)
        self.assertIsNotNone(m)
        self.assertNotIn("checked", m.group(0), "„andere“ sollte standardmäßig aus sein")


# ---------------------------------------------------------------- API-Tests

class ApiBasis(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server.quiz.clear()
        server.fern.clear()
        server.raum_rechte.clear()
        server.quiz_clients.clear()
        server._failed.clear()
        cls.srv = server.make_server(0)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()
        threading.Thread(target=server.timer_thread, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.thread.join(timeout=5)

    def _reserviere_fuer_test(self, path, body, code, admin):
        if path == "/api/raum/reservieren" or (code is None and admin is None):
            return
        daten = body if isinstance(body, dict) else {}
        raum = str(daten.get("raum") or parse_qs(urlparse(path).query).get("raum", ["klasse"])[0])
        if server.RAUM_RE.fullmatch(raum):
            server.raum_reservieren(raum, "test-owner", legacy=True)

    def req(self, method, path, body=None, code=CODE, admin=None, headers=None, raw_body=None,
            reservieren=True):
        status, d, _h = self.req_raw(method, path, body, code, admin,
                                     headers=headers, raw_body=raw_body, reservieren=reservieren)
        return status, d

    def req_raw(self, method, path, body=None, code=CODE, admin=None, cookie=None,
                headers=None, raw_body=None, reservieren=True):
        """Wie req, gibt zusaetzlich die Response-Header zurueck (fuer Cookie-Tests)."""
        if reservieren:
            self._reserviere_fuer_test(path, body, code, admin)
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        request_headers = {"Content-Type": "application/json"}
        if code:
            request_headers["X-Code"] = code
        if admin:
            request_headers["X-Admin"] = admin
        if cookie:
            request_headers["Cookie"] = cookie
        if headers:
            request_headers.update(headers)
        payload = raw_body if raw_body is not None else json.dumps(body or {})
        conn.request(method, path, payload, request_headers)
        r = conn.getresponse()
        roh = r.read().decode("utf-8")
        response_headers = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        try:
            return r.status, json.loads(roh), response_headers
        except json.JSONDecodeError:
            return r.status, roh, response_headers

    def control(self, action, raum="klasse", **extra):
        body = {"action": action, "raum": raum}
        body.update(extra)
        return self.req("POST", "/api/quiz/control", body, admin=ADMIN)

    def hallo(self, name, raum="klasse"):
        status, d = self.req("POST", "/api/quiz/hallo", {"name": name, "raum": raum})
        self.assertEqual(status, 200)
        return d["pid"]

    def state(self, raum="klasse", rolle="pad", pid=None, admin=None):
        p = "/api/quiz/state?raum=%s&rolle=%s" % (raum, rolle)
        if pid:
            p += "&pid=" + pid
        status, d = self.req("GET", p, admin=admin)
        self.assertEqual(status, 200)
        return d


class TestSicherheit(ApiBasis):
    def test_ping_offen(self):
        status, d = self.req("GET", "/api/ping", code=None)
        self.assertEqual(status, 200)
        self.assertEqual(d["app"], "spiele-fern")

    def test_code_pflicht(self):
        status, _ = self.req("GET", "/api/quiz/state", code=None)
        self.assertEqual(status, 403)
        status, _ = self.req("GET", "/api/quiz/state", code="0000" if CODE != "0000" else "9999")
        self.assertEqual(status, 403)

    def test_oeffentlicher_einstieg_verweist_auf_classroom(self):
        alt = server.PUBLIC_ENTRY
        try:
            server.PUBLIC_ENTRY = "/classroom/spiele"
            status, _d, headers = self.req_raw("GET", "/", code=None)
            self.assertEqual(status, 302)
            self.assertEqual(headers.get("location"), "/classroom/spiele")
            status, _d = self.req("GET", "/?code=" + CODE, code=None)
            self.assertEqual(status, 200)
        finally:
            server.PUBLIC_ENTRY = alt

    def test_admin_pflicht_fuer_steuerung(self):
        status, _ = self.req("POST", "/api/quiz/control", {"action": "start"})
        self.assertEqual(status, 403)  # Code ok, aber kein Admin
        status, d = self.control("reset")
        self.assertEqual(status, 200)

    def test_pads_sehen_keine_loesungen(self):
        self.control("reset")
        self.control("start", zeitdruck=False)
        self.control("choose", ziel="bruecke")
        self.control("weiter")
        st_pad = self.state(rolle="pad")
        self.assertEqual(st_pad["phase"], "question")
        self.assertNotIn("richtig", st_pad)
        st_ohne_admin = self.state(rolle="bildschirm")  # ohne Admin -> Pad-Rolle
        self.assertNotIn("richtig", st_ohne_admin)
        st_admin = self.state(rolle="bildschirm", admin=ADMIN)
        self.assertIn("richtig", st_admin)

    def test_statische_allowlist(self):
        status, _ = self.req("GET", "/f/potenzen/besondere-zahlen-spiele/bingo.html", admin=ADMIN)
        self.assertEqual(status, 200)
        for pfad in ("/f/spiele-fernsteuerung/fragen.json", "/f/spiele-fernsteuerung/server.py",
                     "/f/spiele-fernsteuerung/hinweise.md", "/f/spiele-fernsteuerung/einheit.yaml",
                     "/f/AGENTS.md"):
            status, _ = self.req("GET", pfad, admin=ADMIN)
            self.assertEqual(status, 403, pfad)
        pydir = os.path.join(BASE, "__pycache__")
        if os.path.isdir(pydir):
            for name in os.listdir(pydir):
                if name.startswith("server.") and name.endswith(".pyc"):
                    status, _ = self.req("GET", "/f/spiele-fernsteuerung/__pycache__/" + name, admin=ADMIN)
                    self.assertEqual(status, 403, "Server-Bytecode darf nie ausgeliefert werden")
        # Auch der Schülercode allein darf keine Spiel-HTML mit Lösungen erhalten.
        status, _ = self.req("GET", "/f/potenzen/besondere-zahlen-spiele/bingo.html")
        self.assertEqual(status, 403)

    def test_g_redirect(self):
        status, _ = self.req("GET", "/g/bingo")
        self.assertEqual(status, 403)  # Schülercode allein reicht nicht für Spiel-HTML
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request("GET", "/g/bingo?raum=gruppe-1", headers={"X-Code": CODE, "X-Admin": ADMIN})
        r = conn.getresponse()
        r.read()
        loc = r.getheader("Location") or ""
        conn.close()
        self.assertEqual(r.status, 302)
        self.assertIn("/f/potenzen/besondere-zahlen-spiele/bingo.html", loc)
        self.assertIn("raum=gruppe-1", loc)
        self.assertIn("code=", loc)
        status, _d, hdrs = self.req_raw("GET", "/g/bingo?raum=x%0d%0aX-Audit%3A%20injiziert", admin=ADMIN)
        self.assertEqual(status, 400)
        self.assertNotIn("x-audit", hdrs)

    def test_admin_token_niemals_im_html(self):
        status, html, hdrs = self.req_raw("GET", "/quiz")
        self.assertEqual(status, 200)
        self.assertNotIn('window.FERN_ADMIN="', html)
        self.assertNotIn("set-cookie", hdrs)
        status, _ = self.req("POST", "/api/quiz/control", {"action": "reset"})
        self.assertEqual(status, 403)
        status, html, hdrs = self.req_raw("GET", "/quiz", admin=ADMIN)
        self.assertEqual(status, 200)
        self.assertNotIn('window.FERN_ADMIN="', html)
        self.assertNotIn(ADMIN, html)
        self.assertIn("fern_admin=", hdrs.get("set-cookie", ""))
        cookie = hdrs.get("set-cookie", "").split(";", 1)[0]
        status, html, _hdrs = self.req_raw("GET", "/quiz", cookie=cookie)
        self.assertEqual(status, 200)
        self.assertNotIn('window.FERN_ADMIN="', html)
        self.assertNotIn(ADMIN, html)
        status, html, hdrs = self.req_raw("GET", "/pad?spiel=quiz", code=None)
        self.assertEqual(status, 200)
        self.assertNotIn('window.FERN_ADMIN="', html)
        self.assertNotIn("set-cookie", hdrs)

    def test_raum_reservierung_code_legacy_und_owner_konflikt(self):
        raum = "reserve-%d" % time.time_ns()
        legacy_raum = raum + "-legacy"
        gesichert = {ip: list(wert) for ip, wert in server._failed.items()}
        server._failed.clear()
        try:
            # Schüler können ohne Reservierung weder lesen noch einen Raum anlegen.
            status, _d = self.req("POST", "/api/quiz/hallo", {"name": "Gast", "raum": raum},
                                  reservieren=False)
            self.assertEqual(status, 403)
            self.assertNotIn(raum, server.raum_rechte)
            status, d = self.req("POST", "/api/raum/reservieren",
                                 {"raum": raum, "owner": "owner-a", "legacy": False}, admin=ADMIN)
            self.assertEqual(status, 200)
            code = d["code"]
            self.assertRegex(code, r"^[0-9]{6}$")
            self.assertNotIn("owner", d)
            # Dieselbe Lehrkraft erhält idempotent denselben Code, eine andere nicht.
            status, d2 = self.req("POST", "/api/raum/reservieren",
                                  {"raum": raum, "owner": "owner-a", "legacy": False}, admin=ADMIN)
            self.assertEqual(status, 200)
            self.assertEqual(d2["code"], code)
            status, _d = self.req("POST", "/api/raum/reservieren",
                                  {"raum": raum, "owner": "owner-b", "legacy": False}, admin=ADMIN)
            self.assertEqual(status, 409)
            # Ohne Legacy darf der globale vierstellige Code den Gruppenraum nicht öffnen.
            status, _d = self.req("GET", "/api/quiz/state?raum=" + raum, reservieren=False)
            self.assertEqual(status, 403)
            status, d = self.req("GET", "/api/quiz/state?raum=" + raum, code=code, reservieren=False)
            self.assertEqual(status, 200)
            self.assertEqual(d["raum"], raum)
            # Ausdrücklich gemeinsame Klassenräume behalten den Altcode.
            status, d = self.req("POST", "/api/raum/reservieren",
                                 {"raum": legacy_raum, "owner": "owner-a", "legacy": True}, admin=ADMIN)
            self.assertEqual(status, 200)
            status, _d = self.req("GET", "/api/quiz/state?raum=" + legacy_raum, reservieren=False)
            self.assertEqual(status, 200)
        finally:
            server.quiz.pop(raum, None)
            server.quiz.pop(legacy_raum, None)
            server.raum_rechte.pop(raum, None)
            server.raum_rechte.pop(legacy_raum, None)
            server._failed.clear()
            server._failed.update(gesichert)

    def test_lokaler_admin_darf_raum_initialisieren_nie_schueler(self):
        raum = "lokal-%d" % time.time_ns()
        alt = server.REQUIRE_OWNER
        gesichert = {ip: list(wert) for ip, wert in server._failed.items()}
        server._failed.clear()
        try:
            server.REQUIRE_OWNER = False
            status, _d = self.req("POST", "/api/quiz/hallo", {"name": "Gast", "raum": raum},
                                  reservieren=False)
            self.assertEqual(status, 403)
            self.assertNotIn(raum, server.raum_rechte)
            status, d = self.req("POST", "/api/quiz/control",
                                 {"action": "reset", "raum": raum}, admin=ADMIN, reservieren=False)
            self.assertEqual(status, 200)
            self.assertTrue(d["ok"])
            self.assertEqual(server.raum_rechte[raum]["owner"], "lokal")
            self.assertTrue(server.raum_rechte[raum]["legacy"])
            status, d = self.req("POST", "/api/quiz/hallo", {"name": "Gast", "raum": raum},
                                 reservieren=False)
            self.assertEqual(status, 200)
            self.assertTrue(d["ok"])
        finally:
            server.REQUIRE_OWNER = alt
            server.quiz.pop(raum, None)
            server.raum_rechte.pop(raum, None)
            server._failed.clear()
            server._failed.update(gesichert)

    def test_require_owner_schuetzt_nur_lehrkraft_zugriffe(self):
        raum = "owner-%d" % time.time_ns()
        alt = server.REQUIRE_OWNER
        gesichert = {ip: list(wert) for ip, wert in server._failed.items()}
        server._failed.clear()
        try:
            server.REQUIRE_OWNER = True
            rechte = server.raum_reservieren(raum, "owner-a", legacy=False)
            body = {"action": "reset", "raum": raum}
            status, _d = self.req("POST", "/api/quiz/control", body, admin=ADMIN, reservieren=False)
            self.assertEqual(status, 403)
            status, _d = self.req("POST", "/api/quiz/control", body, admin=ADMIN,
                                  headers={"X-Owner": "owner-b"}, reservieren=False)
            self.assertEqual(status, 403)
            status, d = self.req("POST", "/api/quiz/control", body, admin=ADMIN,
                                 headers={"X-Owner": "owner-a"}, reservieren=False)
            self.assertEqual(status, 200)
            self.assertTrue(d["ok"])
            # Der sechsstellige Schülercode braucht keine Owner-ID.
            status, _d = self.req("GET", "/api/quiz/state?raum=" + raum,
                                  code=rechte["code"], reservieren=False)
            self.assertEqual(status, 200)
        finally:
            server.REQUIRE_OWNER = alt
            server.quiz.pop(raum, None)
            server.raum_rechte.pop(raum, None)
            server._failed.clear()
            server._failed.update(gesichert)

    def test_pad_seite_ohne_code(self):
        # Audit 2, Befund 1: /pad muss ohne Code ladbar sein (Code-Eingabefeld im Gate)
        status, html = self.req("GET", "/pad?spiel=quiz", code=None)
        self.assertEqual(status, 200)
        self.assertIn("Beitrittscode", html)
        # APIs bleiben code-pflichtig
        status, _ = self.req("GET", "/api/quiz/state", code=None)
        self.assertEqual(status, 403)

    def test_cookie_admin(self):
        # Erst ein ausdrücklich gültiges Admin-Token darf in ein Cookie getauscht werden.
        status, _d, hdrs = self.req_raw("POST", "/api/admin/session", {}, admin=ADMIN)
        self.assertEqual(status, 200)
        set_cookie = hdrs.get("set-cookie", "")
        self.assertIn("fern_admin=", set_cookie)
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Lax", set_cookie)
        token = set_cookie.split("fern_admin=", 1)[1].split(";", 1)[0]
        status, d, _h = self.req_raw("POST", "/api/quiz/control", {"action": "reset", "raum": "cookietest"},
                                     admin=None, cookie="fern_admin=" + token)
        self.assertEqual(status, 200)
        self.assertTrue(d["ok"])
        status, _d, _h = self.req_raw("POST", "/api/quiz/control", {"action": "reset"},
                                      admin=None, cookie="fern_admin=falsch")
        self.assertEqual(status, 403)
        status, _d, hdrs = self.req_raw("POST", "/api/admin/session", {}, admin="falsch")
        self.assertEqual(status, 403)
        self.assertNotIn("set-cookie", hdrs)

    def test_sitzung_enthaelt_kein_hauptgeheimnis_und_gilt_nur_fuer_eine_lehrkraft(self):
        alt = server.REQUIRE_OWNER
        try:
            server.REQUIRE_OWNER = True
            for owner in ("lk-a", "lk-b"):
                server.raum_reservieren("raum-" + owner, owner)
            status, _d, hdrs = self.req_raw("POST", "/api/admin/session", {}, admin=ADMIN, reservieren=False)
            self.assertEqual(status, 400)       # online nie ohne Lehrkraft
            status, _d, hdrs = self.req_raw("POST", "/api/admin/session", {"owner": "lk-a"}, admin=ADMIN,
                                         reservieren=False)
            self.assertEqual(status, 200)
            cookie = hdrs["set-cookie"].split(";", 1)[0]
            self.assertNotIn(ADMIN, cookie)

            def steuern(raum, owner, cookie=cookie):
                return self.req_raw("POST", "/api/quiz/control", {"action": "reset", "raum": raum, "owner": owner},
                                    admin=None, cookie=cookie, reservieren=False)[0]
            self.assertEqual(steuern("raum-lk-a", "lk-a"), 200)
            self.assertEqual(steuern("raum-lk-b", "lk-b"), 403)      # fremde Owner-ID hilft nicht
            self.assertEqual(steuern("raum-lk-a", "lk-a", "fern_admin=" + ADMIN), 403)
            server.sitzungen[cookie.split("=", 1)[1]]["bis"] = time.time() - 1
            self.assertEqual(steuern("raum-lk-a", "lk-a"), 403)
        finally:
            server.REQUIRE_OWNER = alt

    def test_umlaute_im_header_sind_kein_serverfehler(self):
        status, _d, _h = self.req_raw("POST", "/api/admin/session", {}, admin="f\xfcr")
        self.assertEqual(status, 403)

    def test_cors_preflight(self):
        origin = "https://classroom.it-teaching.de"
        status, _d, hdrs = self.req_raw("OPTIONS", "/api/quiz/hallo", code=None, headers={
            "Origin": origin, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-code"})
        self.assertEqual(status, 204)
        self.assertIn("access-control-allow-origin", hdrs)
        alt = server.ALLOWED_ORIGINS
        try:
            server.ALLOWED_ORIGINS = (origin,)
            status, _d, hdrs = self.req_raw("OPTIONS", "/api/quiz/hallo", code=None,
                                            headers={"Origin": origin})
            self.assertEqual(status, 204)
            self.assertEqual(hdrs.get("access-control-allow-origin"), origin)
            status, _d, _h = self.req_raw("OPTIONS", "/api/quiz/hallo", code=None,
                                          headers={"Origin": "https://angreifer.invalid"})
            self.assertEqual(status, 403)
        finally:
            server.ALLOWED_ORIGINS = alt

    def test_base_path_secure_cookie_und_query_admin_aus(self):
        alt_path, alt_secure = server.BASE_PATH, server.COOKIE_SECURE
        alt_query = server.ALLOW_QUERY_ADMIN
        try:
            server.BASE_PATH = "/spiele"
            server.COOKIE_SECURE = True
            server.ALLOW_QUERY_ADMIN = False
            status, _d, hdrs = self.req_raw("POST", "/api/admin/session", {}, admin=ADMIN)
            self.assertEqual(status, 200)
            cookie = hdrs.get("set-cookie", "")
            self.assertIn("Path=/spiele", cookie)
            self.assertIn("Secure", cookie)
            status, html = self.req("GET", "/quiz", admin=ADMIN)
            self.assertIn('window.FERN_BASE_PATH="/spiele";', html)
            status, html = self.req("GET", "/quiz?admin=" + ADMIN)
            self.assertNotIn('window.FERN_ADMIN="', html)
            status, _d, hdrs = self.req_raw("GET", "/g/bingo?raum=gruppe-1", admin=ADMIN)
            self.assertEqual(status, 302)
            self.assertTrue(hdrs.get("location", "").startswith("/spiele/f/"))
        finally:
            server.BASE_PATH, server.COOKIE_SECURE = alt_path, alt_secure
            server.ALLOW_QUERY_ADMIN = alt_query

    def test_body_und_queue_limits(self):
        status, _d, _h = self.req_raw("POST", "/api/quiz/hallo",
                                      raw_body=b" " * (server.MAX_BODY + 1))
        self.assertEqual(status, 413)
        q = queue.Queue(maxsize=1)
        server.queue_event(q, "alt")
        server.queue_event(q, "neu")
        self.assertEqual(q.qsize(), 1)
        self.assertEqual(q.get_nowait(), "neu")

    def test_pid_format_reconnect_und_keine_reaktivierung(self):
        raum = "pidformat"
        status, d = self.req("POST", "/api/quiz/hallo",
                             {"pid": "screen-alt", "name": "Beamer", "raum": raum})
        self.assertEqual(status, 200)
        pid = d["pid"]
        self.assertIsNotNone(server.PID_RE.fullmatch(pid))
        self.assertNotEqual(pid, "screen-alt")
        status, d2 = self.req("POST", "/api/quiz/hallo",
                              {"pid": pid, "name": "Beamer", "raum": raum})
        self.assertEqual(d2["pid"], pid)
        st = server.neu_quiz_state()
        st["spieler"][pid] = {"name": "Pseudonym", "punkte": 0, "last": 0}
        st["phase"] = "question"
        st["frage"] = {"richtig": 0, "zeit": 20, "frage": "1+1", "optionen": ["2", "3", "4", "5"]}
        st["antworten"][pid] = {"wahl": 0, "t": 1.0, "hilfe": False}
        del st["spieler"][pid]
        server.zu_feedback(st)
        self.assertEqual(st["spieler"], {})
        self.assertNotIn(pid, json.dumps(server.quiz_zustand(st, "pad")))

    def test_pseudonym_eindeutig_korrigierbar_und_reconnect_pro_raum(self):
        raum = "namen-%d" % time.time_ns()
        status, d = self.req("POST", "/api/quiz/hallo", {"name": "Fuchs", "raum": raum})
        self.assertEqual(status, 200)
        pid = d["pid"]
        status, d = self.req("POST", "/api/quiz/hallo", {"name": "fuchs", "raum": raum})
        self.assertEqual(status, 409)
        status, d = self.req("POST", "/api/quiz/hallo",
                             {"pid": pid, "name": "Anderer", "raum": raum})
        self.assertEqual(status, 200)
        self.assertEqual(d["pid"], pid)
        self.assertEqual(server.quiz[raum]["spieler"][pid]["name"], "Anderer")
        status, d = self.req("POST", "/api/quiz/hallo",
                             {"pid": pid, "name": "Anderer", "raum": raum})
        self.assertEqual(status, 200)
        self.assertEqual(d["pid"], pid)
        status, _d = self.req("POST", "/api/quiz/hallo", {"name": "Anderer", "raum": raum})
        self.assertEqual(status, 409)
        status, d = self.req("POST", "/api/quiz/hallo", {"name": "Fuchs", "raum": raum + "-g02"})
        self.assertEqual(status, 200)
        self.assertNotEqual(d["pid"], pid)

    def test_proxy_ip_nur_bei_vertrauen(self):
        alt = server.TRUST_PROXY
        gesichert = {ip: list(wert) for ip, wert in server._failed.items()}
        try:
            server._failed.clear()
            server.TRUST_PROXY = False
            self.req("GET", "/api/quiz/state", code="falsch",
                     headers={"X-Real-IP": "203.0.113.10"})
            self.assertIn("127.0.0.1", server._failed)
            self.assertNotIn("203.0.113.10", server._failed)
            server.TRUST_PROXY = True
            self.req("GET", "/api/quiz/state", code="falsch",
                     headers={"X-Real-IP": "203.0.113.11"})
            self.assertIn("203.0.113.11", server._failed)
        finally:
            server.TRUST_PROXY = alt
            server._failed.clear()
            server._failed.update(gesichert)

    def test_raum_und_spieler_limits(self):
        alt_raeume = server.MAX_RAUME
        alt_owner, alt_spieler = server.MAX_RAUME_PRO_OWNER, server.MAX_SPIELER
        raum = "limit%d" % time.time_ns()
        try:
            status, _d = self.req("GET", "/api/quiz/state?raum=" + raum, reservieren=False)
            self.assertEqual(status, 403)
            self.assertNotIn(raum, server.raum_rechte)
            self.assertNotIn(raum, server.quiz)
            server.MAX_RAUME = len(server.raum_rechte)
            with self.assertRaises(server.LimitError):
                server.raum_reservieren(raum, "test-owner")
            server.MAX_RAUME = alt_raeume
            server.raum_reservieren(raum, "test-owner", legacy=True)
            server.MAX_SPIELER = 0
            status, _d = self.req("POST", "/api/quiz/hallo", {"name": "Gast", "raum": raum},
                                  reservieren=False)
            self.assertEqual(status, 429)
        finally:
            server.MAX_RAUME = alt_raeume
            server.MAX_RAUME_PRO_OWNER, server.MAX_SPIELER = alt_owner, alt_spieler
            server.quiz.pop(raum, None)
            server.raum_rechte.pop(raum, None)

    def test_ablauf_ttl_und_funkloch(self):
        raum = "ttl%d" % time.time_ns()
        jetzt = time.time()
        try:
            server.raum_reservieren(raum, "test-owner", legacy=True)
            st = server.qraum(raum)
            pid = "a" * 32
            st["spieler"][pid] = {"name": "Pseudonym", "punkte": 100, "last": jetzt - 60}
            st["phase"] = "question"
            st["last_active"] = jetzt
            server.ablauf_pruefen(jetzt)
            self.assertIn(pid, st["spieler"])  # aktives Spiel: kein Punkteverlust bei Funkloch
            st["phase"] = "lobby"
            server.ablauf_pruefen(jetzt)
            self.assertNotIn(pid, st["spieler"])
            st["last_active"] = jetzt - server.RAUM_TTL_S - 1
            server.raum_rechte[raum]["last_active"] = st["last_active"]
            server.ablauf_pruefen(jetzt)
            self.assertNotIn(raum, server.quiz)
            self.assertNotIn(raum, server.raum_rechte)
        finally:
            server.quiz.pop(raum, None)
            server.raum_rechte.pop(raum, None)

    def test_timer_haelt_ungenutzten_raum_ohne_zeitdruck_nicht_am_leben(self):
        raum = "ttl-timer-%d" % time.time_ns()
        alt = server.RAUM_TTL_S
        jetzt = time.time()
        try:
            server.RAUM_TTL_S = 1
            server.raum_reservieren(raum, "test-owner", legacy=True)
            st = server.qraum(raum)
            st["phase"] = "question"
            st["zeitdruck"] = False
            st["deadline"] = 0.0
            st["last_active"] = jetzt - 10
            server.raum_rechte[raum]["last_active"] = st["last_active"]
            server.timer_schritt(jetzt, last_tick=0.0, last_prune=jetzt)
            server.ablauf_pruefen(jetzt)
            self.assertNotIn(raum, server.quiz)
            self.assertNotIn(raum, server.raum_rechte)
        finally:
            server.RAUM_TTL_S = alt
            server.quiz.pop(raum, None)
            server.raum_rechte.pop(raum, None)

    def test_keine_pids_nach_aussen(self):
        # Audit 2, Befund 3: spieler/rangliste enthalten keine pids
        raum = "pidtest"
        self.control("reset", raum=raum)
        self.hallo("Paula", raum)
        st = self.state(raum)
        for e in st["spieler"]:
            self.assertNotIn("pid", e)
        self.control("start", raum=raum, zeitdruck=False)
        self.control("end", raum=raum)
        st = self.state(raum)
        for e in st.get("rangliste", []):
            self.assertNotIn("pid", e)

    def test_antwort_nur_registriert(self):
        # Audit 2, Befund 3: Antworten/Voten/Hilfe nur mit registrierter pid
        raum = "regtest"
        self.control("reset", raum=raum)
        pid = self.hallo("Rita", raum)
        self.control("start", raum=raum, zeitdruck=False)
        self.control("choose", raum=raum, ziel="bruecke")
        self.control("weiter", raum=raum)
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        status, d = self.req("POST", "/api/quiz/answer",
                             {"pid": "fremd123", "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.assertEqual(status, 403)
        status, d = self.req("POST", "/api/quiz/vote", {"pid": "fremd123", "index": 0, "raum": raum})
        self.assertEqual(status, 403)
        status, d = self.req("POST", "/api/quiz/hilfe", {"pid": "fremd123", "raum": raum})
        self.assertEqual(status, 403)
        # registrierte pid funktioniert weiter
        status, d = self.req("POST", "/api/quiz/answer",
                             {"pid": pid, "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.assertEqual(status, 200)
        self.assertTrue(d["ok"])

    def test_confirm_ohne_stimmen(self):
        # Audit 2, Befund 8: Confirm ohne Stimmen bricht mit Fehler ab statt Option 1 zu waehlen
        raum = "confirmtest"
        self.control("reset", raum=raum)
        self.control("start", raum=raum, zeitdruck=False)
        st = self.state(raum)
        self.assertEqual(st["phase"], "story")
        self.assertTrue(st["knoten"].get("wahl"))
        status, d = self.control("confirm", raum=raum)
        self.assertEqual(status, 400)
        self.assertFalse(d["ok"])
        self.assertIn("Stimmen", d["fehler"])
        # Knoten unveraendert
        st2 = self.state(raum)
        self.assertEqual(st2["knoten"]["typ"], st["knoten"]["typ"])

    def test_themen_filter(self):
        # Audit 2, Befund 2: deaktiviertes Knoten-Thema wird nicht gezogen
        raum = "thementest"
        self.control("reset", raum=raum)
        self.control("start", raum=raum, zeitdruck=False, themen=["grundrechenarten"])
        # "wald" hat Thema potenzen — bei aktivem Filter muss eine Grundrechenart-Frage kommen
        self.control("choose", raum=raum, ziel="wald")
        self.control("weiter", raum=raum)
        st = self.state(raum)
        self.assertEqual(st["phase"], "question")
        self.assertEqual(st["frage"]["thema"], "grundrechenarten")


class TestQuizAblauf(ApiBasis):
    def test_kompletter_durchlauf_mit_umweg(self):
        raum = "testablauf"
        self.control("reset", raum=raum)
        pid1 = self.hallo("Anna", raum)
        pid2 = self.hallo("Ben", raum)
        pid3 = self.hallo("Clea", raum)
        self.assertNotEqual(pid1, pid3)
        self.control("start", raum=raum, zeitdruck=False)
        st = self.state(raum)
        self.assertEqual(st["phase"], "story")
        self.assertEqual(len(st["knoten"]["wahl"]), 2)
        # Spielerliste bleibt nach Start erhalten (#5)
        self.assertEqual(len(st["spieler"]), 3)
        # Abstimmung (#16)
        self.req("POST", "/api/quiz/vote", {"pid": pid1, "index": 0, "raum": raum})
        self.req("POST", "/api/quiz/vote", {"pid": pid2, "index": 0, "raum": raum})
        st = self.state(raum)
        self.assertEqual(st["knoten"]["wahl"][0]["stimmen"], 2)
        self.control("confirm", raum=raum)
        st = self.state(raum)
        self.assertEqual(st["knoten"]["typ"], "frage")  # bruecke
        self.control("weiter", raum=raum)
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        self.assertEqual(st["phase"], "question")
        richtig = st["richtig"]
        qid = st["qid"]
        # falsche Runden-ID wird abgelehnt (#6)
        status, d = self.req("POST", "/api/quiz/answer",
                             {"pid": pid1, "wahl": richtig, "qid": qid + 99, "raum": raum})
        self.assertFalse(d["ok"])
        # richtige Antwort
        status, d = self.req("POST", "/api/quiz/answer",
                             {"pid": pid1, "wahl": richtig, "qid": qid, "raum": raum})
        self.assertTrue(d["ok"])
        # Doppel-Antwort abgelehnt
        status, d = self.req("POST", "/api/quiz/answer",
                             {"pid": pid1, "wahl": richtig, "qid": qid, "raum": raum})
        self.assertFalse(d["ok"])
        # falsche Antwort von Ben
        falsch = (richtig + 1) % 4
        self.req("POST", "/api/quiz/answer", {"pid": pid2, "wahl": falsch, "qid": qid, "raum": raum})
        self.control("timeout", raum=raum)
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        self.assertEqual(st["phase"], "feedback")
        self.assertNotIn("letzte", st)  # keine öffentlichen Namen (#24)
        self.assertEqual(sum(st["anzahl"]), 2)
        self.control("next", raum=raum)
        st = self.state(raum)
        self.assertEqual(st["phase"], "story")
        self.assertEqual(st["schluessel"], 1)  # Brücke geschafft
        # Tor: verbleibender Pfad + Schloss (Ziel-IDs nur in der Admin-Rolle)
        self.assertEqual(st["knoten"]["typ"], "wahl_pfade")
        st_admin = self.state(raum, rolle="bildschirm", admin=ADMIN)
        ziele = [w.get("ziel") for w in st_admin["knoten"]["wahl"]]
        self.assertIn("wald", ziele)
        self.assertIn("schloss", ziele)
        # Wald ohne richtige Antwort -> Umweg (#14)
        self.control("choose", raum=raum, ziel="wald")
        self.control("weiter", raum=raum)
        self.control("timeout", raum=raum)  # niemand antwortet
        self.control("next", raum=raum)
        st = self.state(raum)
        self.assertTrue(st["knoten"].get("umweg"), "Umweg erwartet")
        self.assertEqual(st["schluessel"], 1)  # noch kein Schlüssel
        self.control("weiter", raum=raum)  # Umweg-Aufgabe
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        richtig2 = st["richtig"]
        qid2 = st["qid"]
        self.req("POST", "/api/quiz/answer",
                 {"pid": pid1, "wahl": richtig2, "qid": qid2, "raum": raum})
        self.control("timeout", raum=raum)
        self.control("next", raum=raum)
        st = self.state(raum)
        self.assertEqual(st["schluessel"], 2)
        # Schloss
        self.control("choose", raum=raum, ziel="schloss")
        self.control("weiter", raum=raum)
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        self.req("POST", "/api/quiz/answer",
                 {"pid": pid2, "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.control("timeout", raum=raum)
        self.control("next", raum=raum)
        st = self.state(raum)
        self.assertEqual(st["knoten"]["typ"], "ende")
        self.control("weiter", raum=raum)
        st = self.state(raum)
        self.assertEqual(st["phase"], "end")
        self.assertTrue(st["erfolg"])
        self.assertEqual(st["schluessel"], 3)
        self.assertEqual(len(st["rangliste"]), 3)
        # Rangliste enthaelt bewusst keine pids (Audit 2, Befund 3) -> Punkte ueber Namen mappen
        for e in st["rangliste"]:
            self.assertNotIn("pid", e)
        punkte = {e["name"]: e["punkte"] for e in st["rangliste"]}
        self.assertEqual(punkte["Anna"], 200)  # Brücke + Umweg
        self.assertEqual(punkte["Ben"], 100)   # Schloss
        self.assertEqual(punkte["Clea"], 0)

    def test_zeitbonus_begrenzt(self):
        raum = "testbonus"
        self.control("reset", raum=raum)
        pid = self.hallo("Cleo", raum)
        self.control("start", raum=raum, zeitdruck=True)
        self.control("choose", raum=raum, ziel="bruecke")
        self.control("weiter", raum=raum)
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        self.req("POST", "/api/quiz/answer",
                 {"pid": pid, "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.control("timeout", raum=raum)
        st = self.state(raum, pid=pid)
        punkte = st["du"]["punkte"]  # eigene Punkte ueber "du", spieler-Liste ohne pids
        self.assertLessEqual(punkte, 120)  # 100 + max. 20 (#22)
        self.assertGreaterEqual(punkte, 100)

    def test_tipp_50_punkte(self):
        raum = "testtipp"
        self.control("reset", raum=raum)
        pid = self.hallo("Dora", raum)
        self.control("start", raum=raum, zeitdruck=False)
        self.control("choose", raum=raum, ziel="bruecke")
        self.control("weiter", raum=raum)
        self.req("POST", "/api/quiz/hilfe", {"pid": pid, "raum": raum})
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        self.req("POST", "/api/quiz/answer",
                 {"pid": pid, "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.control("timeout", raum=raum)
        st = self.state(raum, pid=pid)
        punkte = st["du"]["punkte"]
        self.assertEqual(punkte, 50)

    def test_tipp_erst_nach_hilfe_und_nur_fuer_diese_pid(self):
        raum = "tipptest-%d" % time.time_ns()
        self.control("reset", raum=raum)
        pid = self.hallo("Dora", raum)
        andere = self.hallo("Emil", raum)
        self.control("start", raum=raum, zeitdruck=False)
        self.control("choose", raum=raum, ziel="bruecke")
        self.control("weiter", raum=raum)
        st = self.state(raum, pid=pid)
        self.assertEqual(st["phase"], "question")
        self.assertNotIn("tipp", st["frage"])
        self.assertNotIn("richtig", st)
        st_admin = self.state(raum, rolle="bildschirm", admin=ADMIN)
        self.assertIn("tipp", st_admin["frage"])
        status, d = self.req("POST", "/api/quiz/hilfe", {"pid": pid, "raum": raum})
        self.assertEqual(status, 200)
        self.assertTrue(d["ok"])
        st = self.state(raum, pid=pid)
        self.assertTrue(st["frage"].get("tipp"))
        self.assertNotIn("richtig", st)
        st_andere = self.state(raum, pid=andere)
        self.assertNotIn("tipp", st_andere["frage"])

    def test_beamer_und_kandidat_haben_getrennte_rollen(self):
        raum = "rollentest-%d" % time.time_ns()
        self.control("reset", raum=raum)
        self.hallo("Dora", raum)
        status, d = self.req("POST", "/api/quiz/hallo",
                             {"name": "Kandidat", "rolle": "kandidat", "raum": raum}, admin=ADMIN)
        self.assertEqual(status, 200)
        kandidat = d["pid"]
        status, d = self.req("POST", "/api/quiz/hallo",
                             {"name": "Beamer", "rolle": "bildschirm", "raum": raum}, admin=ADMIN)
        self.assertEqual(status, 200)
        beamer = d["pid"]
        status, _d = self.req("POST", "/api/quiz/hallo",
                              {"name": "Fremdbild", "rolle": "bildschirm", "raum": raum})
        self.assertEqual(status, 403)
        self.control("start", raum=raum, zeitdruck=False)
        self.control("choose", raum=raum, ziel="bruecke")
        self.control("weiter", raum=raum)
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        namen = {e["name"] for e in st["spieler"]}
        self.assertEqual(namen, {"Dora", "Kandidat"})
        self.assertEqual(st["gesamt"], 2)
        st_kandidat = self.state(raum, pid=kandidat)
        self.assertNotIn("richtig", st_kandidat)
        # Der reine Bildschirm darf nicht antworten, der explizite Kandidat schon.
        status, _d = self.req("POST", "/api/quiz/answer",
                              {"pid": beamer, "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.assertEqual(status, 403)
        status, d = self.req("POST", "/api/quiz/answer",
                             {"pid": kandidat, "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.assertEqual(status, 200)
        self.assertTrue(d["ok"])
        self.control("end", raum=raum)
        st = self.state(raum)
        self.assertEqual({e["name"] for e in st["rangliste"]}, {"Dora", "Kandidat"})
        self.assertNotIn("Beamer", json.dumps(st["rangliste"]))

    def test_antwort_nach_ablauf_abgelehnt(self):
        raum = "testablauf2"
        self.control("reset", raum=raum)
        pid = self.hallo("Emil", raum)
        self.control("start", raum=raum, zeitdruck=False)
        self.control("choose", raum=raum, ziel="bruecke")
        self.control("weiter", raum=raum)
        st = self.state(raum, rolle="bildschirm", admin=ADMIN)
        self.control("timeout", raum=raum)  # -> feedback
        status, d = self.req("POST", "/api/quiz/answer",
                             {"pid": pid, "wahl": st["richtig"], "qid": st["qid"], "raum": raum})
        self.assertFalse(d["ok"])  # Phase nicht mehr "question"

    def test_raeume_getrennt(self):
        self.control("reset", raum="raumA")
        self.control("reset", raum="raumB")
        self.control("start", raum="raumA", zeitdruck=False)
        st_a = self.state("raumA")
        st_b = self.state("raumB")
        self.assertEqual(st_a["phase"], "story")
        self.assertEqual(st_b["phase"], "lobby")


class TestClients(unittest.TestCase):
    def test_fern_client_in_allen_acht_seiten(self):
        dateien = [os.path.join(BASE, n) for n in ("index.html", "quiz.html", "pad.html")]
        dateien += [os.path.join(SPIELE_DIR, n) for n in
                    ("bingo.html", "wer-bin-ich.html", "sortierspiel.html",
                     "mathe-memory.html", "turnier-scoreboard.html")]
        for pfad in dateien:
            with open(pfad, encoding="utf-8") as f:
                html = f.read()
            bloecke = re.findall(r"<!--__FERN_BEGIN__-->\s*<script>(.*?)</script>\s*<!--__FERN_END__-->",
                                 html, re.S)
            self.assertEqual(len(bloecke), 1, pfad)
            self.assertIn("var Fern = (function", bloecke[0], pfad)

    def test_quiz_uebernimmt_server_pid_und_admin_session(self):
        with open(os.path.join(BASE, "quiz.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("PID = d.pid;", html)
        self.assertIn("Fern.adminSession(server)", html)
        self.assertIn("Fern.eventUrl(server", html)

    def test_index_kein_admin_in_get_query(self):
        with open(os.path.join(BASE, "index.html"), encoding="utf-8") as f:
            html = f.read()
        hauptscript = re.findall(r"<script>(.*?)</script>", html, re.S)[-1]
        self.assertNotIn("&admin=", hauptscript)
        self.assertIn("Fern.get(server", hauptscript)

    def test_pad_verwendet_pseudonym(self):
        with open(os.path.join(BASE, "pad.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("Pseudonym (kein echter Name)", html)

    def test_pad_pid_ist_pro_server_raum_spiel_und_name_gespeichert(self):
        with open(os.path.join(BASE, "pad.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("function identityKey()", html)
        self.assertIn("encodeURIComponent(server", html)
        self.assertIn("encodeURIComponent(raum)", html)
        self.assertIn("encodeURIComponent(spiel)", html)
        self.assertIn("encodeURIComponent(name)", html)
        self.assertIn("pid: saved(identityKey())", html)
        self.assertIn("save(identityKey(), pid)", html)
        self.assertNotIn("save(KEY_PID, pid)", html)

    def test_scoreboard_erlaubt_variable_gruppenzahl(self):
        html = lies("turnier-scoreboard.html")
        self.assertRegex(html, r'<input id="anzahl" type="number"[^>]*min="1"[^>]*max="32"')
        self.assertIn("Math.min(32, Math.max(1, n))", html)
        self.assertNotIn("<option>6</option>", html)
        self.assertIn("namen.length + \" Gruppen\"", html)

    def test_quiz_beamer_hat_kontext_pid_und_heartbeat(self):
        with open(os.path.join(BASE, "quiz.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("function screenKey()", html)
        self.assertIn("encodeURIComponent(RAUM)", html)
        self.assertRegex(html, r"setInterval\(function \(\) \{\s*post\(\"/api/quiz/hallo\"")
        self.assertNotIn('localStorage.setItem("fern-screen-pid", PID)', html)

    def test_client_backend_allowlist_und_admin_cookie(self):
        with open(os.path.join(BASE, "fern-client.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("ziel.origin === location.origin", js)
        self.assertIn("if (!serverErlaubt(server)) return Promise.resolve(null);", js)
        self.assertIn("if (!serverErlaubt(url)) return Promise.resolve(null);", js)
        self.assertIn('params.delete("admin")', js)
        self.assertNotIn("obj.admin", js)
        self.assertIn('if (ok && location.protocol !== "file:") ADMIN = "";', js)
        self.assertIn('if (location.protocol === "file:" && ADMIN)', js)

    def test_hub_nutzt_gemeinsame_backend_onloesung(self):
        with open(os.path.join(BASE, "index.html"), encoding="utf-8") as f:
            html = f.read()
        hauptscript = re.findall(r"<script>(.*?)</script>", html, re.S)[-1]
        self.assertIn("Fern.serverFinden()", hauptscript)
        self.assertNotIn("server = location.origin", hauptscript)

    def test_pad_erlaubt_zoom_und_tipp_wird_nachgeladen(self):
        with open(os.path.join(BASE, "pad.html"), encoding="utf-8") as f:
            html = f.read()
        viewport = re.search(r'<meta name="viewport" content="([^"]+)"', html).group(1)
        self.assertNotIn("user-scalable=no", viewport)
        self.assertNotIn("maximum-scale=1", viewport)
        self.assertIn('post("/api/quiz/hilfe", {})', html)
        self.assertIn('Fern.get(server, Fern.path("/api/quiz/state"', html)

    def test_scoreboard_endstand_und_aria_regression(self):
        html = lies("turnier-scoreboard.html")
        self.assertIn("if (endstand || !verlauf.length) return;", html)
        self.assertIn('document.getElementById("btn-undo").disabled = endstand;', html)
        self.assertIn('document.getElementById("btn-reset").disabled = endstand;', html)
        self.assertIn('document.getElementById("btn-endstand").textContent = "Endstand (sperrt Eintrag)";', html)
        self.assertIn('minus.setAttribute("aria-label", "Punkt abziehen: " + name + ", " + spielNamen[s]);', html)
        self.assertIn('plus.setAttribute("aria-label", "Punkt geben: " + name + ", " + spielNamen[s]);', html)


class TestFernKanal(ApiBasis):
    def test_pad_whitelist(self):
        status, d = self.req("POST", "/api/fern/hallo",
                             {"spiel": "bingo", "name": "Fynn", "raum": "klasse"})
        self.assertEqual(status, 200)
        pid = d["pid"]
        # Buzzer erlaubt
        status, d = self.req("POST", "/api/fern/taste",
                             {"spiel": "bingo", "name": "Fynn", "pid": pid, "taste": "buzz"})
        self.assertEqual(status, 200)
        self.assertTrue(d["ok"])
        # Steueraktion vom Pad abgelehnt (#2)
        status, d = self.req("POST", "/api/fern/taste",
                             {"spiel": "bingo", "name": "Fynn", "pid": pid, "taste": "weiter"})
        self.assertEqual(status, 403)
        # Scoreboard-Pads read-only (#29)
        status, d = self.req("POST", "/api/fern/taste",
                             {"spiel": "scoreboard", "name": "Fynn", "pid": pid, "taste": "plus"})
        self.assertEqual(status, 403)

    def test_pseudonym_eindeutig_pro_raum_und_spiel(self):
        raum = "fern-namen-%d" % time.time_ns()
        status, d = self.req("POST", "/api/fern/hallo",
                             {"spiel": "bingo", "name": "Eule", "raum": raum})
        self.assertEqual(status, 200)
        pid = d["pid"]
        status, _d = self.req("POST", "/api/fern/hallo",
                              {"spiel": "bingo", "name": "eule", "raum": raum})
        self.assertEqual(status, 409)
        status, d = self.req("POST", "/api/fern/hallo",
                             {"spiel": "bingo", "pid": pid, "name": "Neu", "raum": raum})
        self.assertEqual(status, 200)
        self.assertEqual(d["pid"], pid)
        self.assertEqual(server.fern[(raum, "bingo")]["spieler"][pid]["name"], "Neu")
        status, _d = self.req("POST", "/api/fern/hallo",
                              {"spiel": "bingo", "name": "Neu", "raum": raum})
        self.assertEqual(status, 409)
        status, d = self.req("POST", "/api/fern/hallo",
                             {"spiel": "memory", "name": "Eule", "raum": raum})
        self.assertEqual(status, 200)
        self.assertNotEqual(d["pid"], pid)
        status, d = self.req("POST", "/api/fern/hallo",
                             {"spiel": "bingo", "name": "Eule", "raum": raum + "-g02"})
        self.assertEqual(status, 200)
        self.assertNotEqual(d["pid"], pid)

    def test_taste_nur_registriert(self):
        # Audit 2, Befund 3: unbekannte pids duerfen keine Tastendrücke senden
        status, d = self.req("POST", "/api/fern/taste",
                             {"spiel": "bingo", "name": "Fremder", "pid": "angreifer123", "taste": "buzz"})
        self.assertEqual(status, 403)
        self.assertFalse(d["ok"])

    def test_registrierter_name_und_genaue_tasten(self):
        raum = "namenstest"
        status, d = self.req("POST", "/api/fern/hallo",
                             {"spiel": "bingo", "name": "Fynn", "raum": raum})
        self.assertEqual(status, 200)
        pid = d["pid"]
        s = server.fern_schluessel(raum, "bingo")
        q = queue.Queue()
        s["clients"].append((q, "bildschirm"))
        try:
            status, _d = self.req("POST", "/api/fern/taste",
                                  {"spiel": "bingo", "pid": pid, "name": "Admin",
                                   "taste": "buzz", "raum": raum})
            self.assertEqual(status, 200)
            self.assertEqual(q.get_nowait()["name"], "Fynn")
        finally:
            s["clients"].remove((q, "bildschirm"))
        for spiel, taste in (("memory", "karte:999999"), ("sortierspiel", "korb:beliebig")):
            status, _d = self.req("POST", "/api/fern/taste",
                                  {"spiel": spiel, "pid": pid, "taste": taste, "raum": raum})
            self.assertEqual(status, 403)
        status, _d = self.req("POST", "/api/fern/hallo", {"spiel": "unbekannt", "raum": raum})
        self.assertEqual(status, 400)

    def test_zustand_nur_admin(self):
        status, _ = self.req("POST", "/api/fern/zustand",
                             {"spiel": "bingo", "zustand": {"phase": "spiel"}})
        self.assertEqual(status, 403)
        status, d = self.req("POST", "/api/fern/zustand",
                             {"spiel": "bingo", "zustand": {"phase": "spiel"}}, admin=ADMIN)
        self.assertEqual(status, 200)

    def test_sse_unbenannte_events(self):
        # Roh-Socket: erste Zeile muss "data:" sein (sonst feuert onmessage nie, #1)
        server.raum_reservieren("sse", "test-owner", legacy=True)
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        s.sendall(("GET /api/quiz/events?raum=sse&rolle=pad&code=%s HTTP/1.1\r\n"
                   "Host: 127.0.0.1\r\n\r\n" % CODE).encode())
        daten = b""
        while b"\n\n" not in daten and len(daten) < 65536:
            chunk = s.recv(4096)
            if not chunk:
                break
            daten += chunk
        s.close()
        body = daten.split(b"\r\n\r\n", 1)[1]
        erste = body.split(b"\n", 1)[0]
        self.assertTrue(erste.startswith(b"data:"), "SSE muss unbenannt sein: %r" % erste[:40])
        self.assertNotIn(b"event:", body[:200])


class TestZRateLimit(ApiBasis):
    """Muss alphabetisch zuletzt laufen (Z...): sammelt Fehlversuche auf derselben IP."""

    def test_brute_force_sperre(self):
        # Audit 2, Befund 5: nach FEHL_MAX Fehlversuchen 429, auch fuer korrekten Code.
        # Vorherige Tests haben bereits ~2 Fehlversuche auf 127.0.0.1 gesammelt.
        falsch = "0000" if CODE != "0000" else "9999"
        # Von einer Adresse mit zuletzt richtigem Code sind Tippfehler einer Klasse normal.
        for _ in range(server.FEHL_MAX + 2):
            self.assertEqual(self.req("GET", "/api/quiz/state", code=falsch)[0], 403)
        self.assertEqual(self.req("GET", "/api/quiz/state")[0], 200)
        server._bekannt.clear()
        server._failed.clear()
        statuses = []
        for _ in range(12):
            status, _ = self.req("GET", "/api/quiz/state", code=falsch)
            statuses.append(status)
        self.assertIn(429, statuses, "keine Sperre nach vielen Fehlversuchen: %s" % statuses)
        # Auch der korrekte Code wird waehrend der Sperre abgelehnt
        status, _ = self.req("GET", "/api/quiz/state", code=CODE)
        self.assertEqual(status, 429)


if __name__ == "__main__":
    unittest.main(verbosity=2)
