#!/usr/bin/env python3
"""Post-production: turn a published Mobirise site into per-language static sites.

Usage:
  python i18n_build.py --site <published-folder> --out <output-folder> \
      --translations translations.json --images i18n-images.json \
      --base-url https://equal-arts.eu

Input:
  <published-folder>/        output of Mobirise "Publish" (index.html, assets/, ...)
  translations.json          {"languages": ["en","es"],
                              "strings": {"<key>": {"en": "...", "es": "..."}}}
  i18n-images.json           produced by i18n_scan.py, with 'variants' filled in

Output:
  <output-folder>/           default language, untouched except hreflang/lang
  <output-folder>/<lang>/    one folder per language

Text replacement strategy:
  1. elements carrying data-i18n="<key>" (Mobirise keeps data-* attributes
     in published HTML) are replaced by their translation;
  2. any element whose visible text equals the source text of a key (exact
     match after whitespace normalization) is replaced as a fallback, so
     menus/buttons are covered even if attributes were stripped;
  3. <title> and meta description use the pagetitle_/metadescr_ keys;
  4. <html lang> is set for every language page;
  5. hreflang alternate links are injected in every page (default + languages).

Images: for every manifest entry with a variant for the language, the variant
file is copied next to the default image (suffixed -<lang>) and the <img src>
is rewritten. Requires: pip install beautifulsoup4
"""
import argparse
import json
import os
import re
import shutil
import sys
import time
from pathlib import Path

from bs4 import BeautifulSoup, Comment

try:
    import js_strings
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        import js_strings
    except ImportError:
        js_strings = None


def find_config(name: str) -> Path:
    """File di configurazione: prima la cartella del PROGETTO (cwd),
    poi la cartella tools/ come fallback."""
    local = Path.cwd() / name
    if local.exists():
        return local
    return Path(__file__).resolve().parent / name

TEXT_KEYS = ("pagetitle_", "metadescr_")
I18N_ATTRS = ("placeholder", "alt", "title", "aria-label")


def normalize(s):
    return re.sub(r"\s+", " ", s or "").strip()


def text_of(el):
    return normalize(el.get_text())


# --- TERMINI PROTETTI (no-translate-config.json) -----------------------
NO_TRANSLATE_FILE = Path(__file__).with_name("no-translate-config.json")
_PROTECTED = None


def protected_terms():
    global _PROTECTED
    if _PROTECTED is None:
        try:
            _PROTECTED = json.loads(
                NO_TRANSLATE_FILE.read_text(encoding="utf-8")).get(
                "protected_terms", [])
        except Exception:
            _PROTECTED = []
    return _PROTECTED


def _flex(s):
    """Confronto tollerante: maiuscole/minuscole, spazi e trattini
    equivalenti ('Equal Arts' == 'Equal-Arts' == 'equal arts')."""
    return re.sub(r"[\s\-]+", " ", s or "").casefold()


def translation_ok(source, translation):
    """False se la traduzione perde un termine protetto presente nella
    sorgente (es. 'Equal-Arts' -> 'Arti Pari', 'Erasmus+' -> 'Erasmo+'):
    in quel caso non si applica e resta il testo originale. Guarisce
    anche le traduzioni sbagliate gia' presenti nel database."""
    if not translation:
        return True
    fs = _flex(source)
    for term in protected_terms():
        ft = _flex(term)
        if ft and ft in fs and ft not in _flex(translation):
            return False
    return True


def _has_text(el):
    return bool(el.get_text(strip=True))


def _leaf_with_text(el):
    """Vero solo per gli elementi che portano testo e non contengono
    a loro volta discendenti con testo (le vere 'foglie' di testo)."""
    if not _has_text(el):
        return False
    return not any(_has_text(d) for d in el.find_all(True))


# controlli di form: non devono MAI essere distrutti o spostati dalla
# traduzione (un contenitore taggato/matchato per errore non puo'
# cancellare la textbox, il bottone o il checkbox del form)
_FORM_CONTROLS = ("input", "select", "textarea")


def _contains_form_control(el):
    return el.find(_FORM_CONTROLS) is not None


def _ci_index(by_source):
    """Indice case-insensitive del fallback, costruito una sola volta e
    memoizzato dentro il dict stesso (chiave non-stringa)."""
    idx = by_source.get(("__ci__",))
    if idx is None:
        idx = {}
        for s, v in by_source.items():
            if isinstance(s, str):
                idx.setdefault(s.casefold(), v)
        by_source[("__ci__",)] = idx
    return idx


# caratteri tipografici che Mobirise/editori variano da una versione
# all'altra (o dall'incollamento): vanno confrontati come equivalenti
_TYPO_MAP = str.maketrans({
    "\u2018": "'", "\u2019": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2033": '"',
    "\u2013": "-", "\u2014": "-", "\u2212": "-",
    "\u2026": "...", "\u00a0": " ",
})


def _norm_key(s):
    """Chiave di confronto 'permissiva' del fallback: caratteri
    tipografici unificati (apostrofo/virgolette curve, trattini,
    puntini di sospensione, nbsp), spazi collassati e maiuscole/
    minuscole ignorate. Due testi con la stessa sostanza producono
    la stessa chiave."""
    s = (s or "").translate(_TYPO_MAP).replace("\u200b", "")
    return re.sub(r"\s+", " ", s).strip().casefold()


def _norm_index(by_source):
    """Indice normalizzato (oltre che case-insensitive) del fallback:
    gestisce le differenze tipografiche tra il testo pubblicato e il DB
    (es. apostrofo curvo vs dritto). Memoizzato come _ci_index."""
    idx = by_source.get(("__norm__",))
    if idx is None:
        idx = {}
        for s, v in by_source.items():
            if isinstance(s, str) and not s.startswith("re:"):
                idx.setdefault(_norm_key(s), v)
        by_source[("__norm__",)] = idx
    return idx


def _pattern_index(by_source):
    """Voci 'pattern' (source = 're:' + espressione regolare, fullmatch
    sul testo): riconoscono il TIPO di frase invece del testo esatto,
    cosi' restano valide anche se Mobirise cambia la formulazione.
    Memoizzato come _ci_index."""
    pats = by_source.get(("__pat__",))
    if pats is None:
        pats = []
        for s, v in by_source.items():
            if (isinstance(s, str) and s.startswith("re:")
                    and isinstance(v, dict)):
                try:
                    pats.append((re.compile(s[3:]), v))
                except re.error:
                    pass
        by_source[("__pat__",)] = pats
    return pats


