# -*- coding: utf-8 -*-
"""Plugin-API der Live-Spiele (Protokoll classroom.plugin/1).

Macht den Spiele-Fernsteuer-Server zu einem Plugin für den Classroom-Marketplace
(siehe classroom_core/docs/plugins.md). Wie beim Dungeonmaster gilt: Der Classroom
kann auf einem beliebigen Server laufen, die Kommunikation läuft über HTTPS mit
Bearer-Token — keine Loopback-Annahme.

Öffentlich:   GET /.well-known/classroom-plugin.json   (Manifest, ohne Token)
Mit Token:    GET  /plugin/api/v1/status               (Räume/Spiele-Übersicht)
              POST /plugin/api/v1/launch               (Lehrer-Launch, minted Ticket)
Browser:      GET  /plugin/launch?ticket=...           (einmal einlösbar, setzt
              Admin-Cookie und zeigt die Bereitschaftsseite)

Der Launch ersetzt den bisherigen Classroom-Broker: Der Admin-Token (FERN_ADMIN)
verlässt diesen Server nicht mehr — der Classroom sieht nur noch das Plugin-Token
und den kurzlebigen Ticket-Link. Die Owner-ID-Ableitung ist bewusst identisch zum
bisherigen Broker (sha256(ADMIN + "\\0" + user)[:16]), damit bestehende
Raumreservierungen und Codes bei einer Migration erhalten bleiben.

Konfiguration (Umgebungsvariablen):
  FERN_PLUGIN_TOKEN     (leer = Plugin-API deaktiviert)
  FERN_PLUGIN_BASE_URL  (öffentliche Basis inkl. Basispfad, z. B.
                         https://classroom.it-teaching.de/spiele; leer = https + Host)
  FERN_PLUGIN_NAME      (Anzeigename im Marketplace)
"""
import hashlib
import hmac
import html
import json
import re
import secrets
import threading
import time
from urllib.parse import urlencode

PROTOKOLL = "classroom.plugin/1"
PLUGIN_ID = "lernspiele"
VERSION = "1.0.0"
USER_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")
TICKET_TTL_S = 300

BESCHREIBUNG = ("Live-Spiele für den Unterricht: Quiz und Zahlen-Spiele am Beamer, "
                "Schüler:innen treten per Code und Pseudonym bei — ohne App-Installation.")


def manifest(basis_url, name="Live-Spiele", version=VERSION):
    """Öffentliches Manifest dieser Instanz (classroom.plugin/1)."""
    basis = basis_url.rstrip("/")
    return {
        "protocol": PROTOKOLL,
        "id": PLUGIN_ID,
        "name": name,
        "version": version,
        "description": BESCHREIBUNG,
        "api_base": basis + "/plugin/api/v1",
        "join_url": basis + "/pad",
        "capabilities": ["status", "launch"],
    }


def token_stimmt(header, erwartet):
    """Bearer-Token prüfen; ohne konfiguriertes Token ist die API zu."""
    if not erwartet or not header.startswith("Bearer "):
        return False
    return hmac.compare_digest(header[7:].strip().encode("utf-8", "surrogatepass"), erwartet.encode("utf-8"))


def owner_id(admin, user):
    """Stabile, pseudonyme Owner-ID — identisch zur bisherigen Broker-Ableitung."""
    return hashlib.sha256((admin + "\0" + user).encode("utf-8")).hexdigest()[:16]


class TicketStore:
    """Kurzlebige, einmal einlösbare Launch-Tickets (serverseitig, mit Lock)."""

    def __init__(self, ttl=TICKET_TTL_S):
        self.ttl = ttl
        self._tickets = {}
        self._lock = threading.Lock()

    def minten(self, daten):
        ticket = secrets.token_urlsafe(24)
        with self._lock:
            jetzt = time.time()
            self._tickets = {t: d for t, d in self._tickets.items() if d["expires"] > jetzt}
            self._tickets[ticket] = dict(daten, expires=jetzt + self.ttl)
        return ticket

    def einloesen(self, ticket):
        """Einmal-Einlösung: Eintrag sofort entfernen; None bei ungültig/abgelaufen."""
        with self._lock:
            eintrag = self._tickets.pop(ticket, None)
        if not eintrag or eintrag["expires"] <= time.time():
            return None
        return eintrag


def status_daten(name, version, raeume_reserviert, raeume_aktiv, spiele):
    """Status-Antwort mit plugin-eigenen Zusatzfeldern (extra="allow" im Core)."""
    return {
        "protocol": PROTOKOLL,
        "ok": True,
        "name": name,
        "version": version,
        "raeume": {"reserviert": raeume_reserviert, "aktiv": raeume_aktiv},
        "spiele": list(spiele),
    }


def basis_aus_host(host_header, konfiguriert="", base_path=""):
    """Öffentliche Basis-URL: Konfiguration hat Vorrang, sonst https + Host + Basispfad."""
    if konfiguriert:
        return konfiguriert.rstrip("/")
    host = (host_header or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9.-]+(:[0-9]{1,5})?", host):
        host = "localhost"
    return "https://" + host + base_path


def launch_antwort(basis_url, ticket, ttl=TICKET_TTL_S):
    """Launch-Antwort an den Classroom: Ticket-Link same-origin zur API."""
    return {
        "protocol": PROTOKOLL,
        "launch_url": basis_url.rstrip("/") + "/plugin/launch?" + urlencode({"ticket": ticket}),
        "expires_in": ttl,
    }


def qr_uri(url):
    """QR-Code als data:-Adresse; leer ohne das Zusatzpaket segno (lokaler Betrieb)."""
    try:
        import segno
    except ImportError:
        return ""
    return segno.make_qr(url).svg_data_uri(scale=5, xmldecl=False)


def _qr_code(url):
    uri = qr_uri(url) if url else ""
    if not uri:
        return ""
    return '<img alt="QR-Code zum Beitritt" src="%s">' % html.escape(uri, quote=True)


def ready_seite(eintraege):
    """Bereitschaftsseite nach der Ticket-Einlösung (Admin-Cookie ist bereits gesetzt).

    `eintraege`: Liste von {"raum", "code", "links": [(label, url), ...]} — alle
    Werte werden HTML-escaped ausgegeben; es kommen keine Tokens in die Seite.
    """
    bloecke = []
    for eintrag in eintraege:
        links = "".join(
            '<p><a class="knopf" href="%s">%s</a></p>' % (html.escape(url, quote=True),
                                                          html.escape(label))
            for label, url in eintrag["links"])
        bloecke.append(
            "<h2>Raum <strong>%s</strong></h2>"
            "<p>Beitrittscode: <span class='code-anzeige'><code>%s</code></span></p>%s"
            % (html.escape(eintrag["raum"]), html.escape(str(eintrag["code"])), links)
            + _qr_code(eintrag.get("pad_url")))
    return ("<!doctype html><html lang='de'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width, initial-scale=1'>"
            "<meta name='robots' content='noindex'><title>Raum bereit · Live-Spiele</title>"
            "</head><body><h1>Raum bereit</h1>"
            "<p class='hinweis'>Den Beitrittscode oder den Schüler-Link an die Klasse geben. "
            "Diese Seite ist nur für angemeldete Lehrkräfte und wird nicht zwischengespeichert.</p>"
            + "".join(bloecke) + "</body></html>")


def json_bytes(daten):
    return json.dumps(daten, ensure_ascii=False).encode("utf-8")
