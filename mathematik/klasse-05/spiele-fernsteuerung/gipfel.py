"""Klassenspiel „Gemeinsam zum Gipfel“: Spielregeln ohne HTTP (siehe gipfel.md).

Ein Spiel ist ein Wörterbuch je Raum. Der Aufrufer hält das Lock. Lösungen verlassen `zustand` erst in der
Phase `aufloesung`, auch der Beamer bekommt sie nicht früher. Aufgaben kommen vom Classroom
(`classroom_core.kompetenztest.spielaufgaben`), gewertet wird mit `antwortvergleich.py`.
"""

import re
import time
from collections import Counter
from fractions import Fraction

import antwortvergleich as av

MAX_AUFGABEN = 40
MAX_ANTWORT = 200
MAX_TEAMS = 4
ZIEL_JE_AUFGABE = 60          # Höhenmeter bis zum Gipfel: im Schnitt 60 % richtig
GESPRAECH = (0.3, 0.7)        # Anteil richtiger Antworten, bei dem sich das Gespräch lohnt
TEAMNAMEN = ("Blau", "Orange", "Grün", "Lila")
MODI = ("handys", "whiteboard")


class SpielFehler(ValueError):
    """Meldung für die Lehrkraft oder das Handy."""


# ---------------------------------------------------------------- Aufgaben prüfen

def _texte(werte, maximum=MAX_ANTWORT, anzahl=12):
    return (isinstance(werte, list) and 0 < len(werte) <= anzahl
            and all(isinstance(x, str) and len(x) <= maximum for x in werte))


def _aufgabe_ok(a) -> bool:
    if not isinstance(a, dict) or not all(isinstance(a.get(k), str) for k in ("id", "titel", "erklaerung")):
        return False
    ansicht, wertung = a.get("ansicht"), a.get("wertung")
    if (not isinstance(ansicht, dict) or not isinstance(wertung, dict) or not isinstance(ansicht.get("text"), str)
            or not _texte(a.get("loesung"), 2000)):
        return False
    typ = ansicht.get("typ")
    if typ == "eingabe":
        felder, sicht = wertung.get("felder"), ansicht.get("felder")
        return (isinstance(felder, list) and isinstance(sicht, list) and 0 < len(felder) == len(sicht) <= 12
                and all(isinstance(f, dict) for f in sicht)
                and all(isinstance(f, dict) and f.get("art") in ("zahl", "menge", "term", "text", "code")
                        and isinstance(f.get("nach"), str) and _texte(f.get("loesung")) for f in felder))
    indizes = wertung.get("indizes")
    if typ == "auswahl":
        optionen, hinweise = ansicht.get("optionen"), wertung.get("hinweise")
        return (_texte(optionen, 1500, 10) and isinstance(hinweise, list) and len(hinweise) == len(optionen)
                and all(isinstance(h, str) for h in hinweise) and isinstance(indizes, list) and len(indizes) == 1
                and type(indizes[0]) is int and 0 <= indizes[0] < len(optionen))
    if typ == "zuordnung":
        kategorien, zeilen = ansicht.get("kategorien"), ansicht.get("zeilen")
        return (_texte(kategorien, 300, 8) and _texte(zeilen, 1500) and isinstance(indizes, list)
                and len(indizes) == len(zeilen) and all(type(i) is int and 0 <= i < len(kategorien) for i in indizes))
    return False


def pruefen(daten) -> dict:
    """{"titel", "aufgaben"} vom Classroom prüfen."""
    if not isinstance(daten, dict) or not isinstance(daten.get("titel"), str) or not 0 < len(daten["titel"]) <= 200:
        raise SpielFehler("Kopfübung fehlt oder ist ungültig")
    aufgaben = daten.get("aufgaben")
    if not isinstance(aufgaben, list) or not 0 < len(aufgaben) <= MAX_AUFGABEN or not all(map(_aufgabe_ok, aufgaben)):
        raise SpielFehler("Aufgaben fehlen oder sind ungültig")
    return {"titel": daten["titel"], "aufgaben": aufgaben}


# ---------------------------------------------------------------- Antworten werten