def _frag_norm_index(by_source):
    """Indice normalizzato dei SOLO frammenti (attr='textfragment').
    Memoizzato come _ci_index."""
    idx = by_source.get(("__fragnorm__",))
    if idx is None:
        idx = {}
        for s, v in by_source.items():
            if (isinstance(s, str) and isinstance(v, dict)
                    and v.get("attr") == "textfragment"
                    and not s.startswith("re:")):
                idx.setdefault(_norm_key(s), v)
        by_source[("__fragnorm__",)] = idx
    return idx


def replace_element_text(el, translation):
    if el.name == "img":
        return
    # 1) rimuove i nodi testo diretti
    for child in list(el.children):
        if isinstance(child, str):
            child.extract()
    # 2) elementi figli che contengono ancora testo: contano solo le
    #    FOGLIE (un <h3><strong>Titolo</strong></h3> e' una struttura
    #    semplice, non complessa: antenati e discendenti condividono
    #    lo stesso testo e non vanno contati due volte)
    text_elems = [c for c in el.find_all(True) if _leaf_with_text(c)]
    if len(text_elems) > 1:
        # struttura complessa (piu' frammenti): pulizia totale per evitare
        # duplicati del testo originale accanto alla traduzione
        # MAI se dentro ci sono controlli di form (input/select/textarea):
        # la pulizia totale cancellerebbe textbox/bottone/checkbox
        if _contains_form_control(el):
            return
        for child in list(el.children):
            child.extract()
        el.append(translation)
        return
    # 3) rimuove gli orfani senza testo (es. <br> o span vuoti rimasti
    #    all'inizio: creano una riga vuota e aumentano la distanza titolo/testo)
    #    MAI i contenitori di controlli di form (la <div> della textbox:
    #    rimuoverla farebbe sparire la casella di testo)
    for child in list(el.children):
        if (not isinstance(child, str) and not _has_text(child)
                and not (hasattr(child, "find") and _contains_form_control(child))):
            child.extract()
    if text_elems:
        # unico contenitore di formattazione (es. <h4><b>Titolo</b></h4>):
        # la traduzione entra al suo interno, stile preservato
        inner = text_elems[0]
        for child in list(inner.children):
            child.extract()
        inner.append(translation)
    else:
        el.append(translation)


def translate_page(soup, strings, lang):
    hits = 0
    for el in soup.find_all(attrs={"data-i18n": True}):
        if el.find(attrs={"data-i18n": True}):
            continue  # contenitore con discendenti taggati: la traduzione
                      # dei fogli copre tutto il testo; applicare anche la
                      # chiave del contenitore CANCELLEREBBE la struttura
                      # (style/card/icone) riducendo il blocco a testo secco
        key = el["data-i18n"]
        tr = strings.get(key, {}).get(lang)
        if (tr and el.name != "img"
                and translation_ok(strings.get(key, {}).get("source", ""), tr)):
            replace_element_text(el, tr)
            hits += 1
    return hits


def translate_attrs(soup, strings, lang):
    """Traduce gli attributi marcati con data-i18n-<attributo>="<key>".
    VALE PER QUALSIASI attributo (placeholder, alt, title, aria-label,
    ma anche data-cookie-text e simili assegnati da tag_publish_strings):
    un solo meccanismo uniforme."""
    hits = 0
    for el in soup.find_all(True):
        for attr, key in list(el.attrs.items()):
            if not isinstance(key, str) or not attr.startswith("data-i18n-"):
                continue
            target = attr[len("data-i18n-"):]
            if not target:
                continue
            tr = strings.get(key, {}).get(lang)
            if tr and translation_ok(strings.get(key, {}).get("source", ""), tr):
                el[target] = tr
                hits += 1
    return hits


def build_js_map(strings, lang):
    """Mappa testo-sorgente -> traduzione per le stringhe JS
    (chiavi 'js_<hash>' create da mulan tag)."""
    js_map = {}
    for v in (strings or {}).values():
        if not isinstance(v, dict):
            continue
        src, tr = v.get("source"), v.get(lang)
        if src and tr and translation_ok(src, tr):
            js_map.setdefault(src.strip(), tr)
    return js_map


def translate_js_inline(soup, js_map):
    """Sostituisce i testi traducibili negli <script> inline della pagina.
    I template literal ${...} non vengono toccati."""
    if not js_map or js_strings is None:
        return 0
    hits = 0
    for sc in soup.find_all("script"):
        if sc.get("src"):
            continue
        code = sc.string
        if not code:
            continue
        new_code, k = js_strings.replace_strings(str(code), js_map)
        if k:
            sc.string.replace_with(new_code)
            hits += k
    return hits


def translate_by_source(soup, by_source, lang, strings=None):
    strings = strings or {}
    hits = 0
    for el in soup.find_all(True):
        if el.name in ("script", "style", "html", "head", "body", "title"):
            continue
        # <head> ha come get_text() il solo testo del <title>: se lo
        # lasciassimo passare, la sua "traduzione" cancellerebbe tutti
        # i <link> CSS e i <meta> della pagina (bug della grafica sparita)
        k = el.get("data-i18n")
        if k and k in strings:
            continue
        # mai tradurre elementi che CONTENGONO controlli di form:
        # replace_element_text e' pensato per il testo puro, un contenitore
        # taggato/matchato per errore cancellerebbe la textbox/il bottone
        if _contains_form_control(el):
            continue
        t = text_of(el)
        if not t:
            continue
        entry = by_source.get(t)
        if entry is None:
            # corrispondenza case-insensitive: il testo pubblicato puo'
            # differire dal DB solo per maiuscole/minuscole (es. una
            # correzione fatta in Mobirise dopo il tag, 'Kick-Off' vs
            # 'Kick-off')
            entry = _ci_index(by_source).get(t.casefold())
        if entry is None:
            # corrispondenza normalizzata: differenze tipografiche
            # (apostrofo/virgolette curve, trattini, nbsp, spazi)
            entry = _norm_index(by_source).get(_norm_key(t))
        if entry is None:
            # voci 're:' (pattern): riconoscono il tipo di frase,
            # non il testo esatto
            for pat, e in _pattern_index(by_source):
                if pat.fullmatch(t):
                    entry = e
                    break
        if entry is not None and entry.get("attr") == "textfragment":
            continue  # i frammenti si traducono solo nodo di testo per nodo
        if entry:
            # se un discendente ha lo STESSO testo, l'elemento giusto
            # e' quello piu' interno: qui non si tocca nulla, altrimenti
            # la pulizia del contenitore distruggerebbe i tag interni
            # (<h3>, <strong>, markup dei plugin come i countdown)
            if any(text_of(d) == t for d in el.find_all(True)):
                continue
            tr = entry.get(lang)
            if (tr and el.name != "img"
                    and translation_ok(entry.get("source", t), tr)):
                replace_element_text(el, tr)
                hits += 1
    return hits


