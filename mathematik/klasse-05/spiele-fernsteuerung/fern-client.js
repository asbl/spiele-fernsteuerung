/* Gemeinsame Backend-, Admin- und Fernsteuer-Logik fuer alle Klassenspiele.
 *
 * Diese Datei ist die EINZIGE Quelle. erzeugt.py injiziert sie in Hub, Quiz, Pad und
 * alle fuenf Spiele (Markierungen __FERN_BEGIN__/__FERN_END__). Danach immer
 * `python3 erzeugen.py` ausfuehren.
 *
 * Backend-Aufloesung: online nur eigene Origin; file:// zusaetzlich lokale HTTP-Backends.
 * ?server= und localStorage werden vor Verwendung validiert und per /api/ping geprueft.
 * Admin-Token: window.FERN_ADMIN, ?admin= (nur file://) oder #admin=... .
 * Admin-Parameter werden vor dem ersten Netzaufruf aus der Adresszeile entfernt.
 * Nur file:// nutzt Query-Admin fuer SSE, weil EventSource keine Header setzen kann.
 */
var Fern = (function () {
  "use strict";
  var KEY_SRV = "fern-server", KEY_CODE = "fern-code", KEY_ADMIN = "fern-admin";
  function qs(n) { return new URLSearchParams(location.search).get(n); }
  function fragment(n) { return new URLSearchParams(location.hash.replace(/^#/, "")).get(n); }
  function saved(k) { try { return (localStorage.getItem(k) || "").trim(); } catch (e) { return ""; } }
  function save(k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  function serverSpeichern(u) { if (serverErlaubt(u)) save(KEY_SRV, u); }
  function codeSpeichern(c) { save(KEY_CODE, c); }
  function basePath() { return window.FERN_BASE_PATH || ""; }
  function url(pfad) { return basePath() + (pfad.charAt(0) === "/" ? pfad : "/" + pfad); }

  function adminUrlBereinigen() {
    try {
      if (!window.history || !history.replaceState) return;
      var params = new URLSearchParams(location.search);
      params.delete("admin");
      var query = params.toString();
      history.replaceState(null, "", location.pathname + (query ? "?" + query : ""));
    } catch (e) {}
  }
  var ADMIN_FRAGMENT = fragment("admin"), ADMIN_QUERY = qs("admin");
  var ADMIN = window.FERN_ADMIN || (location.protocol === "file:" ? ADMIN_QUERY : "") ||
    ADMIN_FRAGMENT || (location.protocol === "file:" ? saved(KEY_ADMIN) : "");
  var CODE = window.FERN_CODE || qs("code") || saved(KEY_CODE) || "";
  var OWNER = window.FERN_OWNER || qs("owner") || "";
  if (ADMIN_FRAGMENT || ADMIN_QUERY) adminUrlBereinigen();
  if (ADMIN_FRAGMENT && location.protocol === "file:") save(KEY_ADMIN, ADMIN);

  function setCode(code) { CODE = String(code || "").trim(); codeSpeichern(CODE); }
  function setAdmin(admin) {
    ADMIN = String(admin || "").trim();
    if (location.protocol === "file:") save(KEY_ADMIN, ADMIN);
  }
  function raum() { return qs("raum") || "klasse"; }

  function serverErlaubt(u) {
    try {
      var ziel = new URL(String(u), location.href);
      if (/^https?:$/.test(location.protocol)) {
        return /^https?:$/.test(ziel.protocol) && ziel.origin === location.origin;
      }
      if (location.protocol === "file:" && ziel.protocol === "http:") {
        var host = ziel.hostname.toLowerCase();
        return host === "localhost" || host === "[::1]" || /\.local$/.test(host) ||
          /^(127\.|10\.|192\.168\.|169\.254\.|172\.(1[6-9]|2[0-9]|3[01])\.)/.test(host);
      }
    } catch (e) {}
    return false;
  }

  function ping(url) {
    url = url.replace(/\/+$/, "");
    if (!serverErlaubt(url)) return Promise.resolve(null);
    var ctl = ("AbortController" in window) ? new AbortController() : null;
    var t = ctl ? setTimeout(function () { ctl.abort(); }, 1500) : null;
    return fetch(url + "/api/ping", { cache: "no-store", signal: ctl ? ctl.signal : undefined })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) { if (t) clearTimeout(t); return (j && j.app === "spiele-fern") ? url : null; })
      .catch(function () { if (t) clearTimeout(t); return null; });
  }
  function serverFinden() {
    var kandidaten = [];
    var p = (qs("server") || "").trim();
    if (p) kandidaten.push(p);
    var origin = /^https?:$/.test(location.protocol) ? location.origin + basePath() : null;
    if (origin) kandidaten.push(origin);
    var s = saved(KEY_SRV);
    if (s) kandidaten.push(s);
    function naechster(i) {
      if (i >= kandidaten.length) return Promise.resolve(null);
      return ping(kandidaten[i]).then(function (ok) {
        if (ok) { serverSpeichern(ok); return ok; }
        return naechster(i + 1);
      });
    }
    return naechster(0);
  }

  function authHeaders() {
    var h = {};
    if (CODE) h["X-Code"] = CODE;
    if (ADMIN) h["X-Admin"] = ADMIN;
    if (OWNER) h["X-Owner"] = OWNER;
    return h;
  }
  function get(server, pfad) {
    if (!serverErlaubt(server)) return Promise.resolve(null);
    return fetch(server + pfad, { headers: authHeaders(), cache: "no-store" })
      .then(function (r) { return r.json(); }).catch(function () { return null; });
  }
  function post(server, pfad, obj) {
    if (!serverErlaubt(server)) return Promise.resolve(null);
    obj = obj || {};
    if (CODE && !obj.code) obj.code = CODE;
    var headers = authHeaders();
    headers["Content-Type"] = "application/json";
    return fetch(server + pfad, { method: "POST", headers: headers, body: JSON.stringify(obj) })
      .catch(function () { return null; });
  }
  function adminSession(server) {
    if (!serverErlaubt(server)) return Promise.resolve(false);
    return post(server, "/api/admin/session", {}).then(function (r) {
      return r ? r.json() : null;
    }).then(function (j) {
      var ok = !!(j && j.ok);
      // Online reicht ab jetzt das HttpOnly-Cookie; Token nicht zusätzlich in jedem Header senden.
      if (ok && location.protocol !== "file:") ADMIN = "";
      return ok;
    }).catch(function () { return false; });
  }

  function path(pfad, params) {
    params = params || {};
    if (CODE && !params.code) params.code = CODE;
    if (OWNER && !params.owner) params.owner = OWNER;
    var query = Object.keys(params).filter(function (k) {
      return params[k] !== undefined && params[k] !== null && params[k] !== "";
    }).map(function (k) {
      return encodeURIComponent(k) + "=" + encodeURIComponent(params[k]);
    }).join("&");
    return pfad + (query ? "?" + query : "");
  }
  function eventUrl(server, pfad, params) {
    if (!serverErlaubt(server)) return "";
    var ziel = server + path(pfad, params);
    if (location.protocol === "file:" && ADMIN) {
      ziel += (ziel.indexOf("?") >= 0 ? "&" : "?") + "admin=" + encodeURIComponent(ADMIN);
    }
    return ziel;
  }

  // Gamepad-Standardbelegung -> Aktionsnamen (ueberall gleich)
  var GP = { 0: "a", 1: "b", 2: "c", 3: "d", 12: "hoch", 13: "runter", 14: "links", 15: "rechts", 9: "weiter", 8: "zurueck" };

  function status(text) {
    var el = document.getElementById("fern-status");
    if (!el) {
      el = document.createElement("div");
      el.id = "fern-status";
      el.style.cssText = "position:fixed;right:10px;bottom:10px;z-index:99;background:rgba(17,24,39,.92);color:#f9fafb;font:600 .8rem system-ui,sans-serif;padding:6px 12px;border-radius:8px;pointer-events:none;max-width:46vw;";
      document.body.appendChild(el);
    }
    el.textContent = text;
  }

  function banner(text, farbe) {
    var b = document.getElementById("fern-banner");
    if (!b) {
      b = document.createElement("div");
      b.id = "fern-banner";
      b.style.cssText = "position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:99;color:#fff;font:900 clamp(1.2rem,5vw,2.2rem) system-ui,sans-serif;padding:14px 28px;border-radius:14px;box-shadow:0 8px 24px rgba(0,0,0,.35);display:none;";
      document.body.appendChild(b);
    }
    b.textContent = text;
    b.style.background = farbe || "#16a34a";
    b.style.display = "block";
    clearTimeout(b._t);
    b._t = setTimeout(function () { b.style.display = "none"; }, 4000);
  }

  function init(opts) {
    var gpAlt = {};
    // Controller wird IMMER initialisiert, auch ohne Serververbindung (Gamepad-API lokal)
    setInterval(function () {
      if (!navigator.getGamepads) return;
      var pads = navigator.getGamepads();
      for (var i = 0; i < pads.length; i++) {
        var p = pads[i];
        if (!p || !p.connected) continue;
        for (var b = 0; b < p.buttons.length; b++) {
          var akt = GP[b];
          if (!akt) continue;
          var key = i + ":" + b;
          var ged = p.buttons[b].pressed;
          if (ged && !gpAlt[key]) {
            gpAlt[key] = true;
            if (opts.onTaste) opts.onTaste(akt, "Controller");
            status("Controller -> " + akt);
          } else if (!ged) { delete gpAlt[key]; }
        }
      }
    }, 50);

    serverFinden().then(function (server) {
      if (!server) return; // kein Backend erreichbar: lokal weiterspielen
      adminSession(server).then(function (ok) {
        if (!ok) { status("Admin-Anmeldung erforderlich"); return; }
        var spiel = String(opts.spiel || "");
        var rm = raum();
        var es = new EventSource(eventUrl(server, "/api/fern/events", {
          spiel: spiel, raum: rm, rolle: "bildschirm"
        }));
        es.onmessage = function (ev) { // Server sendet unbenannte Events -> onmessage
          var d;
          try { d = JSON.parse(ev.data); } catch (e) { return; }
          if (d.art === "taste" && opts.onTaste) {
            opts.onTaste(d.taste, d.name || "Handy");
            status("Fern: " + (d.name || "?") + " -> " + d.taste);
          } else if (d.art === "spieler") {
            status("Fern aktiv · " + d.spieler.length + " Geraete: " + d.spieler.join(", "));
          }
        };
        var letzter = null;
        setInterval(function () {
          if (!opts.gibZustand) return;
          var z = opts.gibZustand();
          if (!z) return;
          var s = JSON.stringify(z);
          if (s !== letzter) {
            letzter = s;
            post(server, "/api/fern/zustand", { spiel: spiel, raum: rm, zustand: z });
          }
        }, 700);
        status("Fernsteuerung aktiv (" + spiel + ", Raum " + rm + ")");
      });
    });
  }

  return {
    init: init, serverFinden: serverFinden, serverErlaubt: serverErlaubt, ping: ping, get: get, post: post,
    adminSession: adminSession, path: path, eventUrl: eventUrl, url: url,
    basePath: basePath, raum: raum, setCode: setCode, setAdmin: setAdmin,
    serverSpeichern: serverSpeichern, codeSpeichern: codeSpeichern,
    status: status, banner: banner, GP: GP,
    get server() { return saved(KEY_SRV); }, get code() { return CODE; }, get admin() { return ADMIN; },
    get owner() { return OWNER; }
  };
})();
