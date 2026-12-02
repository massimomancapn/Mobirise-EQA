/*!
 * lang-select.js - Mulan static i18n (v1.0)
 *
 * Da usare con i siti generati da tools/i18n_build.py (pagine statiche per
 * lingua: root = lingua di default, <lang>/ = una cartella per lingua).
 *
 * Cosa fa:
 *  1. legge assets/i18n/manifest.json (generato da mulan.py);
 *  2. aggiorna/crea il selettore lingua nel menu;
 *  3. opzionale: alla PRIMA visita reindirizza il browser verso la lingua
 *     del browser, se disponibile (una sola volta per sessione, mai se
 *     l'utente ha gia' scelto una lingua dal menu).
 *
 * Funziona con Mobirise (selettore ul.navbar-nav.nav-dropdown, classi
 * display-4/text-black) e con HTML generico (fallback su nav/header,
 * menu inline se Bootstrap non e' presente).
 *
 * Includerlo alla fine del <body> di ogni pagina (via Mobirise "before </body>"
 * o copiandolo in assets/js/ e aggiungendo il tag script).
 */
(function () {
  "use strict";

  var CHOICE_KEY = "mulan-lang-choice";
  var REDIRECT_KEY = "mulan-lang-redirected";

  function fetchFirst(urls) {
    return urls.reduce(function (chain, url) {
      return chain.then(function (res) {
        if (res) return res;
        return fetch(url).then(function (r) { return r.ok ? r : null; })
                         .catch(function () { return null; });
      });
    }, Promise.resolve(null));
  }

  function loadManifest() {
    return fetchFirst([
      "assets/i18n/manifest.json",
      "../assets/i18n/manifest.json"
    ]).then(function (res) {
      if (!res) throw new Error("manifest.json non trovato");
      return res.json();
    });
  }

  function availableCodes(manifest) {
    if (manifest && manifest.languages && manifest.languages.length) {
      return manifest.languages;
    }
    if (manifest && manifest.available_languages) {
      return manifest.available_languages.map(function (c) {
        return { code: c, label: c.toUpperCase() };
      });
    }
    return [];
  }

  function currentPage() {
    var name = window.location.pathname.split("/").pop();
    if (!name || !/\.html?$/i.test(name)) name = "index.html";
    return name;
  }

  function currentLang(manifest, codes) {
    var htmlLang = (document.documentElement.getAttribute("lang") || "")
      .toLowerCase().slice(0, 2);
    if (codes.some(function (l) { return l.code === htmlLang; })) return htmlLang;

    var seg = window.location.pathname.split("/");
    for (var i = seg.length - 2; i >= 0; i--) {
      var s = (seg[i] || "").toLowerCase();
      if (/^[a-z]{2}$/.test(s) && codes.some(function (l) { return l.code === s; })) {
        return s;
      }
    }
    return (manifest && manifest.default_language) || htmlLang || "en";
  }

  function targetHref(current, code, manifest) {
    var page = currentPage();
    var isDefault = current === manifest.default_language;
    if (isDefault) {
      return code === manifest.default_language ? page : code + "/" + page;
    }
    return code === manifest.default_language ? "../" + page : "../" + code + "/" + page;
  }

  function pickNav() {
    var selectors = [
      "ul.navbar-nav.nav-dropdown",
      "nav ul.navbar-nav",
      "header nav ul",
      "nav ul"
    ];
    for (var i = 0; i < selectors.length; i++) {
      var el = document.querySelector(selectors[i]);
      if (el) return el;
    }
    return null;
  }

  function rememberChoice(code) {
    try { localStorage.setItem(CHOICE_KEY, code); } catch (e) { /* privacy mode */ }
  }

  function buildMenu(manifest, codes, current) {
    var navList = pickNav();
    if (!navList) return;

    var existing = navList.querySelector("[data-mulan-lang-menu]");
    if (existing) existing.remove();

    var bootstrap = typeof window.bootstrap !== "undefined" ||
                    typeof window.$ !== "undefined" && window.$.fn && window.$.fn.dropdown;

    if (bootstrap) {
      var li = document.createElement("li");
      li.className = "nav-item dropdown";
      li.setAttribute("data-mulan-lang-menu", "1");

      var a = document.createElement("a");
      a.className = "nav-link link text-black display-4 dropdown-toggle";
      a.href = "#";
      a.setAttribute("role", "button");
      a.setAttribute("data-bs-toggle", "dropdown");
      a.setAttribute("aria-haspopup", "true");
      a.setAttribute("aria-expanded", "false");
      a.innerText = "\uD83C\uDF10 Languages";

      var dropdown = document.createElement("div");
      dropdown.className = "dropdown-menu";

      codes.forEach(function (l) {
        var item = document.createElement("a");
        item.className = "dropdown-item text-black display-4";
        item.href = targetHref(current, l.code, manifest);
        item.setAttribute("data-mulan-lang", l.code);
        item.innerText = l.code === current ? "\u2714\uFE0F " + l.label : l.label;
        if (l.code === current) item.setAttribute("aria-current", "true");
        item.addEventListener("click", function () { rememberChoice(l.code); });
        dropdown.appendChild(item);
      });

      li.appendChild(a);
      li.appendChild(dropdown);
      navList.appendChild(li);
    } else {
      var liPlain = document.createElement("li");
      liPlain.className = "nav-item";
      liPlain.setAttribute("data-mulan-lang-menu", "1");

      codes.forEach(function (l, idx) {
        var item = document.createElement("a");
        item.className = "nav-link link text-black display-4";
        item.href = targetHref(current, l.code, manifest);
        item.setAttribute("data-mulan-lang", l.code);
        item.innerText = l.code === current ? "\u2714\uFE0F " + l.label : l.label;
        if (l.code === current) item.setAttribute("aria-current", "true");
        item.addEventListener("click", function () { rememberChoice(l.code); });
        if (idx > 0) {
          liPlain.appendChild(document.createTextNode(" | "));
        }
        liPlain.appendChild(item);
      });
      navList.appendChild(liPlain);
    }
  }

  function maybeRedirect(manifest, codes, current) {
    var options = (manifest && manifest.options) || {};
    if (options.auto_redirect === false) return;

    var wanted = null;
    try { wanted = localStorage.getItem(CHOICE_KEY); } catch (e) { /* privacy mode */ }
    if (wanted) return;

    var already = null;
    try { already = sessionStorage.getItem(REDIRECT_KEY); } catch (e) { /* privacy mode */ }
    if (already) return;

    if (current !== manifest.default_language) return;

    var browserLang = (navigator.language || navigator.userLanguage || "")
      .toLowerCase().slice(0, 2);
    if (!browserLang || browserLang === manifest.default_language) return;
    if (!codes.some(function (l) { return l.code === browserLang; })) return;

    try { sessionStorage.setItem(REDIRECT_KEY, "1"); } catch (e) { /* privacy mode */ }
    window.location.replace(targetHref(current, browserLang, manifest));
  }

  function init(manifest) {
    var codes = availableCodes(manifest);
    if (!codes.length) return;
    var current = currentLang(manifest, codes);
    buildMenu(manifest, codes, current);
    maybeRedirect(manifest, codes, current);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      loadManifest().then(init).catch(function (err) {
        console.warn("[mulan] selettore lingua non attivo:", err.message);
      });
    });
  } else {
    loadManifest().then(init).catch(function (err) {
      console.warn("[mulan] selettore lingua non attivo:", err.message);
    });
  }
})();