def translate_text_fragments(soup, by_source, lang):
    """Terzo livello di fallback: traduce i NODI DI TESTO puri marcati
    attr='textfragment' in publish-strings.json. Serve per i testi
    GDPR/cookie che Mobirise genera al publish, dove la frase e' spezzata
    dai link (<span>By continuing you agree to our <a>Terms of Service</a>
    and <a>Privacy Policy</a>.</span>): si traduce solo il testo tra i
    link, che restano intatti. Corrispondenza ESATTA sul nodo; per i
    frammenti LUNGHI (>= 10 caratteri normalizzati) si accetta anche la
    corrispondenza normalizzata (maiuscole, apostrofi tipografici,
    spazi): i frammenti corti e generici tipo " and " restano a
    corrispondenza esatta per evitare falsi positivi."""
    hits = 0
    for node in soup.find_all(string=True):
        parent = node.parent
        if parent is None or parent.name in ("script", "style"):
            continue
        txt = str(node)
        entry = by_source.get(txt)
        if entry is None or entry.get("attr") != "textfragment":
            nk = _norm_key(txt)
            entry = _frag_norm_index(by_source).get(nk) \
                if len(nk) >= 10 else None
        if entry is None or entry.get("attr") != "textfragment":
            continue
        tr = entry.get(lang)
        if tr and translation_ok(entry.get("source", txt), tr):
            node.replace_with(tr)
            hits += 1
    # attributi del cookie-alert di Mobirise: il testo del banner vive in
    # data-cookie-text (con HTML escapato: "... &lt;a href='privacy.html'&gt;
    # cookie policy&lt;/a&gt;.") e nei bottoni data-cookie-textbutton /
    # data-cookie-rejecttext: si applicano le stesse sostituzioni al valore
    COOKIE_ATTRS = ("data-cookie-text", "data-cookie-textbutton",
                    "data-cookie-rejecttext")
    for el in soup.find_all(attrs={"data-cookie-text": True}):
        for attr in COOKIE_ATTRS:
            val = el.get(attr)
            if not val:
                continue
            new = val
            for s, entry in by_source.items():
                if (isinstance(s, str) and isinstance(entry, dict)
                        and entry.get("attr") in ("text", "textfragment")
                        and s in new):
                    tr = entry.get(lang)
                    if tr and translation_ok(entry.get("source", s), tr):
                        new = new.replace(s, tr)
            if new != val:
                el[attr] = new
                hits += 1
    return hits


def tag_publish_strings(soup, by_source):
    """UNIFICAZIONE VIA data-i18n: i testi generati da Mobirise al
    publish (popup cookie, GDPR) non esistono nel project.mobirise,
    quindi 'mulan.py tag' non puo' assegnargli una chiave. Questa fase
    li TAGGA a build-time: assegna data-i18n="<key>" agli elementi e
    data-i18n-<attributo>="<key>" agli attributi riconosciuti, con le
    stesse regole di match usate ovunque (esatto -> normalizzato ->
    pattern 're:' con fullmatch). La traduzione poi avviene con lo
    STESSO meccanismo a chiavi di translate_page/translate_attrs:
    nell'HTML finale ogni testo tradotto porta la sua chiave, quindi
    si vede sempre 'quale chiave' ha prodotto quel testo.

    Le chiavi arrivano dal campo "key" delle voci di
    publish-strings.json; le voci SENZA "key" restano sui fallback
    precedenti (translate_by_source / translate_text_fragments).

    Il popup cookie viene individuato per STRUTTURA (id/classi/
    attributi contenenti 'cookie', stabili tra le versioni) e i suoi
    testi rimasti senza corrispondenza vengono SEGNALATI in output.

    Ritorna (chiavi assegnate, testi cookie senza corrispondenza).
    """
    def _match_raw(text):
        """Voce corrispondente (con o senza key), o None."""
        e = by_source.get(text) or _norm_index(by_source).get(_norm_key(text))
        if isinstance(e, dict):
            return e
        for pat, e in _pattern_index(by_source):
            if pat.fullmatch(text.strip()):
                return e
        return None

    containers = []
    seen = set()
    for found in (soup.find_all(id=re.compile("cookie", re.I)),
                  soup.find_all(class_=re.compile("cookie", re.I)),
                  soup.find_all(attrs={"data-cookie-text": True})):
        for el in found:
            if id(el) not in seen:
                seen.add(id(el))
                containers.append(el)

    ntag = 0
    unmatched = []

    # --- 1) popup cookie: tag dei testi visibili (rilevamento strutturale)
    # i contenitori possono essere annidati (#cookie-dialog contiene
    # .cookie-wrapper): si raccolgono i nodi di testo UNA volta sola
    nodes = []
    seen_nodes = set()
    for el in containers:
        for node in el.find_all(string=True):
            if id(node) not in seen_nodes:
                seen_nodes.add(id(node))
                nodes.append(node)
    for node in nodes:
        parent = node.parent
        if parent is None or parent.name in ("script", "style"):
            continue
        txt = str(node)
        if not txt.strip():
            continue
        e = _match_raw(txt)
        if e is not None and e.get("key") and e.get("attr") != "textfragment":
            if not parent.get("data-i18n"):
                parent["data-i18n"] = e["key"]
                ntag += 1
        elif e is None and re.search(r"[A-Za-z]{3}", txt):
            unmatched.append(txt.strip())

    # --- 2) attributi del popup cookie: data-i18n-<attributo>
    # solo se il valore corrisponde INTERO (il valore con HTML escapato
    # tipo '... <a href=...>cookie policy</a>.' resta al fallback a
    # sottostringa di translate_text_fragments, che preserva i link)
    for el in soup.find_all(attrs={"data-cookie-text": True}):
        for attr in ("data-cookie-text", "data-cookie-textbutton",
                     "data-cookie-rejecttext"):
            val = el.get(attr)
            if not val or el.get(f"data-i18n-{attr}"):
                continue
            e = _match_raw(val)
            if e is not None and e.get("key") and e.get("attr") != "textfragment":
                el[f"data-i18n-{attr}"] = e["key"]
                ntag += 1

    # --- 3) voci 'text' di publish-strings su QUALSIASI elemento della
    # pagina (GDPR newsletter, link Privacy Policy, ...): stesso tag,
    # stessa traduzione via chiavi. Vince l'elemento piu' interno.
    for el in soup.find_all(True):
        if el.name in ("script", "style", "html", "head", "body",
                       "title", "img"):
            continue
        if el.get("data-i18n"):
            continue
        t = text_of(el)
        if not t:
            continue
        if any(text_of(d) == t for d in el.find_all(True)):
            continue  # vince il discendente con lo stesso testo
        e = _match_raw(t)
        if e is not None and e.get("key") and e.get("attr") != "textfragment":
            el["data-i18n"] = e["key"]
            ntag += 1

    return ntag, unmatched


