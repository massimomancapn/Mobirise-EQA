#!/usr/bin/env python3
"""Iniezione di blocchi HTML custom nelle pagine pubblicate da Mobirise.

Permette di aggiungere contenuto al sito pubblicato SENZA passare dall'editor
di Mobirise (HTML block assente, estensioni di terze parti che non applicano
le modifiche, ...). Il blocco vive in un file HTML separato e viene inserito
nella pagina al punto richiesto; mulan lo ha gia' taggato (data-i18n) e le
sue stringhe sono nel DB traduzioni, quindi la build lo traduce come il resto.

Uso:
  python inject_html.py --site output [--config inject-config.json] [--dry-run]

Config (cercata prima nella cartella progetto, poi in tools/):
  {
    "blocks": [
      {"page": "index.html", "block": "blocks-ea/ea-cards4.html",
       "position": "before-footer"}
    ]
  }
oppure direttamente una lista.

Posizioni supportate:
  before-footer    prima del <footer> (default; se manca un footer -> end)
  after-section:N  subito dopo l'N-esimo <section> del body (N da 1)
  before-section:N subito prima dell'N-esimo <section>
  end              in coda al <body>

L'iniezione e' IDEMPOTENTE: un marker commento <!-- ea-inject:<hash> -->
identifica il blocco gia' inserito; se il file del blocco cambia, il vecchio
blocchetto (marker + nodi fino al marker di chiusura) viene rimosso e
sostituito con la versione aggiornata.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

from bs4 import BeautifulSoup, Comment

DEFAULT_POSITION = "before-footer"


def find_config(name: str) -> Path:
    local = Path.cwd() / name
    if local.exists():
        return local
    return Path(__file__).resolve().parent / name


def load_entries(config_path: Path):
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        return data.get("blocks", [])
    raise ValueError(f"formato di {config_path} non riconosciuto "
                     "(attesa lista o oggetto con chiave 'blocks')")


def _has_other_versions(soup, block_name: str, current_marker: str) -> bool:
    """True se nella pagina esistono copie del blocco in versione diversa."""
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        txt = str(c)
        if f"ea-inject:{block_name}:" in txt and current_marker not in txt:
            return True
    return False


def _remove_old_block(soup, block_name: str) -> int:
    """Rimuove le copie precedenti dello stesso blocco (stesso nome file,
    qualunque sia la versione). Ritorna il numero di copie rimosse."""
    removed = 0
    for c in list(soup.find_all(string=lambda s: isinstance(s, Comment))):
        if f"ea-inject:{block_name}:" in c:
            nxt = c.next_sibling
            while nxt is not None and not (
                isinstance(nxt, Comment) and "ea-inject-end" in nxt):
                old = nxt
                nxt = nxt.next_sibling
                old.extract()
            if nxt is not None:
                nxt.extract()
            c.extract()
            removed += 1
    return removed


def _insert_nodes(anchor, nodes, comment, comment_end, after: bool):
    if after:
        anchor.insert_after(comment)
    else:
        anchor.insert_before(comment)
    for n in nodes:
        comment.insert_before(n) if not after else comment.insert_before(n)
    comment.insert_before(comment_end)


def inject_page(page_path: Path, block_path: Path, position: str,
                dry_run: bool = False) -> str:
    """Ritorna: 'added' | 'updated' | 'unchanged' | messaggio d'errore."""
    page_html = page_path.read_text(encoding="utf-8")
    block_html = block_path.read_text(encoding="utf-8")
    block_hash = hashlib.md5(block_html.encode("utf-8")).hexdigest()[:10]
    block_name = block_path.name
    marker = f"ea-inject:{block_name}:{block_hash}"

    soup = BeautifulSoup(page_html, "html.parser")
    if marker in page_html and not _has_other_versions(soup, block_name, marker):
        return "unchanged"
    if _remove_old_block(soup, block_name):
        action = "updated"
    else:
        action = "added"

    frag = BeautifulSoup(block_html, "html.parser")
    nodes = [n for n in list(frag.contents)
             if getattr(n, "name", None) or (isinstance(n, str) and n.strip())]
    if not nodes:
        return f"ERRORE: {block_path} vuoto"

    comment = Comment(f" {marker} ")
    comment_end = Comment(" ea-inject-end ")

    body = soup.body or soup
    target = None
    after = False
    if position == "before-footer":
        target = soup.find("footer")
        after = False
        if target is None:
            position = "end"
    if position == "end":
        body.append(comment)
        for n in nodes:
            comment.insert_before(n)
        comment.insert_before(comment_end)
    elif position.startswith("after-section:") or position.startswith("before-section:"):
        after = position.startswith("after-")
        idx = int(position.split(":")[1])
        sections = body.find_all("section", recursive=False) or soup.find_all("section")
        if not sections or idx < 1 or idx > len(sections):
            return (f"ERRORE: sezione {idx} non trovata "
                    f"({len(sections)} sezioni in {page_path.name})")
        target = sections[idx - 1]
        _insert_nodes(target, nodes, comment, comment_end, after)
    else:
        return f"ERRORE: posizione '{position}' non riconosciuta"

    if dry_run:
        return f"DRY-RUN: {action}"
    page_path.write_text(str(soup), encoding="utf-8")
    return action


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--site", required=True, help="cartella pubblicata da Mobirise")
    ap.add_argument("--config", default=None,
                    help="inject-config.json (default: cartella progetto, poi tools/)")
    ap.add_argument("--dry-run", action="store_true",
                    help="mostra cosa farebbe senza modificare i file")
    args = ap.parse_args()

    cfg_path = Path(args.config) if args.config else find_config("inject-config.json")
    if not cfg_path.exists():
        print(f"[inject] nessun {cfg_path.name}: niente da iniettare")
        return 0

    site = Path(args.site).resolve()
    if not site.exists():
        print(f"[inject][ERRORE] cartella sito inesistente: {site}")
        return 1

    entries = load_entries(cfg_path)
    if not entries:
        print("[inject] config vuoto: niente da iniettare")
        return 0

    base = cfg_path.parent
    ok = 0
    for e in entries:
        page_rel = e.get("page", "index.html")
        block_rel = e.get("block")
        position = e.get("position", DEFAULT_POSITION)
        page_path = site / page_rel
        block_path = (base / block_rel) if not Path(block_rel).is_absolute() else Path(block_rel)
        if not block_path.exists():
            # fallback: cartella del progetto (cwd) e cartella tools/
            for cand in (Path.cwd() / block_rel,
                         Path(__file__).resolve().parent / block_rel):
                if cand.exists():
                    block_path = cand
                    break
        if not block_path.exists():
            print(f"[inject][ERRORE] blocco non trovato: {block_rel}")
            continue
        if not page_path.exists():
            print(f"[inject][ERRORE] pagina non trovata: {page_path}")
            continue
        res = inject_page(page_path, block_path, position, args.dry_run)
        print(f"[inject] {page_rel} <- {block_rel} ({position}): {res}")
        if res.startswith("ERRORE"):
            continue
        ok += 1
    return 0 if ok else 1


if __name__ == "__main__":
    try:
        import ea_log
        ea_log.start("inject_html")
    except Exception:
        pass
    sys.exit(main())
