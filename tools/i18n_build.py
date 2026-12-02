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
import re
import shutil
from pathlib import Path

from bs4 import BeautifulSoup

TEXT_KEYS = ("pagetitle_", "metadescr_")
I18N_ATTRS = ("placeholder", "alt", "title", "aria-label")


def normalize(s):
    return re.sub(r"\s+", " ", s or "").strip()


def text_of(el):
    return normalize(el.get_text())


def replace_element_text(el, translation):
    if el.name == "img":
        return
    for child in list(el.children):
        if isinstance(child, str):
            child.extract()
    first = el.find(string=True)
    if first is not None:
        first.replace_with(translation)
    else:
        el.append(translation)


def translate_page(soup, strings, lang):
    hits = 0
    for el in soup.find_all(attrs={"data-i18n": True}):
        key = el["data-i18n"]
        tr = strings.get(key, {}).get(lang)
        if tr and el.name != "img":
            replace_element_text(el, tr)
            hits += 1
    return hits


def translate_attrs(soup, strings, lang):
    hits = 0
    for el in soup.find_all(True):
        for attr in I18N_ATTRS:
            key = el.get(f"data-i18n-{attr}")
            if not key:
                continue
            tr = strings.get(key, {}).get(lang)
            if tr:
                el[attr] = tr
                hits += 1
    return hits


def translate_by_source(soup, by_source, lang):
    hits = 0
    for el in soup.find_all(True):
        if el.name in ("script", "style") or el.get("data-i18n"):
            continue
        t = text_of(el)
        if t and t in by_source:
            tr = by_source[t].get(lang)
            if tr and el.name != "img":
                replace_element_text(el, tr)
                hits += 1
    return hits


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


def relink_shared_assets(soup):
    """Point asset and internal-page references to the parent folder."""
    for el in soup.find_all(True):
        for attr in ("href", "src", "srcset", "data-bg"):
            val = el.get(attr)
            if not val or val.startswith(("http", "data:", "//", "mailto:", "tel:")):
                continue
            if val.startswith("assets/"):
                el[attr] = "../" + val
            else:
                first = val.split("#")[0].split("?")[0]
                if first.endswith(".html"):
                    el[attr] = "../" + val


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


def set_lang(soup, lang):
    if soup.html:
        soup.html["lang"] = lang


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


def process_tree(src_dir, out_dir, lang, strings, by_source, images_by_src,
                 shared_assets, lang_select=True):
    for path in src_dir.rglob("*"):
        rel = path.relative_to(src_dir)
        target = out_dir / rel
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".html":
            soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
            n1 = translate_page(soup, strings, lang)
            n2 = translate_by_source(soup, by_source, lang)
            translate_page_meta(soup, strings, lang, path.stem)
            if images_by_src:
                rewrite_images(soup, images_by_src, lang, src_dir)
            n3 = translate_attrs(soup, strings, lang)
            injected = lang_select and inject_lang_select(soup)
            if shared_assets:
                relink_shared_assets(soup)
            set_lang(soup, lang)
            target.write_text(str(soup), encoding="utf-8")
            print(f"  {lang}/{rel}: {n1} key replacements, {n2} fallback replacements, "
                  f"{n3} attribute replacements{', lang-select injected' if injected else ''}")
        elif shared_assets and rel.parts[:1] == ("assets",):
            continue  # shared, not duplicated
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
    ap.add_argument("--no-shared-assets", action="store_true",
                    help="duplicate assets into each language folder")
    ap.add_argument("--i18n-dir", default="assets/i18n",
                    help="mulan output dir containing manifest.json")
    ap.add_argument("--lang-select-js",
                    default=str(Path(__file__).resolve().parent / "web" / "lang-select.js"),
                    help="language selector script to bundle and inject")
    ap.add_argument("--no-lang-select", action="store_true",
                    help="do not bundle/inject the language selector script")
    args = ap.parse_args()

    site = Path(args.site)
    out = Path(args.out)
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
    for v in sources.values():
        entry = {"source": v} if isinstance(v, str) else v
        if not entry.get("attr") or entry["attr"] == "text":
            by_source[normalize(entry["source"])] = entry

    images_by_src = {}
    ip = Path(args.images)
    if ip.exists():
        manifest_dir = ip.parent
        for entry in json.loads(ip.read_text(encoding="utf-8")).get("images", []):
            entry["_manifest_dir"] = str(manifest_dir)
            images_by_src[entry["src"]] = entry

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    print(f"Languages: {', '.join(languages)} (default: {default_lang})")
    for lang in languages:
        print(f"Building {lang}/ ...")
        lang_out = out / lang
        lang_out.mkdir()
        process_tree(site, lang_out, lang, strings, by_source, images_by_src,
                     not args.no_shared_assets)

    print("Updating default language pages (hreflang) ...")
    for path in site.rglob("*.html"):
        rel = path.relative_to(site)
        soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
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

    print(f"Done -> {out}")


if __name__ == "__main__":
    main()
