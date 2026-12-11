#!/usr/bin/env python3
"""Extract all translatable strings and images from a Mobirise project file.

Reads project.mobirise and produces:
  i18n-sources.json   key -> {source, page, component, attr}  (input for translators)
  i18n-images.json    image manifest with per-language variant slots
  i18n-report.txt     human-readable summary (keys found, missing tags)

Only reads the project file: never modifies project.mobirise.
Mobirise itself already tags most texts (menu, buttons, block texts) with
data-i18n when the translate feature has been used; this script also finds
untagged translatable texts and reports them.

Requires: pip install beautifulsoup4
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from bs4 import BeautifulSoup, NavigableString, Tag

SKIP_TAGS = {"script", "style", "mbr-parameters"}
MOUSTACHE = re.compile(r"\{\{.*?\}\}", re.S)


def normalize(s):
    return re.sub(r"\s+", " ", s or "").strip()


def auto_key(text, page, component):
    slug = slugify_text(text)
    h6 = hashlib.md5(f"{page}/{component}/{text}".encode()).hexdigest()[:6]
    return f"auto_{slug}_L000_{h6}_auto"


def slugify_text(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:30].strip("-")


def key_type(tag):
    if tag.name in ("h1", "h2", "h3", "h4", "b", "strong"):
        return "bold_text"
    if tag.name == "a":
        return "link"
    if tag.name == "button":
        return "button"
    return "paragraph"


def in_skipped(el):
    return any(p.name in SKIP_TAGS for p in el.parents)


def walk_texts(node, out):
    """Collect (key, text) from elements that carry data-i18n, and report untagged ones."""
    for el in node.find_all(True):
        if in_skipped(el):
            continue
        if MOUSTACHE.search(el.get_text()):
            continue
        own = "".join(str(c) for c in el.children if isinstance(c, NavigableString))
        own = normalize(own)
        if not own:
            continue
        key = el.get("data-i18n")
        if key:
            out["found"].append({"key": key, "source": own, "tag": el.name})
        else:
            out["missing"].append({"tag": el.name, "source": own[:120]})


def walk_attrs(node, out):
    for el in node.find_all(True):
        if in_skipped(el):
            continue
        if el.name == "img":
            src = el.get("src", "")
            key = el.get("data-i18n")
            if src and not src.startswith("data:"):
                out["images"].append({
                    "key": key or "",
                    "src": src.replace("@PROJECT_PATH@/", ""),
                    "alt": normalize(el.get("alt", "")),
                })
        for attr in ("alt", "title"):
            val = normalize(el.get(attr, ""))
            if val and not MOUSTACHE.search(val):
                key = el.get(f"data-i18n-{attr}") or ""
                if key:
                    out["found"].append({"key": key, "source": val, "tag": f"{el.name}[{attr}]"})


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", nargs="?", default="project.mobirise")
    ap.add_argument("--sources-out", default="i18n-sources.json")
    ap.add_argument("--images-out", default="i18n-images.json")
    ap.add_argument("--report-out", default="i18n-report.txt")
    ap.add_argument("--default-lang", default="it")
    args = ap.parse_args()

    data = json.loads(Path(args.project).read_text(encoding="utf-8"))
    sources, images, missing = {}, [], []
    seen_keys = set()

    for page_name, page in data.get("pages", {}).items():
        settings = page.get("settings", {})
        title = normalize(settings.get("title", ""))
        meta = normalize(settings.get("meta_descr", ""))
        if title:
            sources[f"pagetitle_{Path(page_name).stem}"] = {
                "source": title, "page": page_name, "component": "page-settings", "attr": "title"}
        if meta:
            sources[f"metadescr_{Path(page_name).stem}"] = {
                "source": meta, "page": page_name, "component": "page-settings", "attr": "meta"}

        for comp in page.get("components", []):
            cid = comp.get("_cid", "?")
            name = comp.get("_name") or comp.get("_anchor") or "?"
            html = comp.get("_customHTML") or ""
            if not html:
                continue
            soup = BeautifulSoup(html, "html.parser")
            bucket = {"found": [], "images": [], "missing": []}
            walk_texts(soup, bucket)
            walk_attrs(soup, bucket)
            for item in bucket["found"]:
                if item["key"] in seen_keys:
                    continue
                seen_keys.add(item["key"])
                sources[item["key"]] = {"source": item["source"], "page": page_name,
                                        "component": name, "attr": "text"}
            for img in bucket["images"]:
                images.append(dict(img, page=page_name, component=name))
                if img["key"] and img["key"] not in seen_keys:
                    seen_keys.add(img["key"])
                    sources[img["key"]] = {"source": img["src"], "page": page_name,
                                           "component": name, "attr": "src"}
            for m in bucket["missing"]:
                if m["tag"] in ("script", "style"):
                    continue
                key = auto_key(m["source"], page_name, name)
                if key not in sources:
                    sources[key] = {"source": m["source"], "page": page_name,
                                    "component": name, "attr": "auto"}
                missing.append({"page": page_name, "component": name, "key": key, **m})

    # de-duplicate images (same src may appear in menu of every page)
    uniq_images, seen_src = [], set()
    for img in images:
        if img["src"] in seen_src:
            continue
        seen_src.add(img["src"])
        uniq_images.append(img)

    Path(args.sources_out).write_text(
        json.dumps({"default_lang": args.default_lang, "strings": sources},
                   ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "default_lang": args.default_lang,
        "comment": [
            "Fill 'variants' with the source path of the translated image for each language.",
            "i18n_build.py copies each variant into the published site and rewrites the <img src>.",
            "Languages with no variant keep the default image."],
        "images": [{"key": i["key"], "src": i["src"], "variants": {}, "dest": "assets/images"}
                   for i in uniq_images],
    }
    Path(args.images_out).write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                     encoding="utf-8")

    lines = [f"Keys extracted: {len(sources)}", f"Images found: {len(uniq_images)}",
             f"Untagged translatable texts: {len(missing)}", ""]
    for m in missing[:50]:
        lines.append(f"  [{m['page']} / {m['component']}] <{m['tag']}> {m['source']}")
    if len(missing) > 50:
        lines.append(f"  ... and {len(missing) - 50} more")
    Path(args.report_out).write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines[:4]))


if __name__ == "__main__":
    try:
        import ea_log
        ea_log.start("i18n_scan")
    except Exception:
        pass
    main()
