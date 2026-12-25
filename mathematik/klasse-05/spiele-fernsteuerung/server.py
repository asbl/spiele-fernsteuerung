#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fernsteuer-Server fuer die Mathe-Klassenspiele (Klasse 5) — nur Standardbibliothek.

Start:  python3 server.py [port]        (Standard-Port: 8000)

Sicherheit/Rollen (serverseitig durchgesetzt):
  - Beitrittscode: sechsstellig pro reserviertem Raum; der globale vierstellige FERN_CODE gilt
    nur fuer ausdrucklich als legacy freigegebene gemeinsame Raeume und Lehrerzugriffe.
  - Admin-Token (FERN_ADMIN oder zufällig): Lehrer-Seiten, Spiel-HTML mit Lösungen,
    Steuerung und Bildschirm-Rolle. Der Schülercode allein liefert niemals Admin-Rechte.
    Der Client tauscht ein Token aus dem URL-Fragment per POST /api/admin/session in eine
    Sitzung (HttpOnly-Cookie, 8 Stunden, an eine Lehrkraft gebunden). Das Admin-Token selbst steht
    nie in einem Cookie; Query-Admin ist nur für lokale Altlinks optional (FERN_ALLOW_QUERY_ADMIN).
  - Online-Betrieb: FERN_BASE_PATH (z. B. /spiele), FERN_TRUST_PROXY=1 mit nginx X-Real-IP,
    FERN_COOKIE_SECURE=1, FERN_ALLOW_QUERY_ADMIN=0, FERN_REQUIRE_OWNER=1 und
    FERN_ALLOWED_ORIGINS setzen.
  - Schueler-Pads duerfen nur: hallo, antworten, abstimmen, Tipp, Buzzer bzw.
    spiel-spezifische Tasten (Weissliste PAD_ERLAUBT, s.u.).

Raeume: jedes Spiel/Quiz laeuft pro reserviertem Raum (?raum=..., Default "klasse") mit
vollstaendig getrenntem Zustand. Der Broker reserviert online ueber /api/raum/reservieren.
Nur im lokalen Modus ohne FERN_REQUIRE_OWNER duerfen authentifizierte Admins Raeume initialisieren.

Web-Auslieferung: nur die Spieldateien (Allowlist), keine Unterrichtsdateien,
keine fragendatei (Fragen+Loesungen bleiben serverseitig).

