/*!
 * lang-select.js - Mulan static i18n (v1.1)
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

  function navLinkClasses(navList) {
    // eredita le classi delle voci di menu esistenti del sito (colori inclusi)
    var links = navList.querySelectorAll("li > a");
    for (var i = 0; i < links.length; i++) {
      var cls = (links[i].className || "").trim();
      if (cls && cls.indexOf("dropdown-toggle") === -1) return cls;
    }
    return "nav-link link display-4";
  }

  function dropdownItemClasses(navList, navCls) {
    var existing = document.querySelector(".dropdown-menu .dropdown-item");
    if (existing && existing.className) return existing.className.trim();
    return (navCls + " dropdown-item").replace(/\s+/g, " ");
  }

  function closeLangMenu(li) {
    if (!li) return;
    var menu = li.querySelector(".dropdown-menu");
    if (menu) {
      menu.classList.remove("show");
      if (menu.style.display) menu.style.display = "none";
    }
    var toggle = li.querySelector("[aria-expanded]");
    if (toggle) toggle.setAttribute("aria-expanded", "false");
    li.classList.remove("open"); // Bootstrap 3
    // Mobirise imposta un'altezza inline sul collapse del menu mobile:
    // va azzerata, altrimenti il menu resta alto come col dropdown aperto
    var nav = li.closest(".navbar-collapse, .collapse");
    if (nav) {
      nav.classList.remove("show", "collapsing");
      nav.style.height = "";
    }
    var toggler = document.querySelector('.navbar-toggler[aria-expanded="true"]');
    if (toggler) toggler.setAttribute("aria-expanded", "false");
  }

  function buildMenu(manifest, codes, current) {
    var navList = pickNav();
    if (!navList) return;

    var existing = navList.querySelector("[data-mulan-lang-menu]");
    if (existing) existing.remove();

    var navCls = navLinkClasses(navList);
    var itemCls = dropdownItemClasses(navList, navCls);
    var bootstrapDropdown = (typeof window.bootstrap !== "undefined" &&
                             window.bootstrap && window.bootstrap.Dropdown) ||
                            (typeof window.$ !== "undefined" && window.$ &&
                             window.$.fn && window.$.fn.dropdown);

    var li = document.createElement("li");
    li.className = "nav-item dropdown";
    li.setAttribute("data-mulan-lang-menu", "1");

    var a = document.createElement("a");
    a.className = navCls + " dropdown-toggle";
    a.href = "#";
    a.setAttribute("role", "button");
    a.setAttribute("aria-haspopup", "true");
    a.setAttribute("aria-expanded", "false");
    a.innerText = "\uD83C\uDF10 Languages";

    var dropdown = document.createElement("div");
    dropdown.className = "dropdown-menu";
    var manualMenu = !bootstrapDropdown;
    if (manualMenu) dropdown.style.display = "none"; // siti senza Bootstrap

    codes.forEach(function (l) {
      var item = document.createElement("a");
      item.className = itemCls;
      item.href = targetHref(current, l.code, manifest);
      item.setAttribute("data-mulan-lang", l.code);
      item.innerText = l.code === current ? "\u2714\uFE0F " + l.label : l.label;
      if (l.code === current) item.setAttribute("aria-current", "true");
      item.addEventListener("click", function () {
        rememberChoice(l.code);
        closeLangMenu(li);
      });
      dropdown.appendChild(item);
    });

    a.addEventListener("click", function (ev) {
      ev.preventDefault();
      var isOpen = dropdown.classList.contains("show") ||
                   li.classList.contains("open");
      if (isOpen) {
        closeLangMenu(li);
        return;
      }
      if (bootstrapDropdown) {
        // Bootstrap 4/5 apre da solo via data-toggle/data-bs-toggle (delegato)
      } else {
        dropdown.classList.add("show");
        dropdown.style.display = "";
        a.setAttribute("aria-expanded", "true");
      }
    });

    // chiusura quando Bootstrap chiude il dropdown: azzera l'altezza del menu
    li.addEventListener("hidden.bs.dropdown", function () { closeLangMenu(li); });

    // click fuori dal selettore: chiudi
    document.addEventListener("click", function (ev) {
      if (!li.contains(ev.target)) closeLangMenu(li);
    });
    document.addEventListener("keydown", function (ev) {
      if (ev.key === "Escape") closeLangMenu(li);
    });

    // compatibilita' Bootstrap 4 (data-toggle) e 5 (data-bs-toggle)
    a.setAttribute("data-toggle", "dropdown");
    a.setAttribute("data-bs-toggle", "dropdown");

    li.appendChild(a);
    li.appendChild(dropdown);
    navList.appendChild(li);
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
