#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Erzeugt die selbst-contained HTML-Dateien: injiziert fern-client.js in Hub, Quiz, Pad und
alle Spiele zwischen die Markierungen <!--__FERN_BEGIN__--> und <!--__FERN_END__-->.

Warum: Die Backend-/Fernsteuerungslogik soll nur an einer Stelle gepflegt werden
(fern-client.js), die HTML-Dateien bleiben dadurch einzeln nach Classroom
hochladbar und offline lauffaehig.

Aufruf:  python3 erzeugen.py
Prueft danach per node --check (falls verfuegbar), ob der erzeugte JS-Syntax ok ist.
"""

import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
WEBROOT = os.path.dirname(BASE)

SPIELE = [
    os.path.join(BASE, n) for n in ("index.html", "quiz.html", "pad.html")
] + [
    os.path.join(WEBROOT, "potenzen/besondere-zahlen-spiele", n)
    for n in ("bingo.html", "wer-bin-ich.html", "sortierspiel.html",
              "mathe-memory.html", "turnier-scoreboard.html")
]

BEGIN = "<!--__FERN_BEGIN__-->"
END = "<!--__FERN_END__-->"


def block(client_js):
    return "%s\n<script>\n%s\n</script>\n%s" % (BEGIN, client_js.rstrip("\n"), END)


def main():
    with open(os.path.join(BASE, "fern-client.js"), encoding="utf-8") as f:
        client = f.read()
    neu = block(client)
    for pfad in SPIELE:
        with open(pfad, encoding="utf-8") as f:
            html = f.read()
        muster = re.compile(re.escape(BEGIN) + r".*?" + re.escape(END), re.S)
        if muster.search(html):
            html = muster.sub(lambda m: neu, html, count=1)
        else:
            # noch keine Markierung: alte eingettete Fernsteuerung ersetzen bzw. vor Haupt-<script> einfuegen
            alt = re.compile(r"<script>\s*/\* Fernsteuerung:.*?return \{ init: init.*?\}\)\(\);\s*</script>", re.S)
            if alt.search(html):
                html = alt.sub(lambda m: neu, html, count=1)
            else:
                html = html.replace("<script>", neu + "\n<script>", 1)
        with open(pfad, "w", encoding="utf-8") as f:
            f.write(html)
        print("aktualisiert:", os.path.relpath(pfad, WEBROOT))
        # Syntax pruefen, falls node verfuegbar (ohne LD_LIBRARY_PATH: das injizierte
        # Library-Verzeichnis macht node in dieser Umgebung unbrauchbar, Audit 2 Befund 15)
        try:
            env = {k: v for k, v in os.environ.items() if k != "LD_LIBRARY_PATH"}
            r = subprocess.run(["node", "--check", os.path.join(BASE, "fern-client.js")],
                               capture_output=True, text=True, timeout=10, env=env)
            if r.returncode != 0:
                print("  WARNUNG node --check:", r.stderr[:300], file=sys.stderr)
        except (OSError, subprocess.SubprocessError):
            pass


if __name__ == "__main__":
    main()