def _felder(aufgabe, antwort) -> list[bool]:
    wertung = aufgabe["wertung"]
    if "felder" in wertung:
        return [av.richtig(f["art"], f["loesung"], eingabe, f["nach"])
                for f, eingabe in zip(wertung["felder"], antwort, strict=True)]
    return [ist == soll for ist, soll in zip(antwort, wertung["indizes"], strict=True)]


def antwort_lesen(aufgabe, antwort) -> list:
    """Vollständige Antwort im passenden Format oder SpielFehler."""
    ansicht, wertung = aufgabe["ansicht"], aufgabe["wertung"]
    if "felder" in wertung:
        gueltig = (isinstance(antwort, list) and len(antwort) == len(wertung["felder"])
                   and all(isinstance(x, str) and len(x) <= MAX_ANTWORT for x in antwort))
        if gueltig and not all(x.strip() for x in antwort):
            raise SpielFehler("Fülle bitte jedes Feld aus.")
    else:
        anzahl = len(ansicht["optionen"] if ansicht["typ"] == "auswahl" else ansicht["kategorien"])
        gueltig = (isinstance(antwort, list) and len(antwort) == len(wertung["indizes"])
                   and all(type(x) is int and 0 <= x < anzahl for x in antwort))
        if not gueltig:
            raise SpielFehler("Beantworte bitte jede Zeile." if ansicht["typ"] == "zuordnung" else "Wähle bitte eine Antwort.")
    if not gueltig:
        raise SpielFehler("Antwort nicht lesbar.")
    return antwort


_TERM_ZEIGBAR = re.compile(r"[0-9a-z^+\-*/().,]{1,40}")


def _anzeige(art: str, eingabe: str) -> tuple[str, str]:
    """(Vergleichsschlüssel, Text für den Beamer). Freier Text kommt nie auf den Beamer."""
    if art == "zahl":
        werte = av.zahlen(eingabe)
        if len(werte) >= 1:
            wert: Fraction = min(werte)
            return str(wert), eingabe.strip()[:24]
    elif art == "menge":
        wert = av.menge(eingabe)
        if wert is not None:
            return str(sorted(wert)), "; ".join(str(x) for x in sorted(wert))[:40]
    elif art == "term":
        text = av._term(eingabe)
        if _TERM_ZEIGBAR.fullmatch(text) and not re.search(r"[a-z]{3}", text):
            return text, eingabe.strip()[:40]
    return "", "andere Eingabe"


def verteilung(aufgabe, antworten) -> list[dict]:
    """Antwortbild ohne Namen und ohne Hinweis, was stimmt. Bei Auswahl alle Optionen, sonst die häufigsten sechs."""
    antworten = list(antworten)
    if aufgabe["ansicht"]["typ"] == "auswahl":
        zahl = Counter(a[0] for a in antworten)
        return [{"text": o, "anzahl": zahl[i]} for i, o in enumerate(aufgabe["ansicht"]["optionen"])]
    zahl, texte = Counter(), {}
    for antwort in antworten:
        if "felder" in aufgabe["wertung"]:
            teile = [_anzeige(f["art"], x) for f, x in zip(aufgabe["wertung"]["felder"], antwort, strict=True)]
        else:
            teile = [(str(i), aufgabe["ansicht"]["kategorien"][i]) for i in antwort]
        schluessel = tuple(t[0] for t in teile)
        zahl[schluessel] += 1
        texte.setdefault(schluessel, " | ".join(t[1] for t in teile))
    # Gleich häufige Antworten nach Text ordnen, damit die Reihenfolge nichts verrät.
    folge = sorted(zahl, key=lambda s: (-zahl[s], texte[s]))
    out = [{"text": texte[s], "anzahl": zahl[s]} for s in folge[:6]]
    if len(folge) > 6:
        out.append({"text": "weitere Antworten", "anzahl": sum(zahl[s] for s in folge[6:])})
    return out


# ---------------------------------------------------------------- Spielablauf

def neu(kopfuebung: dict, spieler: dict | None = None) -> dict:
    for eintrag in (spieler or {}).values():
        eintrag["team"] = 0
    return {**kopfuebung, "phase": "lobby", "stand": 0, "modus": "handys", "teams": 1, "klasse": 0, "nr": 0, "runde": 1,
            "umfang": len(kopfuebung["aufgaben"]), "antworten": {}, "quoten": [], "ergebnisse": [], "spieler": spieler or {}, "last_active": time.time()}


