#!/usr/bin/env python3
r"""Corregge una scritta (refuso) in TUTTI i file del flusso Mulan.

Uso:
    python tools/fix-string.py "Harriett" "Harriet" \
        [--work C:\Dati\WebProjects\levocidiastarte\equal-arts.eu]

Cosa corregge (sempre case-sensitive, quindi le chiavi i18n minuscole
non vengono toccate):
  1. tutti i *.mobirise nella cartella del repo e in --work (testo visibile);
  2. translations.json in --work (source + valori lingua; le chiavi sono
     minuscole e non vengono sfiorate);
  3. mulan_translation_cache.json nel repo (chiavi e valori: cosi' le
     traduzioni esistenti restano utilizzabili senza ritradurre a pagamento);
  4. assets/i18n/*.json (solo i valori, le chiavi sono identificativi).

La sostituzione avviene sul testo grezzo (formatting invariato, diff
minimi) e dopo ogni scrittura il JSON viene ricaricato per verificarne
la validita'.
"""
import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def fix_text(path, old, new, validate=True):
    """Sostituzione a livello di BYTE (preserva gli escape unicode,
    l'indentazione e le fine riga originali); verifica che il JSON
    resti valido dopo la scrittura."""
    if not path.exists():
        return 0
    data = path.read_bytes()
    n = data.count(old.encode("utf-8"))
    if n:
        path.write_bytes(data.replace(old.encode("utf-8"), new.encode("utf-8")))
        if validate:
            json.loads(path.read_text(encoding="utf-8"))
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("old", help="testo errato (case-sensitive)")
    ap.add_argument("new", help="testo corretto")
    ap.add_argument("--work", default="",
                    help=r"cartella di lavoro col progetto pubblicato "
                         "(translations.json, *.mobirise)")
    args = ap.parse_args()
    if args.old == args.new:
        sys.exit("[ERRORE] i due testi sono identici")
    if not args.old:
        sys.exit("[ERRORE] testo da cercare vuoto")
    if args.old.lower() != args.old:
        print("[NOTA] ricerca case-sensitive: le chiavi data-i18n "
              "(minuscole) non vengono toccate")

    work = Path(args.work) if args.work else None
    total = 0

    # 1) progetti .mobirise (repo + work)
    for d in (REPO, work):
        if d is None or not d.is_dir():
            continue
        for p in sorted(d.glob("*.mobirise")):
            n = fix_text(p, args.old, args.new)
            if n:
                print(f"  {p}: {n} sostituzioni")
            total += n

    # 2) database traduzioni nella cartella di lavoro
    if work:
        p = work / "translations.json"
        n = fix_text(p, args.old, args.new)
        if n:
            print(f"  {p}: {n} sostituzioni (source + valori)")
        total += n

    # 3) cache delle traduzioni (repo): chiavi e valori, cosi' non si
    #    ritraduce a pagamento la stringa corretta
    p = REPO / "mulan_translation_cache.json"
    n = fix_text(p, args.old, args.new)
    if n:
        print(f"  {p}: {n} sostituzioni (cache)")
    total += n

    # 4) file i18n di runtime (solo valori; chiavi minuscole intoccate)
    for d in (REPO, work):
        if d is None or not d.is_dir():
            continue
        for p in sorted(d.glob("assets/i18n/*.json")):
            n = fix_text(p, args.old, args.new)
            if n:
                print(f"  {p}: {n} sostituzioni (valori)")
            total += n

    print(f"[fix-string] totale: {total} sostituzioni di "
          f"{args.old!r} -> {args.new!r}")
    if total == 0:
        print("  (nessuna occorrenza trovata: forse gia' corretto?)")


if __name__ == "__main__":
    main()
