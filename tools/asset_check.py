#!/usr/bin/env python3
"""asset_check.py - verifica che tutti gli asset referenziati da una pagina esistano.

Uso (dalla cartella di lavoro):
    python C:\\...\\Mobirise-EQA\\tools\\asset_check.py output-multilingua\\it\\index.html
    python C:\\...\\Mobirise-EQA\\tools\\asset_check.py output\\index.html

La "web root" (la cartella servita dal browser) viene individuata automaticamente:
la prima cartella, salendo dal file, che contiene la cartella `assets`.
Si puo' forzare con --root.

Exit code 0 = tutto risolto, 1 = ci sono riferimenti rotti.
"""
import re
import sys
from pathlib import Path
from urllib.parse import urlparse, unquote

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("[asset_check] Serve BeautifulSoup: pip install beautifulsoup4")
    sys.exit(2)

REF_ATTRS = ["src", "href", "poster", "data-bg", "data-background",
             "data-src", "data-href"]
SKIP_PREFIX = ("data:", "http://", "https://", "#", "mailto:", "tel:", "javascript:", "{{")
URL_RE = re.compile(r"url\((['\"]?)([^'\")]+)\1\)")


def find_root(page: Path) -> Path:
    d = page.parent
    for _ in range(4):
        if (d / "assets").is_dir():
            return d
        if d.parent == d:
            break
        d = d.parent
    return page.parent


def is_asset_ref(ref: str) -> bool:
    r = ref.strip()
    if not r or r.startswith(SKIP_PREFIX) or r.startswith("@"):
        return False
    return ("assets" in r or r.endswith((".css", ".js", ".png", ".jpg", ".jpeg",
            ".webp", ".gif", ".svg", ".ico", ".woff", ".woff2", ".ttf", ".eot",
            ".mp4", ".webm", ".ogg", ".mp3", ".json")))


def collect_refs(html: str):
    refs = []
    soup = BeautifulSoup(html, "html.parser")
    for el in soup.find_all(True):
        for attr in REF_ATTRS:
            v = el.get(attr)
            if v:
                refs.append((attr, v.strip()))
        ss = el.get("srcset") or el.get("imagesrcset")
        if ss:
            for part in ss.split(","):
                p = part.strip().split(" ")[0]
                if p:
                    refs.append(("srcset", p))
        style = el.get("style") or ""
        for m in URL_RE.finditer(style):
            refs.append(("style url()", m.group(2).strip()))
    return refs


def load_ignore_list(root):
    """Legge asset-check-ignore.json (array di sottostringhe) dalla cartella
    del sito (parent del webroot) o dal webroot stesso: i riferimenti che
    contengono una di quelle sottostringhe non vengono segnalati come ROTTI.
    Utile per script legacy rimasti nei blocchi (es. i18n-hndl.js)."""
    for cand in (root / "asset-check-ignore.json",
                 root.parent / "asset-check-ignore.json",
                 root.parent.parent / "asset-check-ignore.json"):
        try:
            if cand.is_file():
                import json
                data = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return [str(x) for x in data]
        except Exception:
            pass
    return []


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("page", help="pagina HTML da verificare")
    ap.add_argument("--root", default="", help="web root (default: auto)")
    args = ap.parse_args()

    page = Path(args.page)
    if not page.is_file():
        print(f"[asset_check] File non trovato: {page}")
        sys.exit(2)
    root = Path(args.root) if args.root else find_root(page)
    print(f"[asset_check] Pagina : {page}")
    print(f"[asset_check] Webroot: {root}")

    html = page.read_text(encoding="utf-8")
    refs = collect_refs(html)
    ignore = load_ignore_list(root)
    missing = {}
    ok = 0
    external = 0
    other = 0
    ignored = 0
    for attr, ref in refs:
        r = ref.strip()
        if r.startswith(("http://", "https://", "//")):
            external += 1
            continue
        if any(pat and pat in r for pat in ignore):
            ignored += 1   # escluso dall'asset-check-ignore.json
            continue
        if not is_asset_ref(ref):
            other += 1
            continue
        path = unquote(urlparse(ref).path)
        rel = path
        prefix = ""
        while rel.startswith("./"):
            rel = rel[2:]
        if rel.startswith("../"):
            # risale dalla cartella della pagina
            depth = rel.count("../")
            base = page.parent
            for _ in range(depth):
                if base.parent != base:
                    base = base.parent
            rel = rel.lstrip("./")
            target = base / rel.lstrip("/")
        else:
            target = root / rel.lstrip("/")
        if target.is_file():
            ok += 1
        else:
            key = f'  {attr}: {ref}'
            missing.setdefault(key, 0)
            missing[key] += 1

    print(f"[asset_check] Riferimenti asset: {ok} OK, {len(missing)} ROTTI")
    print(f"[asset_check] (ignorati: {external} esterni http[s], {other} non-asset"
          f"{f', {ignored} in lista ignore' if ignored else ''})")
    if external:
        print("[asset_check] Elenco riferimenti esterni (i 15 piu' frequenti):")
        import collections
        exts = [r.strip() for _, r in refs
                if r.strip().startswith(("http://", "https://", "//"))]
        for u, c in collections.Counter(exts).most_common(15):
            print(f"  x{c} {u[:110]}")
    if missing:
        print("[asset_check] Riferimenti non risolti (prima occorrenza):")
        for key in list(missing)[:25]:
            print(key)
        sys.exit(1)
    print("[asset_check] Tutti gli asset referenziati esistono.")


if __name__ == "__main__":
    try:
        import ea_log
        ea_log.start("asset_check")
    except Exception:
        pass
    main()