def _kleinstes_team(st) -> int:
    groessen = Counter(s["team"] for s in st["spieler"].values())
    return min(range(st["teams"]), key=lambda t: (groessen[t], t))


def beitreten(st, pid: str, name: str) -> None:
    if pid in st["spieler"]:
        st["spieler"][pid]["name"] = name
    else:
        st["spieler"][pid] = {"name": name, "last": time.time(), "team": _kleinstes_team(st)}


def antworten(st, pid: str, nr, runde, antwort) -> None:
    if st["phase"] != "frage" or (nr, runde) != (st["nr"], st["runde"]):
        raise SpielFehler("Diese Aufgabe ist schon vorbei.")
    st["antworten"][pid] = antwort_lesen(st["aufgaben"][st["nr"]], antwort)


def _quoten(st) -> list[float | None]:
    """Mittlerer Anteil richtiger Felder je Team; None ohne Antwort."""
    aufgabe, je_team = st["aufgaben"][st["nr"]], [[] for _ in range(st["teams"])]
    for pid, antwort in st["antworten"].items():
        if pid in st["spieler"]:
            felder = _felder(aufgabe, antwort)
            je_team[st["spieler"][pid]["team"]].append(sum(felder) / len(felder))
    return [sum(t) / len(t) if t else None for t in je_team]


def _handzeichen(st, werte) -> list[float | None]:
    """Gezählte Whiteboards: je Team [richtig, gesamt]."""
    if (not isinstance(werte, list) or len(werte) != st["teams"]
            or not all(isinstance(w, list) and len(w) == 2 and all(type(x) is int for x in w)
                       and 0 <= w[0] <= w[1] <= 100 for w in werte) or not any(w[1] for w in werte)):
        raise SpielFehler("Bitte je Team eintragen, wie viele Antworten stimmen (höchstens so viele wie Whiteboards).")
    return [r / n if n else None for r, n in werte]


def _mittel(quoten) -> float:
    werte = [q for q in quoten if q is not None]
    return sum(werte) / len(werte) if werte else 0.0


def empfehlung(st) -> str:
    if st["phase"] != "bild":
        return ""
    return "gespraech" if st["runde"] == 1 and GESPRAECH[0] <= _mittel(st["quoten"][0]) <= GESPRAECH[1] else "aufloesen"


def _verbuchen(st) -> None:
    erste, letzte = st["quoten"][0], st["quoten"][-1]
    meter = [round(100 * (q or 0)) for q in erste]
    bonus = [max(0, round(100 * (b or 0)) - m) for b, m in zip(letzte, meter, strict=True)]
    st["ergebnisse"].append({"titel": st["aufgaben"][st["nr"]]["titel"], "quote": _mittel(erste), "meter": meter, "bonus": bonus})


def steuern(st, aktion: str, daten: dict) -> None:
    """Aktion der Lehrkraft. `stand` verhindert, dass ein Doppelklick zwei Schritte weiterführt."""
    if daten.get("stand") != st["stand"]:
        raise SpielFehler("Die Anzeige war veraltet.")
    phase = st["phase"]
    if aktion == "start" and phase == "lobby":
        teams, modus = daten.get("teams", 1), daten.get("modus", "handys")
        if type(teams) is not int or not 1 <= teams <= MAX_TEAMS or modus not in MODI:
            raise SpielFehler("Spielform prüfen.")
        klasse = daten.get("klasse", 0)
        if type(klasse) is not int or not 0 <= klasse <= 100:
            raise SpielFehler("Zahl der Whiteboards prüfen.")
        umfang = daten.get("umfang", len(st["aufgaben"]))
        if type(umfang) is not int or not 1 <= umfang <= len(st["aufgaben"]):
            raise SpielFehler("Zahl der Aufgaben prüfen.")
        st.update(modus=modus, teams=teams, klasse=klasse, umfang=umfang, nr=0, runde=1, antworten={}, quoten=[], ergebnisse=[], phase="frage")
        for i, spieler in enumerate(st["spieler"].values()):
            spieler["team"] = i % teams
    elif aktion == "zeigen" and phase == "frage":
        if st["modus"] == "whiteboard":
            quoten = _handzeichen(st, daten.get("werte"))
        else:
            quoten = _quoten(st)
            if not any(q is not None for q in quoten):
                raise SpielFehler("Es ist noch keine Antwort da.")
        st["quoten"].append(quoten)
        st["phase"] = "bild"
    elif aktion == "nochmal" and phase == "bild" and st["runde"] == 1:
        # Die erste Antwort bleibt stehen. Wer nichts ändert, bleibt bei seiner Meinung.
        st.update(phase="frage", runde=2)
    elif aktion == "aufloesen" and phase == "bild":
        _verbuchen(st)
        st["phase"] = "aufloesung"
    elif aktion == "ueberspringen" and phase in ("frage", "bild"):
        _naechste(st)
    elif aktion == "weiter" and phase == "aufloesung":
        _naechste(st)
    elif aktion == "ende" and phase != "lobby":
        st["phase"] = "ende"
    elif aktion == "neustart" and phase == "ende":
        st.update(phase="lobby", umfang=len(st["aufgaben"]), nr=0, runde=1, antworten={}, quoten=[], ergebnisse=[])
    else:
        raise SpielFehler("Das geht gerade nicht.")
    st["stand"] += 1