def translate_page_meta(soup, strings, lang, page_stem):
    tr = strings.get(f"pagetitle_{page_stem}", {}).get(lang)
    if tr and soup.title:
        soup.title.string = tr
    tr = strings.get(f"metadescr_{page_stem}", {}).get(lang)
    if tr:
        meta = soup.find("meta", attrs={"name": "description"})
        if meta:
            meta["content"] = tr


def rewrite_images(soup, images_by_src, lang, published_root):
    for img in soup.find_all("img"):
        src = img.get("src", "")
        if not src or src.startswith("data:"):
            continue
        rel = re.sub(r"^(\.\./)+|^\./", "", src)
        entry = images_by_src.get(rel) or images_by_src.get(src)
        if not entry:
            continue
        variant = entry.get("variants", {}).get(lang)
        if not variant:
            continue
        variant_path = Path(variant)
        if not variant_path.is_absolute():
            variant_path = Path(entry.get("_manifest_dir", ".")) / variant_path
        if not variant_path.exists():
            print(f"  ! variant missing: {variant}")
            continue
        stem, suffix = Path(rel).stem, Path(rel).suffix
        target_rel = f"{entry.get('dest', 'assets/images').rstrip('/')}/{stem}-{lang}{suffix}"
        target_abs = published_root / target_rel
        target_abs.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(variant_path, target_abs)
        img["src"] = target_rel
        alts = entry.get("alts", {})
        if lang in alts:
            img["alt"] = alts[lang]


def promote_deferred_assets(soup):
    """Promuove gli attributi differiti di Mobirise a attributi reali.

    Il publish di Mobirise scrive i CSS come <link data-href="..."> e gli
    script come <script type="text/plain" data-src="..."> (caricamento
    differito), contando su uno script attivatore che puo' mancare. Per
    pagine statiche autosufficienti promuoviamo tutto a href/src reali:
    gli attributi data-* spariscono e niente dipende piu' da JS.
    Gli script inline volutamente disabilitati (type="text/plain" senza
    src) restano disabilitati.
    """
    n = 0
    for el in soup.find_all(True):
        for dattr, attr in (("data-href", "href"), ("data-src", "src")):
            val = el.get(dattr)
            if not val or el.get(attr):
                continue
            el[attr] = val
            del el[dattr]
            n += 1
        if el.name == "script" and el.get("type") == "text/plain" \
                and el.get("src"):
            del el["type"]
            n += 1
    return n


def relink_shared_assets(soup, base_url=""):
    """Point asset and internal-page references to the parent folder.

    Gestisce anche i riferimenti assoluti al dominio del sito
    (es. publish FTP di Mobirise: https://dominio.eu/assets/...).
    """
    n = 0
    base = base_url.rstrip("/") if base_url else ""
    for el in soup.find_all(True):
        if el.name == "link":
            rels = el.get("rel") or []
            if isinstance(rels, str):
                rels = rels.split()
            if "alternate" in rels or "canonical" in rels or el.get("hreflang"):
                continue  # hreflang/canonical: URL assoluti voluti, non si toccano
        for attr in ("href", "src", "srcset", "data-bg",
                     "data-src", "data-href"):
            val = el.get(attr)
            if not val or val.startswith(("data:", "//", "mailto:", "tel:")):
                continue
            if attr == "srcset":
                # srcset: riscrivi ogni URL della lista
                parts = val.split(",")
                out = []
                changed = False
                for part in parts:
                    bits = part.strip().split()
                    if bits and base and bits[0].startswith(
                            (base + "/assets/", base + "/./assets/")):
                        bits[0] = "../" + bits[0][len(base) + 1:].lstrip("./")
                        changed = True
                    out.append(" ".join(bits))
                if changed:
                    el[attr] = ", ".join(out)
                    n += 1
                continue
            if base and val.startswith((base + "/assets/", base + "/./assets/")):
                # assoluto verso il dominio -> relativo alla root del sito
                el[attr] = "../" + val[len(base) + 1:].lstrip("./")
                n += 1
                continue
            if base and val.startswith(base + "/") \
                    and val.split("#")[0].split("?")[0].endswith(".html"):
                el[attr] = "../" + val[len(base) + 1:]
                n += 1
                continue
            if val.startswith(("http", "//")):
                continue
            if val.startswith(("assets/", "./assets/")):
                el[attr] = "../" + val.lstrip("./")
                n += 1
            else:
                first = val.split("#")[0].split("?")[0]
                if first.endswith(".html"):
                    el[attr] = "../" + val
                    n += 1
    return n


def inject_hreflang(soup, base_url, default_lang, languages, page_rel):
    head = soup.head
    if head is None:
        return
    for link in head.find_all("link", rel="alternate"):
        link.decompose()
    for lang, folder in [(default_lang, "")] + [(l, l + "/") for l in languages]:
        link = soup.new_tag("link", rel="alternate", hreflang=lang)
        link["href"] = f"{base_url.rstrip('/')}/{folder}{Path(page_rel).name}"
        head.append(link)
    link = soup.new_tag("link", rel="alternate", hreflang="x-default")
    link["href"] = f"{base_url.rstrip('/')}/{Path(page_rel).name}"
    head.append(link)