SSE: unbenannte Events (nur "data:"), damit clientseitiges es.onmessage feuert.
"""

import ipaddress
import json
import os
import queue
import random
import re
import secrets
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote, urlencode

import gipfel
import plugin

BASE = os.path.dirname(os.path.abspath(__file__))    # .../klasse-05/spiele-fernsteuerung
WEBROOT = os.path.dirname(BASE)                      # .../klasse-05
PORT = int(os.environ.get("PORT", "8000"))


def _env_bool(name, default=False):
    roh = os.environ.get(name)
    if roh is None:
        return default
    return roh.strip().lower() in ("1", "true", "yes", "on")


CODE = os.environ.get("FERN_CODE") or "%04d" % secrets.randbelow(10000)
ADMIN = os.environ.get("FERN_ADMIN") or secrets.token_hex(32)
if not re.fullmatch(r"[0-9]{4}", CODE):
    raise ValueError("FERN_CODE muss vierstellig sein")
if len(ADMIN) < 32:
    raise ValueError("FERN_ADMIN muss mindestens 32 Zeichen lang sein")
BASE_PATH = os.environ.get("FERN_BASE_PATH", "").strip().rstrip("/")
if BASE_PATH and not BASE_PATH.startswith("/"):
    BASE_PATH = "/" + BASE_PATH
if not re.fullmatch(r"(/[A-Za-z0-9._-]+)*", BASE_PATH):
    raise ValueError("FERN_BASE_PATH ist ungueltig")
PUBLIC_ENTRY = os.environ.get("FERN_PUBLIC_ENTRY", "").strip()
if PUBLIC_ENTRY and not re.fullmatch(r"(https://[A-Za-z0-9.-]+)?/(?!/)[^\s]*", PUBLIC_ENTRY):
    raise ValueError("FERN_PUBLIC_ENTRY muss ein lokaler Pfad oder eine https-Adresse sein")
TRUST_PROXY = _env_bool("FERN_TRUST_PROXY")
COOKIE_SECURE = _env_bool("FERN_COOKIE_SECURE")
ALLOW_QUERY_ADMIN = _env_bool("FERN_ALLOW_QUERY_ADMIN", True)  # Online: ausdrücklich 0
ALLOWED_ORIGINS = tuple(o.strip() for o in os.environ.get("FERN_ALLOWED_ORIGINS", "*").split(",") if o.strip())
MAX_BODY = int(os.environ.get("FERN_MAX_BODY", "65536"))
MAX_RAUME = int(os.environ.get("FERN_MAX_RAUME", "128"))
MAX_RAUME_PRO_OWNER = int(os.environ.get("FERN_MAX_RAUME_PRO_OWNER", "48"))
MAX_SPIELER = int(os.environ.get("FERN_MAX_SPIELER", "128"))
MAX_CLIENTS = int(os.environ.get("FERN_MAX_CLIENTS", "256"))
SSE_QUEUE_MAX = int(os.environ.get("FERN_SSE_QUEUE_MAX", "128"))
RAUM_TTL_S = int(os.environ.get("FERN_RAUM_TTL_S", "7200"))
REQUIRE_OWNER = _env_bool("FERN_REQUIRE_OWNER")
# Plugin-API classroom.plugin/1 (Classroom-Marketplace, siehe plugin.py).
# Leer = Plugin-API deaktiviert; der bisherige Broker-Betrieb bleibt davon unberührt.
PLUGIN_TOKEN = os.environ.get("FERN_PLUGIN_TOKEN", "")
PLUGIN_BASE_URL = os.environ.get("FERN_PLUGIN_BASE_URL", "").strip().rstrip("/")
PLUGIN_NAME = os.environ.get("FERN_PLUGIN_NAME", "Live-Spiele")
PLUGIN_MAX_GRUPPEN = 32  # wie MAX_GRUPPEN des Classroom-Brokers
TICKETS = plugin.TicketStore()
RAUM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
OWNER_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
PID_RE = re.compile(r"[0-9a-f]{32}")
API_VERSION = 4

# Nur diese Dateien sind oeffentlich. Lösungen, Servercode, Doku und Build-Artefakte nicht.
PUBLIC_FILES = frozenset({
    "spiele-fernsteuerung/index.html", "spiele-fernsteuerung/quiz.html",
    "spiele-fernsteuerung/pad.html", "spiele-fernsteuerung/fern-client.js",
})

SPIELE = {
    "bingo": "potenzen/besondere-zahlen-spiele/bingo.html",
    "wer-bin-ich": "potenzen/besondere-zahlen-spiele/wer-bin-ich.html",
    "sortierspiel": "potenzen/besondere-zahlen-spiele/sortierspiel.html",
    "memory": "potenzen/besondere-zahlen-spiele/mathe-memory.html",
    "scoreboard": "potenzen/besondere-zahlen-spiele/turnier-scoreboard.html",
}
PUBLIC_FILES = PUBLIC_FILES.union(SPIELE.values())
EIGENE_SPIELE = ("quiz", "gipfel")   # Zustand auf dem Server statt im Beamer-Browser
# Ohne Code abrufbar: Programm und Gestaltung, keine Aufgaben.
STATISCH = frozenset({"fern-client.js", "classroom-test.js", "classroom-test.css", "gipfel.css"})

# welche Tasten ein Schueler-Pad pro Spiel senden darf (alles andere wird serverseitig abgelehnt)
PAD_ERLAUBT = {
    "bingo": lambda t: t == "buzz",
    "wer-bin-ich": lambda t: t == "buzz",
    "sortierspiel": lambda t: t in {"korb:zweierpotenz", "korb:quadrat", "korb:dreieck",
                                      "korb:rechteck", "korb:andere"},
    "memory": lambda t: bool(re.fullmatch(r"karte:([0-9]|1[0-5])", t)),
    "scoreboard": lambda t: False,  # Anzeige read-only; Punkte gibt die Lehrkraft ein
}

with open(os.path.join(BASE, "fragen.json"), encoding="utf-8") as f:
    FRAGEN = json.load(f)
GESCH = FRAGEN.get("geschichte", {})
KNOTEN = GESCH.get("knoten", {})

HOCH = {"0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵", "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹"}


def hoch(n):
    return "".join(HOCH[z] for z in str(n))


# ---------------------------------------------------------------- Fragengeneratoren (#19, #20)

def _opt(rng, wert, stoerer):
    """4 distincte, positive Optionen bauen (Audit 2, Befund 4: keine negativen/Null-Optionen)."""
    opts = {wert}
    for s in stoerer:
        if isinstance(s, (int, float)) and s > 0 and int(s) != wert:
            opts.add(int(s))
        if len(opts) >= 4:
            break
    for k in (wert + 1, wert - 1, wert + 2, wert - 2, wert + 10, wert - 10,
              wert * 2, max(1, wert // 2), wert + 100):
        if len(opts) >= 4:
            break
        if k > 0 and k != wert:
            opts.add(k)
    while len(opts) < 4:  # letzter Fallback: positive Zufallswerte
        opts.add(rng.randint(1, max(2, wert + 20)))
    liste = list(opts)
    rng.shuffle(liste)
    return [str(o) for o in liste], liste.index(wert)


def gen_mult25(rng):
    b = rng.randint(12, 48)
    w = 25 * b
    o, r = _opt(rng, w, [w + 25, w - 25, 10 * b])
    return {"frage": "Rechne geschickt: 25 · %d = ?" % b, "optionen": o, "richtig": r, "loesung_wert": w,
            "stufe": 2, "zeit": 20, "gen": True,
            "tipp": "25 · 4 = 100 — rechne 100 · %d : 4." % b,
            "story": "Die Brücke braucht 25 Steine à %d kg." % b}


def gen_div(rng):
    b = rng.randint(3, 99)
    m = rng.randint(12, 98)
    o, r = _opt(rng, m, [m + 1, m - 1, m * 10])
    return {"frage": "%d : %d = ?" % (b * m, b), "optionen": o, "richtig": r, "loesung_wert": m,
            "stufe": 1, "zeit": 20, "gen": True, "tipp": "Überlege: %d · ? = %d" % (b, b * m),
            "story": "So viele Kisten passen auf den Wagen."}


def gen_addsub(rng):
    a = rng.randint(120, 980)
    b = rng.randint(120, 980)
    if rng.random() < 0.5 and a > b:
        w, op = a - b, "−"
    else:
        w, op = a + b, "+"
    o, r = _opt(rng, w, [w + 1, w - 1, w + 10])
    return {"frage": "%d %s %d = ?" % (a, op, b), "optionen": o, "richtig": r, "loesung_wert": w,
            "stufe": 1, "zeit": 20, "gen": True, "tipp": "Rechne stellenweise.",
            "story": "So viele Zuschauer sind heute im Stadion."}


def gen_potenz(rng):
    base = rng.choice([2, 3, 4, 5, 6, 7, 8, 9])
    exp = rng.randint(2, 4)
    while base ** exp > 9999 and exp > 2:
        exp -= 1
    w = base ** exp
    o, r = _opt(rng, w, [base * exp, base + exp, w + base])
    return {"frage": "Berechne: %d%s = ?" % (base, hoch(exp)), "optionen": o, "richtig": r, "loesung_wert": w,
            "stufe": 2, "zeit": 20, "gen": True,
            "tipp": "Die Hochzahl %d sagt: die %d kommt %d-mal als Faktor vor." % (exp, base, exp),
            "story": "Ein Kristall verdoppelt/verdreifacht sich pro Stufe."}


def gen_quadrat(rng):
    n = rng.randint(4, 15)
    w = n * n
    o, r = _opt(rng, w, [(n + 1) ** 2, (n - 1) ** 2, 2 * n])
    return {"frage": "%d² = ?" % n, "optionen": o, "richtig": r, "loesung_wert": w,
            "stufe": 1, "zeit": 15, "gen": True, "tipp": "%d · %d" % (n, n),
            "story": "Eine quadratische Platte hat %d m Seitenlänge — wie groß ist die Fläche?" % n}


def gen_zehner(rng):
    k = rng.randint(2, 6)
    w = 10 ** k
    o, r = _opt(rng, w, [10 * k, 10 ** (k - 1), 10 ** min(k + 1, 9)])
    return {"frage": "10%s als normale Zahl geschrieben = ?" % hoch(k), "optionen": o, "richtig": r,
            "loesung_wert": w, "stufe": 1, "zeit": 15, "gen": True,
            "tipp": "10² = 100 — jede weitere Hochzahl hängt eine Null an.",
            "story": "So viele Millimeter sind %d Meter." % (w // 1000)}


def gen_pvs(rng):
    a = rng.randint(2, 9)
    b = rng.randint(3, 12)
    c = rng.randint(2, 9)
    w = a + b * c
    o, r = _opt(rng, w, [(a + b) * c, a + b + c, b * c])
    return {"frage": "%d + %d · %d = ?" % (a, b, c), "optionen": o, "richtig": r, "loesung_wert": w,
            "stufe": 2, "zeit": 20, "gen": True, "tipp": "Punkt vor Strich: erst %d · %d rechnen." % (b, c),
            "story": "Am Schloss zählt ihr die Ziegelreihen mit."}


def gen_klammer(rng):
    a = rng.randint(9, 20)
    b = rng.randint(2, a - 1)
    c = rng.randint(2, 9)
    w = (a - b) * c
    o, r = _opt(rng, w, [a - b * c, (a - b) + c, a - b + c])
    return {"frage": "(%d − %d) · %d = ?" % (a, b, c), "optionen": o, "richtig": r, "loesung_wert": w,
            "stufe": 2, "zeit": 20, "gen": True, "tipp": "Klammern zuerst: (%d − %d) = %d." % (a, b, a - b),
            "story": "Ein Korb fasst (a−b) Reihen à c Stück."}


def gen_distrib(rng):
    a = rng.randint(3, 9)
    b = rng.randint(6, 15)
    c = rng.randint(2, 7)
    o, r = _opt(rng, c, [b, a, c + 1])
    return {"frage": "%d · %d = %d·%d + %d·?" % (a, b, a, b - c, a), "optionen": o, "richtig": r,
            "loesung_wert": c, "stufe": 3, "zeit": 25, "gen": True,
            "tipp": "Ausklammern: %d und ? müssen zusammen %d ergeben." % (b - c, b),
            "story": "Der Händler rechnet geschickt mit Bündeln."}


def gen_ausklammern_div(rng):
    x = rng.randint(3, 9)
    u = rng.randint(3, 9)
    v = rng.randint(3, 9)
    p, q = x * u, x * v
    w = u + v
    o, r = _opt(rng, w, [p // x + q, u * v, p + q])
    return {"frage": "%d : %d + %d : %d = ?" % (p, x, q, x), "optionen": o, "richtig": r, "loesung_wert": w,
            "stufe": 3, "zeit": 25, "gen": True,
            "tipp": "Ausklammern: (%d + %d) : %d." % (p, q, x),
            "story": "Zwei Körbe mit je %d Reihen à %d Stück werden geteilt." % (u, x)}


def gen_auswaehlen(rng):
    # eine Zahl aus einer Familie, drei Ablenkungen — 4 Optionen
    familie = rng.choice(["quadrat", "zweier", "dreieck"])
    def ist(n):
        if familie == "quadrat":
            s = int(n ** 0.5)
            return s * s == n
        if familie == "zweier":
            return n >= 1 and (n & (n - 1)) == 0
        k = int((8 * n + 1) ** 0.5 - 1) // 2
        return k * (k + 1) // 2 == n
    zahlen = [n for n in range(2, 101) if ist(n)]
    andere = [n for n in range(2, 101) if not ist(n)]
    w = rng.choice(zahlen)
    ab = rng.sample(andere, 3)
    o, r = _opt(rng, w, ab)
    namen = {"quadrat": "Quadratzahl", "zweier": "Zweierpotenz", "dreieck": "Dreieckzahl"}
    return {"frage": "Welche Zahl ist eine %s?" % namen[familie], "optionen": o, "richtig": r,
            "loesung_wert": w, "stufe": 2, "zeit": 20, "gen": True,
            "tipp": "Prüfe die Kandidaten mit einer kleinen Rechnung.",
            "story": "Am Wegweiser steht eine Zahl aus einer besonderen Familie."}


GENERATOREN = {
    "grundrechenarten": [gen_mult25, gen_div, gen_addsub, gen_auswaehlen],
    "potenzen": [gen_potenz, gen_quadrat, gen_zehner, gen_auswaehlen],
    "rechengesetze": [gen_pvs, gen_klammer, gen_distrib, gen_ausklammern_div, gen_auswaehlen],
}

# ---------------------------------------------------------------- Zustand

lock = threading.RLock()
quiz = {}    # raum -> Zustand
fern = {}    # (raum, spiel) -> {"zustand":, "spieler": {pid: {"name","last"}}, "clients": [...]}
quiz_clients = []  # (queue, rolle, raum)
gipfel_spiele = {}   # raum -> Zustand (gipfel.py)
gipfel_clients = []  # (queue, rolle, raum, pid)
raum_rechte = {}  # raum -> {"code", "owner", "legacy", "last_active"}


SITZUNG_S = 8 * 3600
sitzungen = {}  # Token aus dem Cookie -> {"owner", "bis"}


def gleich(a, b):
    """Vergleich in konstanter Zeit; Bytes, weil compare_digest Text mit Umlauten ablehnt."""
    return secrets.compare_digest(str(a).encode("utf-8", "surrogatepass"), str(b).encode("utf-8"))


def sitzung_anlegen(owner):
    """Zufällige Sitzung einer Lehrkraft. Ohne Owner nur im lokalen Betrieb."""
    jetzt = time.time()
    with lock:
        for token in [t for t, s in sitzungen.items() if s["bis"] <= jetzt]:
            del sitzungen[token]
        while len(sitzungen) >= 2000:
            del sitzungen[min(sitzungen, key=lambda t: sitzungen[t]["bis"])]
        token = secrets.token_urlsafe(32)
        sitzungen[token] = {"owner": owner, "bis": jetzt + SITZUNG_S}
    return token


class EingabeFehler(Exception):
    pass


class LimitError(Exception):
    pass


class RaumKonflikt(Exception):
    pass


def neu_quiz_state():
    return {
        "phase": "lobby",  # lobby | story | question | feedback | end
        "last_active": time.time(),
        "knoten_id": None, "knoten": None,
        "schluessel": 0, "schluessel_gesamt": int(GESCH.get("schluessel_gesamt", 3)),
        "schluessel_gewonnen": set(),
        "umweg_aktiv": False,
        "qid": 0, "frage": None, "frage_thema": None, "used": [],
        "deadline": 0.0, "zeitdruck": True,
        "antworten": {}, "hilfe": set(), "stimmen": {},
        "spieler": {},  # pid -> {"name", "punkte", "last"}
        "themen_aktiv": None, "stufen_aktiv": None,
        "umweg_verbraucht": set(),
    }


def raum_reservieren(raum, owner, legacy=False):
    """Legt einen Raum mit eigenem Schülercode an; wiederholte Reservierung ist idempotent."""
    with lock:
        if not RAUM_RE.fullmatch(raum):
            raise EingabeFehler("Raumname: 1–40 Zeichen, nur Buchstaben, Ziffern, _ und -")
        if not OWNER_RE.fullmatch(owner):
            raise EingabeFehler("Owner-ID fehlt oder ist ungueltig")
        jetzt = time.time()
        rechte = raum_rechte.get(raum)
        if rechte and rechte["owner"] != owner:
            raise RaumKonflikt("Raum ist bereits einer anderen Lehrkraft zugeordnet")
        if rechte is None:
            if len(raum_rechte) >= MAX_RAUME:
                raise LimitError("zu viele aktive Raeume")
            if sum(r["owner"] == owner for r in raum_rechte.values()) >= MAX_RAUME_PRO_OWNER:
                raise LimitError("zu viele aktive Raeume fuer diese Lehrkraft")
            rechte = {"code": "%06d" % secrets.randbelow(1000000), "owner": owner,
                      "legacy": bool(legacy), "last_active": jetzt}
            raum_rechte[raum] = rechte
        rechte["legacy"] = bool(legacy)
        rechte["last_active"] = jetzt
        return dict(rechte)


def admin_raum_sicherstellen(raum, owner=""):
    """Nur lokaler Kompatibilitätsmodus: Admins dürfen Räume initialisieren, Schüler nie."""
    if REQUIRE_OWNER:
        return
    with lock:
        fehlt = raum not in raum_rechte
    if fehlt:
        try:
            raum_reservieren(raum, owner or "lokal", legacy=True)
        except RaumKonflikt:
            # Ein paralleler Admin hat den Raum bereits angelegt; Owner-Zwang ist hier aus.
            pass


def qraum(raum):
    with lock:
        if raum not in raum_rechte:
            raise EingabeFehler("Raum ist nicht reserviert")
        if raum not in quiz and len(quiz) >= MAX_RAUME:
            raise LimitError("zu viele aktive Raeume")
        st = quiz.setdefault(raum, neu_quiz_state())
        st["last_active"] = time.time()
        raum_rechte[raum]["last_active"] = st["last_active"]
        return st


def verbindungen():
    return len(quiz_clients) + len(gipfel_clients) + sum(len(s["clients"]) for s in fern.values())


def gipfel_vorbereiten(raum, kopfuebung):
    """Neue Kopfübung für den Raum. Verbundene Geräte bleiben angemeldet."""
    with lock:
        alt = gipfel_spiele.get(raum)
        st = gipfel_spiele[raum] = gipfel.neu(kopfuebung, alt["spieler"] if alt else None)
        st["stand"] = alt["stand"] + 1 if alt else 0
        raum_rechte[raum]["last_active"] = st["last_active"]
        gipfel_broadcast(raum)


def gipfel_raum(raum):
    with lock:
        st = gipfel_spiele.get(raum)
        if raum not in raum_rechte or st is None:
            raise EingabeFehler("In diesem Raum läuft keine Kopfübung")
        st["last_active"] = raum_rechte[raum]["last_active"] = time.time()
        return st


def gipfel_zustand(st, raum, rolle, pid=None):
    verbunden = len({p for _q, _r, r, p in gipfel_clients if r == raum and p in st["spieler"]})
    s = gipfel.zustand(st, rolle, pid, verbunden)
    s["raum"] = raum
    if rolle == "bildschirm":
        s["beitritt_code"] = raum_rechte[raum]["code"]
    return s


def gipfel_broadcast(raum):
    with lock:
        st = gipfel_spiele.get(raum)
        for q, rolle, r, pid in list(gipfel_clients):
            if st and r == raum:
                queue_event(q, gipfel_zustand(st, raum, rolle, pid))


def fern_schluessel(raum, spiel):
    with lock:
        if raum not in raum_rechte:
            raise EingabeFehler("Raum ist nicht reserviert")
        key = (raum, spiel)
        if key not in fern and len(fern) >= MAX_RAUME * max(1, len(SPIELE)):
            raise LimitError("zu viele aktive Spielraeume")
        s = fern.setdefault(key, {"zustand": None, "spieler": {}, "clients": [],
                                  "last_active": time.time()})
        s["last_active"] = time.time()
        raum_rechte[raum]["last_active"] = s["last_active"]
        return s


def queue_event(q, event):
    """Nie unter dem globalen Lock blockieren; bei Vollstand zählt der neueste Stand."""
    try:
        q.put_nowait(event)
    except queue.Full:
        try:
            q.get_nowait()
        except queue.Empty:
            pass
        try:
            q.put_nowait(event)
        except queue.Full:
            pass


def pad_taste_erlaubt(spiel, taste):
    f = PAD_ERLAUBT.get(spiel)
    return bool(f and f(taste))


def ist_teilnehmer(eintrag):
    return bool(eintrag) and eintrag.get("rolle", "spieler") in ("spieler", "kandidat")


def teilnehmer(st):
    return {pid: eintrag for pid, eintrag in st["spieler"].items() if ist_teilnehmer(eintrag)}


def anmelde_fehler(spieler, name, pid, rolle="spieler"):
    """Eindeutige Teilnehmernamen; Bildschirmnamen und korrigierbare Pseudonyme getrennt."""
    if rolle not in ("spieler", "bildschirm", "kandidat"):
        return "unbekannte Rolle"
    if PID_RE.fullmatch(pid) and pid in spieler:
        if spieler[pid].get("rolle", "spieler") != rolle:
            return "Rolle kann nicht geaendert werden"
        if rolle == "bildschirm":
            return ""
        if any(p != pid and ist_teilnehmer(v) and v["name"].casefold() == name.casefold()
               for p, v in spieler.items()):
            return "Pseudonym ist in diesem Raum und Spiel bereits vergeben"
        return ""
    if rolle != "bildschirm" and any(ist_teilnehmer(v) and v["name"].casefold() == name.casefold()
                                     for v in spieler.values()):
        return "Pseudonym ist in diesem Raum und Spiel bereits vergeben"
    return ""


# ---------------------------------------------------------------- Quiz-Logik

def akt_themen(st):
    if st["themen_aktiv"]:
        return [t for t in st["themen_aktiv"] if t in FRAGEN["themen"]] or list(FRAGEN["themen"])
    return list(FRAGEN["themen"])


def frage_ziehen(st, thema):
    rng = random.Random()
    stufen = st["stufen_aktiv"]
    aktiv = akt_themen(st)
    if aktiv and thema not in aktiv:
        thema = rng.choice(aktiv)  # Audit 2, Befund 2: deaktiviertes Knoten-Thema nicht ziehen
    hand = [f for f in FRAGEN["themen"][thema]["fragen"]
            if f["frage"] not in st["used"] and (not stufen or f.get("stufe", 2) in stufen)]
    if hand:
        f = dict(rng.choice(hand))
    else:
        gens = GENERATOREN.get(thema) or sum(GENERATOREN.values(), [])
        f = None
        for _ in range(80):
            g = dict(rng.choice(gens)(rng))
            if g["frage"] in st["used"]:
                continue
            if stufen and g.get("stufe", 2) not in stufen:
                continue
            f = g
            break
        if f is None:
            f = dict(gens[0](rng))
    st["used"].append(f["frage"])
    f["_thema"] = thema  # tatsaechlich gezogenes Thema (fuer Anzeige/Filter-Nachweis)
    return f


def knoten_wahl(st):
    """Aktuelle Wahlmoeglichkeiten des Knotens (bei wahl_pfade dynamisch)."""
    kn = st["knoten"]
    if not kn:
        return []
    if kn.get("typ") == "wahl":
        return [{"label": w["label"], "ziel": w["ziel"]} for w in kn.get("wahl", [])]
    if kn.get("typ") == "wahl_pfade":
        out = []
        for pid_ in kn.get("pfade", []):
            if pid_ not in st["schluessel_gewonnen"] and pid_ in KNOTEN:
                out.append({"label": KNOTEN[pid_].get("label", pid_), "ziel": pid_})
        # Audit 2, Befund 9: Abkuerzung zum Schloss klar als schluessel-verlierend kennzeichnen
        label = kn.get("label_schloss", "Weiter")
        if out:
            label = kn.get("label_schloss_abkuerzung", label)
        out.append({"label": label, "ziel": kn.get("ziel_schloss")})
        return out
    return []


def zu_feedback(st):
    f = st["frage"]
    richtig = f["richtig"] if f else -1
    for pid, a in st["antworten"].items():
        ok = f is not None and a["wahl"] == richtig
        a["richtig"] = ok
        if ok:
            if a.get("hilfe"):
                a["punkte"] = 50
            else:
                a["punkte"] = 100
                if st["zeitdruck"] and st["deadline"]:
                    rest = max(0.0, st["deadline"] - a["t"])
                    zeit = float(f.get("zeit", 20))
                    a["punkte"] += min(20, int(round(20 * rest / zeit)))
        else:
            a["punkte"] = 0
        sp = st["spieler"].get(pid)
        if sp is not None:  # keine geloeschte/unbekannte pid wieder als Spielername reaktivieren
            sp["punkte"] += a["punkte"]
            sp["last"] = time.time()
    st["phase"] = "feedback"


def naechster_knoten(st):
    kn = st["knoten"]
    if not kn:
        st["phase"] = "end"
        return
    if kn.get("typ") == "ende":
        st["phase"] = "end"
        return
    if kn.get("typ") == "frage":
        any_ok = any(a.get("richtig") for a in st["antworten"].values())
        if any_ok:
            if kn.get("schluessel") and st["knoten_id"] not in st["schluessel_gewonnen"]:
                st["schluessel_gewonnen"].add(st["knoten_id"])
                st["schluessel"] += 1
            nxt = kn.get("next")
            st["umweg_aktiv"] = False
        elif not st["umweg_aktiv"] and st["knoten_id"] not in st["umweg_verbraucht"]:
            st["umweg_verbraucht"].add(st["knoten_id"])
            st["umweg_aktiv"] = True
            nxt = st["knoten_id"]  # Umweg: gleiche Station, zweite Aufgabe
        else:
            nxt = kn.get("next")
            st["umweg_aktiv"] = False
        st["knoten_id"] = nxt
        st["knoten"] = KNOTEN.get(nxt)
        st["stimmen"] = {}
        st["phase"] = "story"
        return
    st["phase"] = "story"


def frage_starten(st):
    kn = st["knoten"]
    thema = kn.get("thema") if kn else None
    if thema not in FRAGEN["themen"]:
        thema = random.choice(akt_themen(st))
    st["frage"] = frage_ziehen(st, thema)
    st["qid"] += 1
    st["frage_thema"] = st["frage"].get("_thema")
    st["antworten"] = {}
    st["hilfe"] = set()
    st["phase"] = "question"
    if st["zeitdruck"]:
        st["deadline"] = time.time() + float(st["frage"].get("zeit", 20))
    else:
        st["deadline"] = 0.0


def quiz_zustand(st, rolle, pid=None, raum=None):
    spieler = teilnehmer(st)
    s = {
        "art": "state",
        "phase": st["phase"],
        "raum": raum,
        "serverNow": time.time() * 1000.0,
        "schluessel": st["schluessel"],
        "schluessel_gesamt": st["schluessel_gesamt"],
        "zeitdruck": st["zeitdruck"],
        "spieler": [{"name": v["name"], "punkte": v["punkte"]}
                    for p, v in sorted(spieler.items(), key=lambda kv: -kv[1]["punkte"])],
        "themen": {k: {"label": v.get("label", k)} for k, v in FRAGEN["themen"].items()},
    }
    kn = st["knoten"]
    if kn:
        eintrag = {"typ": kn.get("typ"), "text": kn.get("text", ""), "umweg": st["umweg_aktiv"]}
        wahl = knoten_wahl(st)
        if wahl:
            eintrag["wahl"] = []
            for i, w in enumerate(wahl):
                eintrag["wahl"].append({"label": w["label"], "stimmen": len(st["stimmen"].get(i, []))})
                if rolle == "bildschirm":
                    eintrag["wahl"][-1]["ziel"] = w["ziel"]
            eintrag["stimmen_own"] = next((i for i, ps in st["stimmen"].items() if pid in ps), -1)
        if kn.get("typ") == "frage":
            eintrag["erfolg_text"] = kn.get("erfolg_text", "")
            eintrag["umweg_text"] = kn.get("umweg_text", "")
            eintrag["thema"] = kn.get("thema")
        if kn.get("typ") == "ende":
            eintrag["erfolg"] = True
        s["knoten"] = eintrag
    if st["phase"] == "question" and st["frage"]:
        f = st["frage"]
        s["frage"] = {"frage": f["frage"], "optionen": f["optionen"], "zeit": float(f.get("zeit", 20)),
                      "story": f.get("story", ""),
                      "thema": st.get("frage_thema") or (st["knoten"].get("thema") if st["knoten"] else None)}
        if rolle == "bildschirm" or pid in st["hilfe"]:
            s["frage"]["tipp"] = f.get("tipp", "")
        s["qid"] = st["qid"]
        s["deadline"] = st["deadline"] * 1000.0 if st["deadline"] else 0.0
        s["beantwortet"] = len(st["antworten"])
        s["gesamt"] = len(spieler)
        s["hilfe_count"] = len(st["hilfe"])
        if rolle == "bildschirm":
            s["richtig"] = f["richtig"]
    elif st["phase"] == "feedback" and st["frage"]:
        f = st["frage"]
        counts = [0, 0, 0, 0]
        for a in st["antworten"].values():
            if 0 <= a["wahl"] <= 3:
                counts[a["wahl"]] += 1
        s["frage"] = {"frage": f["frage"], "optionen": f["optionen"]}
        s["anzahl"] = counts
        s["richtig"] = f["richtig"]  # nach Feedback oeffentlich
        s["beantwortet"] = len(st["antworten"])
        s["gesamt"] = len(spieler)
        s["umweg_aktiv"] = st["umweg_aktiv"]
    elif st["phase"] == "end":
        rang = sorted(spieler.items(), key=lambda kv: (-kv[1]["punkte"], kv[1]["name"]))
        s["rangliste"] = [{"name": v["name"], "punkte": v["punkte"]} for p, v in rang]  # keine pids nach aussen (Audit 2, Befund 3)
        s["erfolg"] = st["schluessel"] >= st["schluessel_gesamt"]
    if pid:
        sp = st["spieler"].get(pid)
        s["du"] = {"name": sp["name"], "punkte": sp["punkte"]} if sp else None
        if sp and sp.get("rolle") in ("bildschirm", "kandidat") and raum in raum_rechte:
            s["beitritt_code"] = raum_rechte[raum]["code"]
    return s


def quiz_broadcast(raum):
    with lock:
        st = quiz.get(raum)
        if not st:
            return
        for q, rolle, r in list(quiz_clients):
            if r != raum:
                continue
            try:
                queue_event(q, quiz_zustand(st, rolle, raum=raum))
            except Exception:
                pass


def quiz_control(action, data, raum):
    """Fuehrt eine Admin-Aktion aus. Rueckgabe: None (ok) oder Fehlertext."""
    with lock:
        st = qraum(raum)
        fehler = None
        if action == "reset":
            neu = neu_quiz_state()
            neu["spieler"] = st["spieler"]  # Punktestand der angemeldeten Geraete bleibt
            quiz[raum] = neu
        elif action == "start":
            neu = neu_quiz_state()
            neu["spieler"] = st["spieler"]
            neu["themen_aktiv"] = data.get("themen") or None
            neu["stufen_aktiv"] = data.get("stufen") or None
            neu["zeitdruck"] = bool(data.get("zeitdruck", True))
            neu["knoten_id"] = GESCH.get("start")
            neu["knoten"] = KNOTEN.get(neu["knoten_id"])
            neu["phase"] = "story"
            quiz[raum] = neu
            st = neu
        elif action == "choose":
            if st["phase"] == "story":
                ziel = str(data.get("ziel", ""))
                if ziel in KNOTEN:
                    st["knoten_id"] = ziel
                    st["knoten"] = KNOTEN[ziel]
                    st["stimmen"] = {}
                    st["phase"] = "story"
        elif action == "confirm":
            if st["phase"] == "story" and knoten_wahl(st):
                wahl = knoten_wahl(st)
                if not st["stimmen"]:
                    fehler = "Noch keine Stimmen abgegeben – bitte erst abstimmen lassen."
                else:
                    best = max(st["stimmen"].items(), key=lambda kv: len(kv[1]))[0]
                    if 0 <= best < len(wahl):
                        st["knoten_id"] = wahl[best]["ziel"]
                        st["knoten"] = KNOTEN.get(st["knoten_id"])
                        st["stimmen"] = {}
        elif action == "weiter":
            if st["phase"] == "story" and st["knoten"]:
                if st["knoten"].get("typ") == "frage":
                    frage_starten(st)
                elif st["knoten"].get("typ") == "ende":
                    st["phase"] = "end"
        elif action == "next":
            if st["phase"] == "feedback":
                naechster_knoten(st)
        elif action == "timeout":
            if st["phase"] == "question":
                zu_feedback(st)
        elif action == "end":
            st["phase"] = "end"
        if not fehler:
            quiz_broadcast(raum)
        return fehler


def ablauf_pruefen(jetzt):
    """Räumt inaktive pads und abgelaufene Räume auf; direkter Aufruf auch in Tests."""
    with lock:
        grenze = jetzt - 30
        geaendert = set()
        for raum, st in list(quiz.items()):
            # Während eines Spiels bleiben Punkte auch bei kurzzeitigem Funkloch erhalten.
            if st["phase"] == "lobby":
                for pid in [p for p, v in st["spieler"].items() if v["last"] < grenze]:
                    del st["spieler"][pid]
                    geaendert.add(raum)
            if (st["last_active"] < jetzt - RAUM_TTL_S
                    and not any(r == raum for _q, _rolle, r in quiz_clients)):
                del quiz[raum]  # Raum-TTL löscht Namen, Punkte und Verlauf vollständig
                geaendert.discard(raum)
        for raum, st in list(gipfel_spiele.items()):
            da = {pid for _q, _rolle, r, pid in gipfel_clients if r == raum}
            weg = [p for p, v in st["spieler"].items() if p not in da and v["last"] < grenze]
            if st["phase"] == "lobby" and weg:
                for pid in weg:
                    del st["spieler"][pid]
                gipfel_broadcast(raum)
            if st["last_active"] < jetzt - RAUM_TTL_S and not any(r == raum for _q, _rolle, r, _p in gipfel_clients):
                del gipfel_spiele[raum]
        for key, s in list(fern.items()):
            for pid in [p for p, v in s["spieler"].items() if v["last"] < grenze]:
                del s["spieler"][pid]
            if s["last_active"] < jetzt - RAUM_TTL_S and not s["clients"]:
                del fern[key]
        for raum, rechte in list(raum_rechte.items()):
            if (raum not in quiz and raum not in gipfel_spiele and not any(r == raum for r, _spiel in fern)
                    and rechte["last_active"] < jetzt - RAUM_TTL_S):
                del raum_rechte[raum]
        for ip, eintrag in list(_failed.items()):
            if jetzt - eintrag[1] > SPERR_S:
                del _failed[ip]
        for raum in geaendert:
            if raum in quiz:
                quiz_broadcast(raum)


def timer_schritt(jetzt, last_tick=0.0, last_prune=0.0):
    """Ein deterministischer Timer-Schritt; gibt die beiden Zeitmarken zurück."""
    with lock:
        for raum, st in list(quiz.items()):
            if st["phase"] == "question" and st["zeitdruck"] and st["deadline"] and jetzt >= st["deadline"]:
                zu_feedback(st)
                st["last_active"] = jetzt
                quiz_broadcast(raum)
        if jetzt - last_tick >= 1.0:
            last_tick = jetzt
            for raum, st in quiz.items():
                if st["phase"] == "question":
                    # Nur echte Client-Anfragen aktualisieren last_active; der Timer allein hält keinen Raum aktiv.
                    quiz_broadcast(raum)
        if jetzt - last_prune >= 5.0:
            last_prune = jetzt
            ablauf_pruefen(jetzt)
    return last_tick, last_prune


def timer_thread():
    last_tick = 0.0
    last_prune = 0.0
    while True:
        time.sleep(0.25)
        last_tick, last_prune = timer_schritt(time.time(), last_tick, last_prune)


# ---------------------------------------------------------------- HTTP-Handler

FEHL_MAX = 10   # Fehlversuche (falscher Code) pro IP bevor gesperrt wird
FEHL_MAX_BEKANNT = 60   # dasselbe für Adressen, von denen zuletzt ein Code stimmte (Schule hinter einer IP)
BEKANNT_S = 30 * 86400
SPERR_S = 60    # Sperrdauer in Sekunden
_failed = {}    # ip -> [anzahl, letzte_zeit]
_bekannt = {}   # ip -> letzte Anfrage mit richtigem Code


def _begrenzen(eintraege, zeit):
    """Speicher begrenzen: die ältesten Adressen zuerst vergessen."""
    if len(eintraege) > 5000:
        for ip in sorted(eintraege, key=lambda ip: zeit(eintraege[ip]))[:1000]:
            eintraege.pop(ip, None)


def _treffer(ip):
    with lock:
        _bekannt[ip] = time.time()
        _begrenzen(_bekannt, lambda t: t)


def _gesperrt(ip):
    e = _failed.get(ip)
    if not e:
        return False
    if time.time() - e[1] > SPERR_S:
        _failed.pop(ip, None)
        return False
    return e[0] >= (FEHL_MAX_BEKANNT if time.time() - _bekannt.get(ip, 0) < BEKANNT_S else FEHL_MAX)


def _fehlversuch(ip):
    with lock:
        e = _failed.setdefault(ip, [0, time.time()])
        if time.time() - e[1] > SPERR_S:
            e[0] = 0
        e[0] += 1
        e[1] = time.time()
        _begrenzen(_failed, lambda e: e[1])


MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".json": "application/json; charset=utf-8", ".md": "text/markdown; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}


class Handler(BaseHTTPRequestHandler):
    server_version = "SpieleFern/4.0"

    def log_message(self, *args):
        pass

    def _client_ip(self):
        if TRUST_PROXY:
            try:
                return str(ipaddress.ip_address(self.headers.get("X-Real-IP", "")))
            except ValueError:
                return "unbekannt"
        return self.client_address[0]

    def _origin_allowed(self, origin):
        return bool(origin) and ("*" in ALLOWED_ORIGINS or origin in ALLOWED_ORIGINS)

    def _cors(self):
        origin = self.headers.get("Origin", "")
        if self._origin_allowed(origin):
            self.send_header("Access-Control-Allow-Origin", "*" if "*" in ALLOWED_ORIGINS else origin)
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Code, X-Admin, X-Owner")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            if "*" not in ALLOWED_ORIGINS:
                self.send_header("Vary", "Origin")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")

    def _json(self, obj, code=200, extra_headers=None):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for name, wert in extra_headers or []:
            self.send_header(name, wert)
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, ziel):
        if re.search(r"[\r\n]", ziel):
            return self._json({"ok": False, "fehler": "ungueltiger Redirect"}, 400)
        self.send_response(302)
        self.send_header("Location", ziel)
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def do_OPTIONS(self):
        origin = self.headers.get("Origin", "")
        if urlparse(self.path).path.startswith("/api/") and self._origin_allowed(origin):
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self._cors()
            self.end_headers()
        else:
            self._json({"ok": False, "fehler": "Origin nicht erlaubt"}, 403)

    def _raum(self, params, data=None):
        raum = str((data or {}).get("raum") or params.get("raum", ["klasse"])[0])[:40]
        if not RAUM_RE.fullmatch(raum):
            raise EingabeFehler("Raumname: 1–40 Zeichen, nur Buchstaben, Ziffern, _ und -")
        return raum

    def _code_aus(self, params, data):
        return str(params.get("code", [None])[0] or (data or {}).get("code")
                   or self.headers.get("X-Code") or "")

    def _sitzung(self):
        """Gültige Sitzung aus dem Cookie oder None."""
        for teil in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = teil.strip().partition("=")
            if k == "fern_admin":
                with lock:
                    s = sitzungen.get(v)
                return s if s and s["bis"] > time.time() else None
        return None

    def _hauptzugang(self, params, data, allow_query=None):
        """Das Admin-Token selbst: Header, Body oder (nur lokal) Query, nie ein Cookie."""
        a = ((data or {}).get("admin") or self.headers.get("X-Admin") or "")
        if not a and (ALLOW_QUERY_ADMIN if allow_query is None else allow_query):
            a = params.get("admin", [None])[0] or ""
        return bool(ADMIN) and gleich(a, ADMIN)

    def _owner_aus(self, params, data):
        # Eine Sitzung handelt nur für ihre Lehrkraft, egal welche Owner-ID in der Adresse steht.
        s = None if self._hauptzugang(params, data) else self._sitzung()
        if s and s["owner"]:
            return s["owner"]
        return str((data or {}).get("owner") or params.get("owner", [None])[0]
                   or self.headers.get("X-Owner") or "")

    def _code_ok(self, params, data):
        ok = gleich(self._code_aus(params, data), CODE)
        (_treffer if ok else _fehlversuch)(self._client_ip())
        return ok

    def _api_code_ok(self, params, data, raum):
        code = self._code_aus(params, data)
        with lock:
            rechte = raum_rechte.get(raum)
        schueler_ok = bool(rechte) and (
            gleich(code, rechte["code"])
            or (rechte["legacy"] and gleich(code, CODE)))
        lehrer_ok = (gleich(code, CODE)
                     and self._admin_ok(params, data, raum=raum))
        ok = schueler_ok or lehrer_ok
        (_treffer if ok else _fehlversuch)(self._client_ip())
        return ok

    def _admin_ok(self, params, data, allow_query=None, raum=None):
        ok = self._hauptzugang(params, data, allow_query) or self._sitzung() is not None
        if ok and REQUIRE_OWNER and raum:
            with lock:
                rechte = raum_rechte.get(raum)
            ok = bool(rechte) and gleich(self._owner_aus(params, data), rechte["owner"])
        return ok

    def _admin_cookie(self, owner):
        teile = ["fern_admin=" + sitzung_anlegen(owner), "Path=" + (BASE_PATH or "/"),
                 "HttpOnly", "SameSite=Lax", "Max-Age=%d" % SITZUNG_S]
        if COOKIE_SECURE:
            teile.append("Secure")
        return "; ".join(teile)

    def _sse_begin(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self._cors()
        self.end_headers()

    def _sse_loop(self, q):
        try:
            while True:
                try:
                    ev = q.get(timeout=15)
                except queue.Empty:
                    self.wfile.write(b": ping\n\n")
                    self.wfile.flush()
                    continue
                # unbenanntes Event: feuert clientseitig es.onmessage
                self.wfile.write(b"data: " + json.dumps(ev, ensure_ascii=False).encode("utf-8") + b"\n\n")
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _datei(self, pfad, admin=False, mit_code=False):
        if not os.path.isfile(pfad):
            return self._json({"ok": False, "fehler": "nicht gefunden"}, 404)
        with open(pfad, "rb") as f:
            body = f.read()
        ext = os.path.splitext(pfad)[1].lower()
        if ext == ".html":
            werte = {"FERN_BASE_PATH": BASE_PATH}
            if mit_code:
                werte["FERN_CODE"] = CODE
            # Admin bleibt ausschließlich im HttpOnly-Cookie bzw. Header. Niemals ins HTML injizieren.
            inj = ("<script>" + "".join("window.%s=%s;" % (k, json.dumps(v))
                                        for k, v in werte.items()) + "</script>").encode("utf-8")
            body = body.replace(b"<head>", b"<head>" + inj, 1)
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(ext, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        if admin and ext == ".html" and not self._sitzung():
            params = parse_qs(urlparse(self.path).query)
            self.send_header("Set-Cookie", self._admin_cookie(self._owner_aus(params, None)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _datei_web(self, rel, admin=False):
        rel = unquote(rel)
        ziel = os.path.normpath(os.path.join(WEBROOT, rel))
        if ziel != WEBROOT and not ziel.startswith(WEBROOT + os.sep):
            return self._json({"ok": False, "fehler": "verboten"}, 403)
        relziel = os.path.relpath(ziel, WEBROOT).replace(os.sep, "/")
        if relziel not in PUBLIC_FILES:
            return self._json({"ok": False, "fehler": "nicht freigegeben"}, 403)
        return self._datei(ziel, admin=admin, mit_code=True)

    def _plugin_token_ok(self):
        """Plugin-API nur mit konfiguriertem Token: 404 wenn zu, 401 bei falschem Token."""
        if _gesperrt(self._client_ip()):
            self._json({"ok": False, "fehler": "zu viele Fehlversuche, bitte warten"}, 429)
            return False
        if not PLUGIN_TOKEN:
            self._json({"ok": False, "fehler": "nicht gefunden"}, 404)
            return False
        if not plugin.token_stimmt(self.headers.get("Authorization", ""), PLUGIN_TOKEN):
            _fehlversuch(self._client_ip())
            self._json({"ok": False, "fehler": "kein Plugin-Token"}, 401)
            return False
        return True

    def _plugin_status(self):
        if not self._plugin_token_ok():
            return
        with lock:
            reserviert = len(raum_rechte)
            aktiv = (sum(1 for st in quiz.values() if teilnehmer(st))
                     + sum(1 for st in gipfel_spiele.values() if st["spieler"])
                     + sum(1 for s in fern.values() if s.get("spieler")))
        return self._json(plugin.status_daten(PLUGIN_NAME, str(API_VERSION), reserviert, aktiv,
                                              sorted(SPIELE)))

    def _plugin_launch_einloesen(self, params):
        """Browser: Ticket einmal einlösen, Admin-Cookie setzen, Bereitschaftsseite zeigen."""
        if not PLUGIN_TOKEN:
            return self._json({"ok": False, "fehler": "nicht gefunden"}, 404)
        daten = TICKETS.einloesen(params.get("ticket", [""])[0])
        if not daten:
            return self._json({"ok": False, "fehler": "Ticket ungültig oder abgelaufen"}, 403)
        eintraege = []
        for eintrag in daten["raeume"]:
            raum, code, spiel = eintrag["raum"], eintrag["code"], eintrag["spiel"]
            # Lehrer-Links nutzen den globalen Code (wie der bisherige Broker),
            # Schüler-Pads den sechsstelligen Raumcode.
            lehrer_query = {"code": CODE, "raum": raum, "owner": daten["owner"]}
            if spiel in EIGENE_SPIELE:
                beamer = BASE_PATH + "/" + spiel + "?" + urlencode(lehrer_query)
                if eintrag.get("kandidat"):
                    beamer += "&kandidat=1"
            else:
                beamer = BASE_PATH + "/g/" + spiel + "?" + urlencode(lehrer_query)
            pad = BASE_PATH + "/pad?" + urlencode({"spiel": spiel, "code": code, "raum": raum})
            links = [("Spiel am Beamer öffnen", beamer), ("Schüler-Link (Pad)", pad)]
            for name in sorted(SPIELE):
                if name != spiel:
                    links.append(("Anderes Spiel: " + name,
                                  BASE_PATH + "/g/" + name + "?" + urlencode(lehrer_query)))
            eintraege.append({"raum": raum, "code": code, "links": links,
                               "pad_url": PLUGIN_BASE_URL + "/pad?" + pad.split("?", 1)[1]
                               if PLUGIN_BASE_URL else ""})
        body = plugin.ready_seite(eintraege).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Set-Cookie", self._admin_cookie(daten["owner"]))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _plugin_launch_anfordern(self, data):
        """POST /plugin/api/v1/launch: Räume reservieren und Launch-Ticket minten."""
        if not self._plugin_token_ok():
            return
        user = str(data.get("user") or "")
        if not plugin.USER_RE.fullmatch(user):
            return self._json({"ok": False, "fehler": "user fehlt oder ist ungültig"}, 400)
        optionen = data.get("optionen") or {}
        if not isinstance(optionen, dict):
            return self._json({"ok": False, "fehler": "optionen müssen ein Objekt sein"}, 400)
        raum = str(optionen.get("raum") or "klasse")[:40]
        spiel = str(optionen.get("spiel") or "quiz")
        modus = str(optionen.get("modus") or "gemeinsam")
        kandidat = optionen.get("kandidat") is True
        if not RAUM_RE.fullmatch(raum):
            return self._json({"ok": False, "fehler": "Raumname ungültig"}, 400)
        if spiel not in EIGENE_SPIELE and spiel not in SPIELE:
            return self._json({"ok": False, "fehler": "unbekanntes Spiel"}, 400)
        if modus not in ("gemeinsam", "gruppen"):
            return self._json({"ok": False, "fehler": "unbekannter Modus"}, 400)
        kopfuebung = None
        if spiel == "gipfel":
            try:
                kopfuebung = gipfel.pruefen(optionen.get("kopfuebung"))
            except gipfel.SpielFehler as fehler:
                return self._json({"ok": False, "fehler": str(fehler)}, 400)
        gruppen = 1
        if modus == "gruppen":
            try:
                gruppen = int(optionen.get("gruppen") or 1)
            except (TypeError, ValueError):
                gruppen = 0
            if not 1 <= gruppen <= PLUGIN_MAX_GRUPPEN:
                return self._json({"ok": False, "fehler": "Gruppenzahl ungültig"}, 400)
        owner = plugin.owner_id(ADMIN, user)
        legacy = modus == "gemeinsam"
        raeume = ([raum] if modus == "gemeinsam"
                  else ["%s-g%02d" % (raum, nr) for nr in range(1, gruppen + 1)])
        if any(not RAUM_RE.fullmatch(r) for r in raeume):
            return self._json({"ok": False, "fehler": "Raumname ist für Gruppen zu lang"}, 400)
        try:
            reservierungen = [raum_reservieren(r, owner, legacy=legacy) for r in raeume]
        except (EingabeFehler, LimitError, RaumKonflikt) as fehler:
            return self._json({"ok": False, "fehler": str(fehler)}, 409)
        if kopfuebung:
            for r in raeume:
                gipfel_vorbereiten(r, kopfuebung)
        ticket = TICKETS.minten({
            "owner": owner,
            "raeume": [{"raum": r, "code": res["code"], "spiel": spiel, "kandidat": kandidat}
                       for r, res in zip(raeume, reservierungen)],
        })
        basis = plugin.basis_aus_host(self.headers.get("Host", ""), PLUGIN_BASE_URL, BASE_PATH)
        return self._json(plugin.launch_antwort(basis, ticket, TICKETS.ttl))

    def do_GET(self):
        try:
            self._do_GET()
        except EingabeFehler as fehler:
            self._json({"ok": False, "fehler": str(fehler)}, 400)
        except LimitError as fehler:
            self._json({"ok": False, "fehler": str(fehler)}, 429)

    def _do_GET(self):
        u = urlparse(self.path)
        path = u.path
        params = parse_qs(u.query)
        if path == "/api/ping":
            return self._json({"app": "spiele-fern", "version": API_VERSION, "zeit": time.time()})
        # Plugin-API (classroom.plugin/1): vor den Code-/Admin-Prüfungen, eigene Auth.
        if path == "/.well-known/classroom-plugin.json":
            if not PLUGIN_TOKEN:
                return self._json({"ok": False, "fehler": "nicht gefunden"}, 404)
            basis = plugin.basis_aus_host(self.headers.get("Host", ""), PLUGIN_BASE_URL, BASE_PATH)
            return self._json(plugin.manifest(basis, PLUGIN_NAME))
        if path == "/plugin/api/v1/status":
            return self._plugin_status()
        if path == "/plugin/launch":
            return self._plugin_launch_einloesen(params)
        if path == "/" and not params.get("code") and PUBLIC_ENTRY:
            return self._redirect(PUBLIC_ENTRY)
        if _gesperrt(self._client_ip()) and not self._admin_ok(params, None):
            return self._json({"ok": False, "fehler": "zu viele Fehlversuche, bitte warten"}, 429)
        if path == "/pad":
            # Nur Basispfad, kein Code und kein Admin: Die APIs dahinter bleiben geschützt.
            return self._datei(os.path.join(BASE, "gipfel-pad.html" if params.get("spiel") == ["gipfel"] else "pad.html"))
        if path.startswith("/s/") and path[3:] in STATISCH:
            return self._datei(os.path.join(BASE, path[3:]))
        lehrer_get = (path in ("/", "/quiz", "/gipfel", "/api/uebersicht")
                      or path.startswith(("/g/", "/f/")))
        schueler_get = path in ("/api/quiz/state", "/api/quiz/events", "/api/fern/events", "/api/gipfel/events")
        if lehrer_get or not schueler_get:
            if not self._code_ok(params, None):
                return self._json({"ok": False, "fehler": "falscher oder fehlender Code"}, 403)
        else:
            raum = self._raum(params)
            if not self._api_code_ok(params, None, raum):
                return self._json({"ok": False, "fehler": "falscher oder fehlender Code"}, 403)
        if path == "/":
            return self._datei(os.path.join(BASE, "index.html"),
                               admin=self._admin_ok(params, None, raum=self._raum(params)), mit_code=True)
        if path == "/quiz":
            raum = self._raum(params)
            admin_ok = self._admin_ok(params, None, raum=raum)
            if admin_ok:
                admin_raum_sicherstellen(raum, self._owner_aus(params, None))
            return self._datei(os.path.join(BASE, "quiz.html"), admin=admin_ok, mit_code=True)
        if path == "/gipfel":
            if not self._admin_ok(params, None, raum=self._raum(params)):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            return self._datei(os.path.join(BASE, "gipfel.html"), admin=True, mit_code=True)
        if path == "/api/gipfel/qr":
            raum = self._raum(params)
            if not self._admin_ok(params, None, raum=raum):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            basis = plugin.basis_aus_host(self.headers.get("Host", ""), PLUGIN_BASE_URL, BASE_PATH)
            if not (PLUGIN_BASE_URL or COOKIE_SECURE):
                basis = basis.replace("https://", "http://", 1)      # lokaler Betrieb ohne TLS
            with lock:
                gipfel_raum(raum)
                code = raum_rechte[raum]["code"]
            url = basis + "/pad?" + urlencode({"spiel": "gipfel", "code": code, "raum": raum})
            return self._json({"ok": True, "url": url, "qr": plugin.qr_uri(url)})
        if path == "/api/gipfel/events":
            raum = self._raum(params)
            rolle = "bildschirm" if params.get("rolle") == ["bildschirm"] else "pad"
            if rolle == "bildschirm" and not self._admin_ok(params, None, raum=raum):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            return self._sse_gipfel(raum, rolle, params.get("pid", [None])[0])
        if path.startswith("/g/"):
            raum = self._raum(params)
            if not self._admin_ok(params, None, raum=raum):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            admin_raum_sicherstellen(raum, self._owner_aus(params, None))
            name = path[3:]
            if name in SPIELE:
                query = {"raum": raum, "code": CODE}
                owner = self._owner_aus(params, None)
                if owner:
                    query["owner"] = owner
                ziel = BASE_PATH + "/f/" + SPIELE[name] + "?" + urlencode(query)
                return self._redirect(ziel)
            return self._json({"ok": False, "fehler": "unbekanntes spiel"}, 404)
        if path.startswith("/f/"):
            raum = self._raum(params)
            if not self._admin_ok(params, None, raum=raum):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            admin_raum_sicherstellen(raum, self._owner_aus(params, None))
            return self._datei_web(path[3:], admin=True)
        if path == "/api/uebersicht":
            if not self._admin_ok(params, None):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            owner = self._owner_aus(params, None)
            if REQUIRE_OWNER and not owner:
                return self._json({"ok": False, "fehler": "Owner-ID fehlt"}, 403)
            with lock:
                def sichtbar(raum):
                    return (not REQUIRE_OWNER
                            or raum_rechte.get(raum, {}).get("owner") == owner)
                return self._json({
                    "code": CODE, "admin": True,
                    "themen": {k: {"label": v.get("label", k)} for k, v in FRAGEN["themen"].items()},
                    "schluessel_gesamt": GESCH.get("schluessel_gesamt", 3),
                    "raeume": {
                        raum: {"quiz": {"phase": st["phase"], "spieler": len(teilnehmer(st)),
                                        "schluessel": st["schluessel"]},
                               "fern": {spiel: len(s["spieler"]) for (r, spiel), s in fern.items()
                                        if r == raum and sichtbar(r)}}
                        for raum, st in quiz.items() if sichtbar(raum)
                    },
                    "fern_gesamt": {"%s/%s" % (r, spiel): len(s["spieler"])
                                    for (r, spiel), s in fern.items() if sichtbar(r)},
                })
        if path == "/api/quiz/state":
            raum = self._raum(params)
            rolle = params.get("rolle", ["pad"])[0]
            if rolle not in ("pad", "bildschirm"):
                rolle = "pad"
            if rolle == "bildschirm" and not self._admin_ok(params, None, raum=raum):
                rolle = "pad"  # Loesungen nicht ausliefern
            pid = params.get("pid", [None])[0]
            with lock:
                return self._json(quiz_zustand(qraum(raum), rolle, pid, raum))
        if path == "/api/quiz/events":
            raum = self._raum(params)
            rolle = params.get("rolle", ["pad"])[0]
            if rolle not in ("pad", "bildschirm"):
                rolle = "pad"
            if rolle == "bildschirm" and not self._admin_ok(params, None, raum=raum):
                rolle = "pad"
            pid = params.get("pid", [None])[0]
            return self._sse_quiz(raum, rolle, pid)
        if path == "/api/fern/events":
            spiel = params.get("spiel", [""])[0]
            raum = self._raum(params)
            rolle = params.get("rolle", ["pad"])[0]
            if spiel not in SPIELE:
                return self._json({"ok": False, "fehler": "unbekanntes spiel"}, 400)
            if rolle not in ("pad", "bildschirm"):
                rolle = "pad"
            if rolle == "bildschirm" and not self._admin_ok(params, None, raum=raum):
                rolle = "pad"
            return self._sse_fern(raum, spiel, rolle)
        return self._json({"ok": False, "fehler": "nicht gefunden"}, 404)

    def _sse_quiz(self, raum, rolle, pid):
        q = queue.Queue(maxsize=SSE_QUEUE_MAX)
        with lock:
            if verbindungen() >= MAX_CLIENTS:
                raise LimitError("zu viele gleichzeitige Verbindungen")
            st = qraum(raum)
            quiz_clients.append((q, rolle, raum))
            queue_event(q, quiz_zustand(st, rolle, pid, raum))
        try:
            self._sse_begin()
            self._sse_loop(q)
        finally:
            with lock:
                if (q, rolle, raum) in quiz_clients:
                    quiz_clients.remove((q, rolle, raum))

    def _sse_gipfel(self, raum, rolle, pid):
        q = queue.Queue(maxsize=SSE_QUEUE_MAX)
        with lock:
            if verbindungen() >= MAX_CLIENTS:
                raise LimitError("zu viele gleichzeitige Verbindungen")
            st = gipfel_raum(raum)
            if rolle == "pad" and pid not in st["spieler"]:
                raise EingabeFehler("nicht angemeldet")
            client = (q, rolle, raum, pid)
            gipfel_clients.append(client)
            gipfel_broadcast(raum)
        try:
            self._sse_begin()
            self._sse_loop(q)
        finally:
            with lock:
                gipfel_clients.remove(client)
                if raum in gipfel_spiele and pid in gipfel_spiele[raum]["spieler"]:
                    gipfel_spiele[raum]["spieler"][pid]["last"] = time.time()
                gipfel_broadcast(raum)

    def _sse_fern(self, raum, spiel, rolle):
        q = queue.Queue(maxsize=SSE_QUEUE_MAX)
        with lock:
            if verbindungen() >= MAX_CLIENTS:
                raise LimitError("zu viele gleichzeitige Verbindungen")
            s = fern_schluessel(raum, spiel)
            s["clients"].append((q, rolle))
            queue_event(q, {"art": "zustand", "zustand": s["zustand"]})
            queue_event(q, {"art": "spieler", "spieler": sorted(v["name"] for v in s["spieler"].values())})
        try:
            self._sse_begin()
            self._sse_loop(q)
        finally:
            with lock:
                key = (raum, spiel)
                if key in fern and (q, rolle) in fern[key]["clients"]:
                    fern[key]["clients"].remove((q, rolle))

    def do_POST(self):
        try:
            self._do_POST()
        except EingabeFehler as fehler:
            self._json({"ok": False, "fehler": str(fehler)}, 400)
        except LimitError as fehler:
            self._json({"ok": False, "fehler": str(fehler)}, 429)

    def _do_POST(self):
        u = urlparse(self.path)
        path = u.path
        params = parse_qs(u.query)
        try:
            laenge = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return self._json({"ok": False, "fehler": "ungueltige Content-Length"}, 400)
        if laenge < 0 or laenge > MAX_BODY:
            self.close_connection = True
            return self._json({"ok": False, "fehler": "Anfrage zu gross"}, 413)
        roh = self.rfile.read(laenge) if laenge else b"{}"
        try:
            data = json.loads(roh.decode("utf-8") or "{}")
        except Exception:
            return self._json({"ok": False, "fehler": "ungueltiges JSON"}, 400)
        if not isinstance(data, dict):
            return self._json({"ok": False, "fehler": "JSON-Objekt erwartet"}, 400)
        if path == "/api/ping":
            return self._json({"app": "spiele-fern", "version": API_VERSION})
        if path == "/plugin/api/v1/launch":
            # Plugin-Launch vor den Code-/Admin-Prüfungen: eigene Bearer-Auth.
            return self._plugin_launch_anfordern(data)
        if _gesperrt(self._client_ip()) and not self._admin_ok(params, data):
            return self._json({"ok": False, "fehler": "zu viele Fehlversuche, bitte warten"}, 429)
        raum = self._raum(params, data)
        lehrer_post = path in ("/api/admin/session", "/api/raum/reservieren",
                               "/api/quiz/control", "/api/fern/zustand", "/api/gipfel/control")
        schueler_post = path in ("/api/quiz/hallo", "/api/quiz/answer", "/api/quiz/vote",
                                 "/api/quiz/hilfe", "/api/fern/hallo", "/api/fern/taste",
                                 "/api/gipfel/hallo", "/api/gipfel/antwort")
        if lehrer_post or not schueler_post:
            if not self._code_ok(params, data):
                return self._json({"ok": False, "fehler": "falscher oder fehlender Code"}, 403)
        elif not self._api_code_ok(params, data, raum):
            return self._json({"ok": False, "fehler": "falscher oder fehlender Code"}, 403)

        if path == "/api/admin/session":
            if not self._admin_ok(params, data, allow_query=False):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            if self._sitzung() and not self._hauptzugang(params, data, False):
                return self._json({"ok": True})     # läuft schon; die Dauer verlängert sich nicht
            owner = self._owner_aus(params, data)
            if REQUIRE_OWNER and not OWNER_RE.fullmatch(owner):
                return self._json({"ok": False, "fehler": "Owner-ID fehlt"}, 400)
            return self._json({"ok": True}, extra_headers=[("Set-Cookie", self._admin_cookie(owner))])

        if path == "/api/raum/reservieren":
            if not self._admin_ok(params, data, allow_query=False):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            try:
                kopfuebung = gipfel.pruefen(data["kopfuebung"]) if "kopfuebung" in data else None
                rechte = raum_reservieren(raum, self._owner_aus(params, data),
                                          legacy=data.get("legacy") is True)
            except gipfel.SpielFehler as fehler:
                return self._json({"ok": False, "fehler": str(fehler)}, 400)
            except RaumKonflikt as fehler:
                return self._json({"ok": False, "fehler": str(fehler)}, 409)
            if kopfuebung:
                gipfel_vorbereiten(raum, kopfuebung)
            return self._json({"ok": True, "raum": raum, "code": rechte["code"],
                               "legacy": rechte["legacy"]})

        if path == "/api/quiz/hallo":
            name = str(data.get("name", "")).strip()[:24] or "Gast"
            pid = str(data.get("pid", "")).strip()[:32]
            rolle = str(data.get("rolle") or "spieler")[:16]
            if rolle not in ("spieler", "bildschirm", "kandidat"):
                return self._json({"ok": False, "fehler": "unbekannte Rolle"}, 400)
            admin_ok = self._admin_ok(params, data, raum=raum)
            if rolle != "spieler" and not admin_ok:
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            with lock:
                st = qraum(raum)
                bestehend = st["spieler"].get(pid) if PID_RE.fullmatch(pid) else None
                if bestehend and bestehend.get("rolle", "spieler") != rolle:
                    alte_rolle = bestehend.get("rolle", "spieler")
                    if not admin_ok or {alte_rolle, rolle} - {"bildschirm", "kandidat"}:
                        return self._json({"ok": False, "fehler": "Rolle kann nicht geaendert werden"}, 409)
                    bestehend["rolle"] = rolle
                fehler = anmelde_fehler(st["spieler"], name, pid, rolle)
                if fehler:
                    return self._json({"ok": False, "fehler": fehler}, 409)
                if not PID_RE.fullmatch(pid) or pid not in st["spieler"]:
                    if len(st["spieler"]) >= MAX_SPIELER:
                        raise LimitError("Raum ist voll")
                    pid = secrets.token_hex(16)
                    st["spieler"][pid] = {"name": name, "punkte": 0, "last": time.time(), "rolle": rolle}
                st["spieler"][pid]["name"] = name
                st["spieler"][pid]["last"] = time.time()
                quiz_broadcast(raum)
            return self._json({"ok": True, "pid": pid})

        if path == "/api/quiz/answer":
            pid = str(data.get("pid", "")).strip()[:32]
            try:
                wahl = int(data.get("wahl", -1))
            except (TypeError, ValueError):
                wahl = -1
            try:
                qid = int(data.get("qid", -1))
            except (TypeError, ValueError):
                qid = -1
            ok = False
            with lock:
                st = qraum(raum)
                if not ist_teilnehmer(st["spieler"].get(pid, {})):
                    return self._json({"ok": False, "fehler": "nicht angemeldet"}, 403)
                if (st["phase"] == "question" and pid and 0 <= wahl <= 3
                        and pid not in st["antworten"] and qid == st["qid"]):
                    if not st["zeitdruck"] or not st["deadline"] or time.time() <= st["deadline"]:
                        st["antworten"][pid] = {"wahl": wahl, "t": time.time(), "hilfe": pid in st["hilfe"]}
                        ok = True
                        quiz_broadcast(raum)
            return self._json({"ok": ok})

        if path == "/api/quiz/vote":
            pid = str(data.get("pid", "")).strip()[:32]
            try:
                index = int(data.get("index", -1))
            except (TypeError, ValueError):
                index = -1
            ok = False
            with lock:
                st = qraum(raum)
                if not ist_teilnehmer(st["spieler"].get(pid, {})):
                    return self._json({"ok": False, "fehler": "nicht angemeldet"}, 403)
                if st["phase"] == "story" and knoten_wahl(st) and 0 <= index < len(knoten_wahl(st)) and pid:
                    for k in list(st["stimmen"]):
                        if pid in st["stimmen"][k]:
                            st["stimmen"][k].remove(pid)
                    st["stimmen"].setdefault(index, []).append(pid)
                    ok = True
                    quiz_broadcast(raum)
            return self._json({"ok": ok})

        if path == "/api/quiz/hilfe":
            pid = str(data.get("pid", "")).strip()[:32]
            with lock:
                st = qraum(raum)
                if not ist_teilnehmer(st["spieler"].get(pid, {})):
                    return self._json({"ok": False, "fehler": "nicht angemeldet"}, 403)
                if st["phase"] == "question" and pid:
                    st["hilfe"].add(pid)
                    quiz_broadcast(raum)
            return self._json({"ok": True})

        if path == "/api/quiz/control":
            if not self._admin_ok(params, data, raum=raum):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            admin_raum_sicherstellen(raum, self._owner_aus(params, data))
            fehler = quiz_control(str(data.get("action", "")), data, raum)
            if fehler:
                return self._json({"ok": False, "fehler": fehler}, 400)
            return self._json({"ok": True})

        if path == "/api/gipfel/hallo":
            name = str(data.get("name", "")).strip()[:24] or "Gast"
            pid = str(data.get("pid", "")).strip()[:32]
            with lock:
                st = gipfel_raum(raum)
                if pid not in st["spieler"]:
                    # Tab geschlossen oder Handy neu gestartet: Ein Pseudonym ohne Verbindung darf zurückkehren.
                    da = {p for _q, _r, r, p in gipfel_clients if r == raum}
                    pid = next((p for p, v in st["spieler"].items()
                                if p not in da and v["name"].casefold() == name.casefold()), pid)
                fehler = anmelde_fehler(st["spieler"], name, pid)
                if fehler:
                    return self._json({"ok": False, "fehler": fehler}, 409)
                if not PID_RE.fullmatch(pid) or pid not in st["spieler"]:
                    if len(st["spieler"]) >= MAX_SPIELER:
                        raise LimitError("Raum ist voll")
                    pid = secrets.token_hex(16)
                gipfel.beitreten(st, pid, name)
            return self._json({"ok": True, "pid": pid})

        if path in ("/api/gipfel/antwort", "/api/gipfel/control"):
            steuerung = path.endswith("control")
            if steuerung and not self._admin_ok(params, data, raum=raum):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            with lock:
                st = gipfel_raum(raum)
                pid = str(data.get("pid", ""))
                if not steuerung and pid not in st["spieler"]:
                    return self._json({"ok": False, "fehler": "nicht angemeldet"}, 403)
                try:
                    if steuerung:
                        gipfel.steuern(st, str(data.get("aktion", "")), data)
                    else:
                        gipfel.antworten(st, pid, data.get("nr"), data.get("runde"), data.get("antwort"))
                except gipfel.SpielFehler as fehler:
                    return self._json({"ok": False, "fehler": str(fehler)}, 409)
                gipfel_broadcast(raum)
            return self._json({"ok": True})

        if path == "/api/fern/hallo":
            spiel = str(data.get("spiel", ""))[:40]
            if spiel not in SPIELE:
                return self._json({"ok": False, "fehler": "unbekanntes spiel"}, 400)
            name = str(data.get("name", "")).strip()[:24] or "Gast"
            pid = str(data.get("pid", "")).strip()[:32]
            with lock:
                s = fern_schluessel(raum, spiel)
                fehler = anmelde_fehler(s["spieler"], name, pid)
                if fehler:
                    return self._json({"ok": False, "fehler": fehler}, 409)
                if not PID_RE.fullmatch(pid) or pid not in s["spieler"]:
                    if len(s["spieler"]) >= MAX_SPIELER:
                        raise LimitError("Raum ist voll")
                    pid = secrets.token_hex(16)
                    s["spieler"][pid] = {"name": name, "last": time.time()}
                s["spieler"][pid]["name"] = name
                s["spieler"][pid]["last"] = time.time()
                event = {"art": "spieler", "spieler": sorted(v["name"] for v in s["spieler"].values())}
                for q, _r in list(s["clients"]):
                    queue_event(q, event)
            return self._json({"ok": True, "pid": pid})

        if path == "/api/fern/taste":
            spiel = str(data.get("spiel", ""))[:40]
            pid = str(data.get("pid", "")).strip()[:32]
            taste = str(data.get("taste", ""))[:60]
            if spiel not in SPIELE or not pad_taste_erlaubt(spiel, taste):
                return self._json({"ok": False, "fehler": "Taste nicht fuer Schueler-Pads erlaubt"}, 403)
            with lock:
                s = fern_schluessel(raum, spiel)
                if pid not in s["spieler"]:
                    return self._json({"ok": False, "fehler": "nicht angemeldet"}, 403)
                s["spieler"][pid]["last"] = time.time()
                event = {"art": "taste", "name": s["spieler"][pid]["name"], "taste": taste}
                for q, r in list(s["clients"]):
                    if r == "bildschirm":
                        queue_event(q, event)
            return self._json({"ok": True})

        if path == "/api/fern/zustand":
            if not self._admin_ok(params, data, raum=raum):
                return self._json({"ok": False, "fehler": "kein Admin"}, 403)
            admin_raum_sicherstellen(raum, self._owner_aus(params, data))
            spiel = str(data.get("spiel", ""))[:40]
            if spiel not in SPIELE:
                return self._json({"ok": False, "fehler": "unbekanntes spiel"}, 400)
            with lock:
                s = fern_schluessel(raum, spiel)
                s["zustand"] = data.get("zustand")
                event = {"art": "zustand", "zustand": s["zustand"]}
                for q, r in list(s["clients"]):
                    if r == "pad":
                        queue_event(q, event)
            return self._json({"ok": True})

        return self._json({"ok": False, "fehler": "nicht gefunden"}, 404)


# ---------------------------------------------------------------- Start

def lokale_ips():
    ips = {"127.0.0.1"}
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.0.2.1", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    return sorted(ips)


class Server(ThreadingHTTPServer):
    # Voreinstellung sind 5 wartende Verbindungen: Tippt eine Klasse gleichzeitig, gingen Antworten verloren.
    request_queue_size = 128


def make_server(port):
    return Server(("0.0.0.0", port), Handler)


def main():
    global PORT
    if len(sys.argv) > 1:
        PORT = int(sys.argv[1])
    if not REQUIRE_OWNER:
        raum_reservieren("klasse", "lokal", legacy=True)
    threading.Thread(target=timer_thread, daemon=True).start()
    srv = make_server(PORT)
    print("Fernsteuer-Server v4 auf Port %d" % PORT)
    print("Beitrittscode: %s" % CODE)
    print("Lehrkraft: Hub oder Quiz öffnen; das Admin-Token steht im URL-Fragment (#admin=...),")
    print("nicht in der Query und wird per POST /api/admin/session in ein HttpOnly-Cookie getauscht.")
    for ip in lokale_ips():
        if ip == "127.0.0.1":
            continue
        basis = "http://%s:%d%s" % (ip, PORT, BASE_PATH)
        print("  Hub (Beamer):  %s/?code=%s#admin=%s" % (basis, CODE, ADMIN))
        print("  Quiz:           %s/quiz?code=%s#admin=%s" % (basis, CODE, ADMIN))
        print("  Handys Quiz:    %s/pad?spiel=quiz&code=%s" % (basis, CODE))
        print("  Einzelspiele: über die Lehrer-Konsole nach der Admin-Session öffnen.")
        break
    print("Strg+C beendet den Server.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServer beendet.")


if __name__ == "__main__":
    main()