def _naechste(st) -> None:
    if st["nr"] + 1 >= st["umfang"]:
        st["phase"] = "ende"
    else:
        st.update(nr=st["nr"] + 1, runde=1, antworten={}, quoten=[], phase="frage")


# ---------------------------------------------------------------- Was wer sehen darf

def zustand(st, rolle: str, pid: str | None = None, verbunden: int = 0) -> dict:
    # Übersprungene und am Stundenende nicht mehr gespielte Aufgaben machen den Berg niedriger, nicht unerreichbar.
    offen = 0 if st["phase"] == "ende" else st["umfang"] - st["nr"] - (st["phase"] == "aufloesung")
    ziel = ZIEL_JE_AUFGABE * max(1, len(st["ergebnisse"]) + offen)
    hoehen = [sum(e["meter"][t] + e["bonus"][t] for e in st["ergebnisse"]) for t in range(st["teams"])]
    s = {"phase": st["phase"], "stand": st["stand"], "titel": st["titel"], "modus": st["modus"], "nr": st["nr"],
         "runde": st["runde"], "anzahl": st["umfang"], "ziel": ziel, "verbunden": verbunden,
         "teams": [{"name": TEAMNAMEN[t] if st["teams"] > 1 else "", "hoehe": h} for t, h in enumerate(hoehen)]}
    if st["phase"] in ("frage", "bild", "aufloesung"):
        aufgabe = st["aufgaben"][st["nr"]]
        s["aufgabe"] = {"titel": aufgabe["titel"], **aufgabe["ansicht"]}
        s["beantwortet"] = len(st["antworten"])
        if rolle == "bildschirm":
            s["klasse"] = st["klasse"]
            if st["phase"] in ("bild", "aufloesung") and st["modus"] == "handys":
                s["bild"] = verteilung(aufgabe, st["antworten"].values())
            s["empfehlung"] = empfehlung(st)
        if st["phase"] == "aufloesung":
            letzte = st["ergebnisse"][-1]
            s.update(loesung=aufgabe["loesung"], erklaerung=aufgabe["erklaerung"], meter=letzte["meter"], bonus=letzte["bonus"])
    if st["phase"] == "ende":
        # Zwei schwerste Aufgaben, nur wenn dort wirklich etwas offen blieb.
        schwer = sorted((e for e in st["ergebnisse"] if e["quote"] < 1), key=lambda e: e["quote"])[:2]
        s["schwer"] = [{"titel": e["titel"], "quote": round(100 * e["quote"])} for e in schwer]
        s["gespielt"] = len(st["ergebnisse"])
    if pid in st["spieler"]:
        du = {"name": st["spieler"][pid]["name"], "team": TEAMNAMEN[st["spieler"][pid]["team"]] if st["teams"] > 1 else "",
              "antwort": st["antworten"].get(pid) if st["phase"] != "lobby" else None}
        if st["phase"] == "aufloesung" and du["antwort"] is not None:
            aufgabe = st["aufgaben"][st["nr"]]
            du["felder"] = _felder(aufgabe, du["antwort"])
            if aufgabe["ansicht"]["typ"] == "auswahl":
                du["hinweis"] = aufgabe["wertung"]["hinweise"][du["antwort"][0]]
        s["du"] = du
    return s
