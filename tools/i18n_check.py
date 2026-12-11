#!/usr/bin/env python3
"""Confronta una pagina pubblicata da Mobirise con la sua versione tradotta
e riporta i blocchi di testo non tradotti, con la causa:

- APPLICATA: il testo di origine non compare piu nella pagina tradotta
- SALTATA (traduzione disponibile): il testo e' nel database con una
  traduzione per la lingua, ma e' rimasto identico -> bug/ricorrenza
- SENZA TRADUZIONE: il testo non e' nel database (testo nuovo, non taggato
  o aggiunto dopo l'ultima traduzione)

Uso:
    python tools/i18n_check.py <pubblicato/index.html> <multilingua/it/index.html> --lang it
"""

import argparse
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString

sys.path.insert(0, str(Path(__file__).resolve().parent))
from i18n_build import normalize, translation_ok, find_config


SKIP_RE = re.compile(r"^[\d\s.,:/%-]*$")


def own_texts(path):
    soup = BeautifulSoup(Path(path).read_text(encoding="utf-8"), "html.parser")
    for el in soup(["script", "style"]):
        el.decompose()
    seen = []
    for el in soup.find_all(True):
        own = normalize("".join(str(c) for c in el.children
                                if isinstance(c, NavigableString)))
        if not own or len(own) < 2 or SKIP_RE.match(own) or "{{" in own:
            continue
        if own not in seen:
            seen.append(own)
    return seen


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("original", help="pagina pubblicata da Mobirise")
    ap.add_argument("translated", help="stessa pagina nella cartella lingua")
    ap.add_argument("--lang", default="it")
    ap.add_argument("--translations", default="translations.json")
    args = ap.parse_args()

    tr = json.loads(Path(args.translations).read_text(encoding="utf-8"))
    src_to_tr = {}
    src_to_tr_ci = {}
    for v in tr.get("strings", {}).values():
        if isinstance(v, dict) and v.get("source"):
            src_to_tr.setdefault(normalize(v["source"]), v)
            src_to_tr_ci.setdefault(normalize(v["source"]).casefold(), v)
    # testi generati da Mobirise al publish (publish-strings.json), come
    # fa la build: se non si caricano qui risultano 'senza traduzione'
    frags = []
    ps = find_config("publish-strings.json")
    if ps.exists():
        try:
            pub_strings = json.loads(ps.read_text(encoding="utf-8")).get("strings", [])
        except Exception:
            pub_strings = []
        for v in pub_strings:
            if not isinstance(v, dict) or not v.get("source"):
                continue
            if v.get("attr") == "textfragment":
                if v.get(args.lang):
                    frags.append((v["source"], v[args.lang]))
            else:
                src_to_tr.setdefault(normalize(v["source"]), v)
                src_to_tr_ci.setdefault(normalize(v["source"]).casefold(), v)

    def frag_apply(t):
        for s, ttr in frags:
            if s in t:
                t = t.replace(s, ttr)
        return t

    orig = own_texts(args.original)
    done = set(own_texts(args.translated))

    applied, skipped, missing = 0, [], []
    for t in orig:
        entry = src_to_tr.get(t)
        if entry is None:
            # stesso fallback case-insensitive della build: il publish puo'
            # differire dal DB solo per maiuscole/minuscole
            entry = src_to_tr_ci.get(t.casefold())
        available = entry.get(args.lang) if entry else None
        blocked = (entry is not None and available
                   and not translation_ok(entry.get("source", t), available))
        if t not in done and frag_apply(t) in done:
            applied += 1  # tradotto via frammenti publish-strings
        elif t not in done:
            applied += 1
        elif blocked:
            pass  # termine protetto: la build giustamente non traduce
        elif available and normalize(available) != t:
            skipped.append(t)
        else:
            missing.append(t)

    print(f"[Check] {args.lang}: {len(orig)} blocchi di testo nella pagina")
    print(f"  tradotti/applicati : {applied}")
    print(f"  saltati (bug)      : {len(skipped)}  <- traduzione c'era, non applicata")
    for t in skipped[:10]:
        print(f"    SALTATO: {t[:80]}")
    print(f"  senza traduzione   : {len(missing)}  <- non nel database (testi nuovi o non taggati)")
    for t in missing[:15]:
        print(f"    MANCA: {t[:80]}")
    if len(missing) > 15:
        print(f"    ... e altri {len(missing) - 15}")
    print("Nota: i testi 'senza traduzione' restano in lingua originale;")
    print("aggiornali con mulan.py translate (se nuovi) o con i .po gettext.")


if __name__ == "__main__":
    try:
        import ea_log
        ea_log.start("i18n_check")
    except Exception:
        pass
    main()