def rewrite_file_refs(soup, variants_by_rel, lang, dest_root, shared_assets=True):
    hits = 0
    for el in soup.find_all(True):
        for attr in ("src", "href"):
            val = el.get(attr)
            if not val or val.startswith(("http", "data:", "//", "mailto:",
                                          "tel:", "#")):
                continue
            m = re.match(r"^((?:\.\./)+)", val)
            prefix = m.group(1) if m else ""
            rel = re.sub(r"^(\.\./)+|^\./", "", val.split("#")[0].split("?")[0])
            entry = variants_by_rel.get(rel)
            if not entry or lang not in entry["variants"]:
                continue
            variant_path = Path(entry["variants"][lang])
            if not variant_path.is_absolute():
                variant_path = Path(entry["_dir"]) / variant_path
            if not variant_path.exists():
                print(f"  ! file variant missing: {entry['variants'][lang]}")
                continue
            d, b = os.path.split(rel)
            stem, ext = os.path.splitext(b)
            dest_rel = f"{d}/{stem}-{lang}{ext}" if d else f"{stem}-{lang}{ext}"
            dest_abs = dest_root / dest_rel
            dest_abs.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(variant_path, dest_abs)
            if shared_assets and not rel.startswith("assets/"):
                prefix = "../" + prefix
            el[attr] = prefix + dest_rel
            hits += 1
    return hits


def set_lang(soup, lang):
    if soup.html:
        soup.html["lang"] = lang


SEO_DEFAULTS = {
    "canonical": True,
    "open_graph": True,
    "twitter_card": True,
    "sitemap": True,
    "robots_txt": True,
    "site_name": "",
    "og_image": "",
    "og_image_overrides": {},
    "locales": {"en": "en_US", "it": "it_IT", "es": "es_ES",
                "fr": "fr_FR", "de": "de_DE"},
    "jsonld": [],
}


def page_url(base_url, lang, page_rel, default_lang):
    rel = page_rel.as_posix() if isinstance(page_rel, Path) else str(page_rel)
    if rel.endswith("index.html"):
        rel = rel[: -len("index.html")]
    folder = "" if lang == default_lang else lang + "/"
    return f"{base_url.rstrip('/')}/{folder}{rel}"


def add_canonical(soup, url):
    head = soup.head
    if head is None:
        return
    for link in head.find_all("link", rel="canonical"):
        link.decompose()
    link = soup.new_tag("link", rel="canonical")
    link["href"] = url
    head.append(link)


def add_open_graph(soup, strings, lang, page_stem, url, base_url, seo):
    head = soup.head
    if head is None:
        return
    for tag in head.find_all(attrs={"property": re.compile("^og:")}):
        tag.decompose()
    for tag in head.find_all(attrs={"name": re.compile("^twitter:")}):
        tag.decompose()

    tr_title = strings.get(f"pagetitle_{page_stem}", {}).get(lang)
    title = tr_title or (soup.title.string if soup.title else "")
    tr_desc = strings.get(f"metadescr_{page_stem}", {}).get(lang)
    if not tr_desc:
        meta = head.find("meta", attrs={"name": "description"})
        tr_desc = meta.get("content", "") if meta else ""

    metas = [("property", "og:title", str(title or "").strip()),
             ("property", "og:description", str(tr_desc or "").strip()),
             ("property", "og:url", url),
             ("property", "og:type", "website")]
    if seo.get("site_name"):
        metas.append(("property", "og:site_name", seo["site_name"]))
    locales = seo.get("locales", {})
    if lang in locales:
        metas.append(("property", "og:locale", locales[lang]))
    og_image = seo.get("og_image_overrides", {}).get(lang) or seo.get("og_image", "")
    if og_image and not og_image.startswith("http"):
        og_image = base_url.rstrip("/") + "/" + og_image
    if og_image:
        metas.append(("property", "og:image", og_image))
    if seo.get("twitter_card", True):
        metas.append(("name", "twitter:card",
                      "summary_large_image" if og_image else "summary"))
        metas.append(("name", "twitter:title", str(title or "").strip()))
        metas.append(("name", "twitter:description", str(tr_desc or "").strip()))
        if og_image:
            metas.append(("name", "twitter:image", og_image))

    for where, name, content in metas:
        if not content:
            continue
        tag = soup.new_tag("meta")
        tag[where] = name
        tag["content"] = content
        head.append(tag)


def inject_jsonld(soup, seo):
    head = soup.head
    if head is None:
        return
    for script in head.find_all("script", attrs={"type": "application/ld+json"}):
        script.decompose()
    for obj in seo.get("jsonld", []):
        script = soup.new_tag("script", type="application/ld+json")
        script.string = json.dumps(obj, ensure_ascii=False, indent=2)
        head.append(script)


def apply_seo_head(soup, base_url, lang, default_lang, languages, page_rel,
                   strings, seo):
    if soup.head is None:
        return
    url = page_url(base_url, lang, page_rel, default_lang) if base_url else ""
    inject_hreflang(soup, base_url, default_lang, languages, str(page_rel))
    if base_url and seo.get("canonical", True):
        add_canonical(soup, url)
    if base_url and seo.get("open_graph", True):
        add_open_graph(soup, strings, lang, Path(page_rel).stem, url, base_url, seo)
    inject_jsonld(soup, seo)


def write_sitemap(site, out, base_url, default_lang, languages):
    pages = sorted(p.relative_to(site).as_posix()
                   for p in site.rglob("*.html"))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
             'xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    for rel in pages:
        default_url = page_url(base_url, default_lang, rel, default_lang)
        lines.append("  <url>")
        lines.append(f"    <loc>{default_url}</loc>")
        alts = [(default_lang, default_url),
                ("x-default", default_url)]
        alts += [(l, page_url(base_url, l, rel, default_lang)) for l in languages]
        for hreflang, href in alts:
            lines.append(f'    <xhtml:link rel="alternate" hreflang="{hreflang}" '
                         f'href="{href}"/>')
        lines.append("  </url>")
    lines.append("</urlset>")
    (out / "sitemap.xml").write_text("\n".join(lines), encoding="utf-8")
    return len(pages)


def write_robots(out, base_url):
    (out / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\n"
        f"Sitemap: {base_url.rstrip('/')}/sitemap.xml\n", encoding="utf-8")


def inject_lang_select(soup):
    if soup.body is None:
        return False
    if soup.find("script", src=re.compile(r"lang-select\.js")):
        return False
    script = soup.new_tag("script")
    script["src"] = "assets/js/lang-select.js"
    script["defer"] = ""
    soup.body.append(script)
    return True


# Mobirise insospetto i caratteri invisibili (zero-width space, ZWNJ
# '&#8204;', soft hyphen...) anche DENTRO le frasi promozionali: vanno
# rimossi prima di cercare la firma, altrimenti il match non la trova
_ZW_RE = re.compile("[\u200b\u200c\u200d\u2060\ufeff\u00ad]")
BRANDING_PHRASE = "Site made with Mobirise"
BRANDING_RE = re.compile(r"Site\s*made\s*with\s+Mobirise", re.I)
# il dominio corto 'mobiri.se' e' usato da Mobirise come alternativa a
# mobirise.com nei link della firma e promozionali
BRANDING_URL_RE = re.compile(r"https?://\S*(?:mobirise\.com|mobiri\.se)\S*", re.I)
BRANDING_VER_RE = re.compile(r"\s*v\d+(\.\d+)+\s*,?\s*")
# qualunque link verso i domini Mobirise (mobirise.com, mobiri.se)
MOBIRISE_HREF_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:mobirise\.com|mobiri\.se)\b", re.I)
# testi promozionali dei link Mobirise nel footer ('Free AI Website Builder',
# 'Drag and Drop Website Builder', 'No Code Website Builder',
# 'AI Website Generator', ...): la regola e' generica, copre le varianti
# che Mobirise puo' introdurre nelle versioni future
PROMO_TEXT_RE = re.compile(
    r"\bweb\s*site\s+(?:builder|generator|maker|creator)\b"
    r"|\bsite\s+(?:builder|generator|maker|creator)\b", re.I)


def strip_branding(soup):
    """Rimuove la firma 'Site made with Mobirise ... https://mobirise.com'
    che Mobirise inietta al Publish (non esiste nel project.mobirise:
    la genera l'app). La frase e' SPEZZATA su piu' nodi di testo
    ("Site made with " + <a>Mobirise...</a> + " v6.1.16") e Mobirise
    vi inserisce anche caratteri invisibili (ZWNJ/ZWSP), quindi:
      - i confronti avvengono dopo aver tolto i caratteri invisibili;
      - si lavora sul testo dell'elemento che la contiene:
          * se l'elemento piu' interno non ha altri contenuti -> rimosso intero
          * altrimenti si tolgono solo frase, link mobirise.com e url
    Rimuove anche i link promozionali ('Free AI Website Builder',
    'Drag and Drop Website Builder', ...) e le COPIE nei commenti HTML:
    Mobirise lascia la firma e i promo anche in '<!-- ... -->', invisibili
    a get_text() ma conteggiati come testo dalle verifiche.
    Ritorna 1 se qualcosa e' stato rimosso."""
    n = 0

    # 1) COMMENTI HTML: la firma e i link promozionali esistono anche come
    #    '<!-- Site made with Mobirise ... -->' / '<!-- <a href="https://mobiri.se">
    #    Drag and Drop Website Builder</a> -->'. get_text() li ignora, quindi
    #    la ricerca per elemento non li vede: vanno rimossi esplicitamente,
    #    altrimenti restano nel file e nelle verifiche.
    for c in list(soup.find_all(string=True)):
        if not isinstance(c, Comment):
            continue
        ctxt = _ZW_RE.sub("", str(c))
        if (BRANDING_RE.search(ctxt) or PROMO_TEXT_RE.search(ctxt)
                or MOBIRISE_HREF_RE.search(ctxt)):
            c.extract()
            n = 1

    # 2) FIRMA negli elementi DOM (PRIMA dei promo: la frase puo' essere
    #    spezzata su un anchor promozionale, che va quindi ancora presente
    #    durante il match)
    matches = [el for el in soup.find_all(True)
               if BRANDING_RE.search(_ZW_RE.sub("", el.get_text()))]
    if matches:
        n = 1
        idset = {id(m) for m in matches}
        # elementi piu' interni (nessun discendente che contiene la frase)
        innermost_list = [el for el in matches
                          if not any(id(d) in idset for d in el.find_all(True))]
        for innermost in innermost_list:
            own = _ZW_RE.sub("", innermost.get_text())
            # residuo: tolgo i componenti della firma SENZA sovrapposizioni
            # (prima l'URL, poi il testo del link, poi il prefisso, poi la versione)
            residual = BRANDING_URL_RE.sub(" ", own)
            for a in innermost.find_all("a", href=MOBIRISE_HREF_RE):
                residual = residual.replace(a.get_text(strip=True), "")
            residual = re.sub(r"Site\s*made\s*with\s*", "", residual, flags=re.I)
            residual = BRANDING_VER_RE.sub(" ", residual)
            residual = residual.strip(" ,.-")
            if not residual:
                innermost.decompose()
            else:
                # altri contenuti nell'elemento: si toglie solo la firma
                for n2 in innermost.find_all(string=True):
                    txt = n2.string or ""
                    new = BRANDING_URL_RE.sub(" ", txt)
                    new = re.sub(r"\s*Site\s*made\s*with\s*$", "", new, flags=re.I)
                    new = BRANDING_VER_RE.sub(" ", new)
                    if new != txt:
                        if new.strip():
                            n2.replace_with(new)
                        else:
                            n2.extract()
                for a in innermost.find_all("a", href=MOBIRISE_HREF_RE):
                    a.decompose()

    # 3) QUALUNQUE anchor verso i domini Mobirise ancora presente:
    #    con o senza testo (anche solo icona/immagine, es. logo 'mobiri.se'),
    #    e' branding/template Mobirise -> rimosso. (+ la sezione contenitore
    #    se resta senza contenuto visibile: nessun testo e nessun media)
    for a in list(soup.find_all("a", href=MOBIRISE_HREF_RE)):
        section = a.find_parent("section")
        a.decompose()
        n = 1
        if (section is not None
                and not _ZW_RE.sub("", section.get_text()).strip()
                and not section.find(["img", "video", "iframe",
                                      "picture", "source", "audio"])):
            section.decompose()
    return n


def process_tree(src_dir, out_dir, lang, strings, by_source, images_by_src,
                 shared_assets, lang_select=True, base_url="", default_lang="en",
                 languages=None, seo=None, file_variants=None, out_root=None, js_map=None):
    for path in src_dir.rglob("*"):
        rel = path.relative_to(src_dir)
        target = out_dir / rel
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".html":
            soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
            n0 = promote_deferred_assets(soup)
            nb = strip_branding(soup)
            ntag, cookie_left = tag_publish_strings(soup, by_source)
            n1 = translate_page(soup, strings, lang)
            n2 = translate_by_source(soup, by_source, lang, strings=strings)
            n2f = translate_text_fragments(soup, by_source, lang)
            translate_page_meta(soup, strings, lang, path.stem)
            if images_by_src:
                rewrite_images(soup, images_by_src, lang, src_dir)
            n3 = translate_attrs(soup, strings, lang)
            njs = translate_js_inline(soup, js_map)
            if base_url:
                apply_seo_head(soup, base_url, lang, default_lang,
                               languages or [], path.relative_to(src_dir),
                               strings, seo or {})
            injected = lang_select and inject_lang_select(soup)
            n5 = 0
            if shared_assets:
                n5 = relink_shared_assets(soup, base_url)
            n4 = 0
            if file_variants:
                dest_root = out_root if (shared_assets and out_root) else out_dir
                n4 = rewrite_file_refs(soup, file_variants, lang, dest_root,
                                       shared_assets)
            set_lang(soup, lang)
            target.write_text(str(soup), encoding="utf-8")
            for t in cookie_left:
                print(f"    ! testo popup cookie senza traduzione: {t!r}")
                print("      -> aggiungi una voce a publish-strings.json "
                      "(con 'key' per il percorso a chiavi data-i18n, "
                      "testo esatto o 're:' + espressione regolare)")
            print(f"  {lang}/{rel}: {n1} key replacements, {n2} fallback replacements, "
                  f"{n3} attribute replacements, {n4} file variants, "
                  f"{n5} asset refs relinked"
                  f"{f', {n0} deferred refs promoted' if n0 else ''}"
                  f"{f', {n2f} publish-strings' if n2f else ''}"
                  f"{f', {ntag} publish keys' if ntag else ''}"
                  f"{f', {njs} js strings' if njs else ''}"
                  f"{f', branding stripped' if nb else ''}"
                  f"{', lang-select injected' if injected else ''}")
        elif shared_assets and rel.parts[:1] == ("assets",):
            continue  # shared, not duplicated
        elif (path.suffix == ".js" and js_map and js_strings is not None
              and not shared_assets):
            # asset .js per-lingua (solo in modalita' --no-shared-assets):
            # i testi vengono sostituiti con la traduzione della lingua
            code = path.read_text(encoding="utf-8")
            new_code, k = js_strings.replace_strings(code, js_map)
            target.write_text(new_code, encoding="utf-8")
            if k:
                print(f"  {lang}/{rel}: {k} js strings")
        else:
            shutil.copy2(path, target)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--site", required=True, help="published Mobirise folder")
    ap.add_argument("--out", required=True, help="output folder")
    ap.add_argument("--translations", default="translations.json")
    ap.add_argument("--images", default="i18n-images.json")
    ap.add_argument("--sources", default="i18n-sources.json",
                    help="i18n-sources.json from i18n_scan (fallback matching)")
    ap.add_argument("--base-url", default="", help="e.g. https://equal-arts.eu")
    ap.add_argument("--no-js", action="store_true",
                    help="disattiva la sostituzione dei testi nel JavaScript")
    ap.add_argument("--no-shared-assets", action="store_true",
                    help="duplicate assets into each language folder")
    ap.add_argument("--i18n-dir", default="assets/i18n",
                    help="mulan output dir containing manifest.json")
    ap.add_argument("--lang-select-js",
                    default=str(Path(__file__).resolve().parent / "web" / "lang-select.js"),
                    help="language selector script to bundle and inject")
    ap.add_argument("--no-lang-select", action="store_true",
                    help="do not bundle/inject the language selector script")
    ap.add_argument("--seo-config",
                    default=None,
                    help="SEO options JSON (default: seo-config.json nella "
                         "cartella progetto, altrimenti in tools/)")
    ap.add_argument("--no-seo", action="store_true",
                    help="disable all SEO extras")
    ap.add_argument("--variants", default="mulan-project.json",
                    help="mulan-project.json with per-language file variants "
                         "(custom JS/PHP/CSS); ignored if missing")
    args = ap.parse_args()
    if not args.seo_config:
        args.seo_config = str(find_config("seo-config.json"))

    site = Path(args.site).resolve()
    out = Path(args.out).resolve()
    if out == site or site in out.parents:
        print("[ERRORE] --out deve essere FUORI da --site: la build cancella e "
              "ricrea --out, e leggendo il suo stesso output va in ricorsione.")
        print(f"  --site = {site}")
        print(f"  --out  = {out}")
        print("Esempio: --site C:\\EQ\\pubblicato --out C:\\EQ\\multilingua")
        sys.exit(1)
    if not site.exists():
        print(f"[ERRORE] --site non esiste: {site}")
        sys.exit(1)
    tr = json.loads(Path(args.translations).read_text(encoding="utf-8"))
    strings = tr.get("strings", {})
    languages = tr.get("languages") or sorted(
        {l for v in strings.values() for l in v if l != "source"})
    default_lang = tr.get("default_lang", "it")
    languages = [l for l in languages if l != default_lang]

    sources = {}
    sp = Path(args.sources)
    if sp.exists():
        sources = json.loads(sp.read_text(encoding="utf-8")).get("strings", {})
    by_source = {}
    src_trs = {}
    for key, v in strings.items():
        if isinstance(v, dict) and v.get("source"):
            src_trs.setdefault(normalize(v["source"]), dict(v))
    for s, v in src_trs.items():
        by_source[s] = dict(v, attr="text")
    for v in sources.values():
        entry = {"source": v} if isinstance(v, str) else v
        if not entry.get("attr") or entry["attr"] == "text":
            by_source.setdefault(normalize(entry["source"]), entry)
    # testi generati da Mobirise al publish (banner cookie, GDPR, GOT IT):
    # si sovrappongono al DB e seguono la build senza passi manuali
    ps = find_config("publish-strings.json")
    if ps.exists():
        try:
            pub_strings = json.loads(ps.read_text(encoding="utf-8")).get("strings", [])
        except Exception:
            pub_strings = []
        for v in pub_strings:
            if isinstance(v, dict) and v.get("source"):
                # unificazione data-i18n: le voci con "key" entrano ANCHE
                # nel database delle chiavi, cosi' translate_page e
                # translate_attrs le traducono con lo stesso meccanismo
                # dei testi taggati nel progetto
                if v.get("key"):
                    strings.setdefault(v["key"], v)
                key = v["source"] if v.get("attr") == "textfragment" \
                    else normalize(v["source"])
                by_source[key] = v

    images_by_src = {}
    ip = Path(args.images)
    if ip.exists():
        manifest_dir = ip.parent
        for entry in json.loads(ip.read_text(encoding="utf-8")).get("images", []):
            entry["_manifest_dir"] = str(manifest_dir)
            images_by_src[entry["src"]] = entry

    file_variants = {}
    vp = Path(args.variants)
    if vp.exists():
        vdata = json.loads(vp.read_text(encoding="utf-8"))
        for f in vdata.get("files", []):
            if f.get("variants"):
                file_variants[f["path"]] = {"variants": f["variants"],
                                            "_dir": str(vp.parent)}
        if file_variants:
            print(f"File variants: {len(file_variants)} file(s) from {vp}")

    if out.exists():
        for attempt in range(3):
            try:
                shutil.rmtree(out)
                break
            except OSError as e:
                if attempt == 2:
                    print(f"[ERRORE] Non riesco a cancellare {out}: {e}\n"
                          "Chiudi processi che usano la cartella (http.server, "
                          "Explorer, FTP) e cancellala a mano, poi rilancia.")
                    sys.exit(1)
                print(f"! cartella occupata ({e.winerror if hasattr(e, 'winerror') else e}), "
                      "riprovo tra 2 secondi...")
                time.sleep(2)
    for attempt in range(3):
        try:
            out.mkdir(parents=True)
            break
        except PermissionError as e:
            if attempt == 2:
                print(f"[ERRORE] Non riesco a creare {out}: {e}\n"
                      "Windows ha la cartella in 'delete pending': chiudi i "
                      "processi che la usano (http.server, Explorer, FTP), "
                      "verifica che non esista piu e rilancia.")
                sys.exit(1)
            print(f"! creazione rifiutata (cartella in rilascio), riprovo tra 2 secondi...")
            time.sleep(2)

    seo = {}
    if not args.no_seo:
        seo = dict(SEO_DEFAULTS)
        sp_seo = Path(args.seo_config)
        if sp_seo.exists():
            user_seo = json.loads(sp_seo.read_text(encoding="utf-8"))
            seo.update({k: v for k, v in user_seo.items() if not k.startswith("_")})
            print(f"SEO options: {sp_seo}")
        if not args.base_url:
            print("! --base-url assente: sitemap, canonical e open graph disattivati")

    print(f"Languages: {', '.join(languages)} (default: {default_lang})")
    for lang in languages:
        print(f"Building {lang}/ ...")
        lang_out = out / lang
        lang_out.mkdir()
        js_map = {} if (args.no_js or js_strings is None) else build_js_map(strings, lang)
        if js_map:
            print(f"  js i18n: {len(js_map)} stringhe JS nel database")
        process_tree(site, lang_out, lang, strings, by_source, images_by_src,
                     not args.no_shared_assets, base_url=args.base_url,
                     default_lang=default_lang, languages=languages, seo=seo,
                     file_variants=file_variants, out_root=out, js_map=js_map)

    print("Updating default language pages (hreflang) ...")
    for path in site.rglob("*.html"):
        rel = path.relative_to(site)
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        n_def = promote_deferred_assets(soup)
        if not args.no_seo and args.base_url:
            apply_seo_head(soup, args.base_url, default_lang, default_lang,
                           languages, rel, strings, seo)
        else:
            inject_hreflang(soup, args.base_url, default_lang, languages, str(rel))
        if not args.no_lang_select:
            inject_lang_select(soup)
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(soup), encoding="utf-8")

    if not args.no_shared_assets and (site / "assets").exists():
        for item in (site / "assets").rglob("*"):
            rel = item.relative_to(site)
            target = out / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif not target.exists():
                shutil.copy2(item, target)

    if not args.no_lang_select:
        js_src = Path(args.lang_select_js)
        if js_src.exists():
            roots = [out] if not args.no_shared_assets else \
                [out / l for l in languages]
            for root in roots:
                js_dest = root / "assets" / "js" / "lang-select.js"
                js_dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(js_src, js_dest)
            print(f"Language selector bundled: {len(roots)}x assets/js/lang-select.js")
        else:
            print(f"! lang-select.js not found at {js_src}: selector not bundled")

    manifest_src = Path(args.i18n_dir) / "manifest.json"
    if manifest_src.exists():
        roots = [out] if not args.no_shared_assets else \
            [out / l for l in languages]
        for root in roots:
            m_dest = root / "assets" / "i18n" / "manifest.json"
            m_dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(manifest_src, m_dest)
        print(f"i18n manifest bundled: {len(roots)}x assets/i18n/manifest.json")
    else:
        print(f"! manifest not found at {manifest_src}: the language selector "
              f"will not know the available languages (run mulan.py translate)")

    if not args.no_seo and args.base_url:
        if seo.get("sitemap", True):
            n = write_sitemap(site, out, args.base_url, default_lang, languages)
            print(f"SEO: sitemap.xml written ({n} pages, {1 + len(languages)} languages)")
        if seo.get("robots_txt", True):
            write_robots(out, args.base_url)
            print("SEO: robots.txt written")

    print(f"Done -> {out}")


if __name__ == "__main__":
    try:
        import ea_log
        ea_log.start("i18n_build")
    except Exception:
        pass
    main()
