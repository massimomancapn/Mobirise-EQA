#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AGGIORNA TUTTO - flusso completo Equal-Arts multilingua in un comando.

uso:
    cd C:\\Dati\\WebProjects\\levocidiastarte\\equal-arts.eu
    python C:\\Dati\\Workspaces\\PythonPyCharm\\Mobirise-EQA\\tools\\aggiorna.py

oppure passando la cartella del progetto come argomento:
    python ...\\tools\\aggiorna.py C:\\Dati\\WebProjects\\levocidiastarte\\equal-arts.eu

Cosa fa, in ordine (tutto automatico tranne il click su Pubblica):
  0) git pull del repository del tool
  1) tag + translate   (mulan_auto.py --stop-after translate)
  2) se serve il publish: trova Mobirise.exe, apre project-mulan, resta in
     ATTESA controllando ogni 3s i file di output\\ e riparte DA SOLO appena
     il Publish riesce (max PUB_MAXWAIT secondi, default 1800)
  3) build multilingua + verifiche
  4) anteprima opzionale su http://localhost:8000

Variabili d'ambiente opzionali:
  PUB_MAXWAIT        attesa max del publish in secondi (default 1800)
  MOBIRISE_EXE_PATH  percorso completo di Mobirise.exe se l'auto-rilevamento
                     non lo trova (es. installazione non standard)

LIMITE DOCUMENTATO (perche' c'e' l'attesa al punto 2):
  - Mobirise non ha opzioni CLI per pubblicare: e' un'app Electron e accetta
    solo flag Chromium (es. --enable-logging). Publish/Export esistono SOLO
    dentro l'app; la richiesta e' aperta da anni sui forum ufficiali e non e'
    mai stata implementata.
  - Aprire il progetto da CLI (Mobirise.exe file.mobirise) di solito funziona
    ma non e' documentato: se non si apre, trascina il file nella finestra di
    Mobirise (drag-and-drop sempre funzionante).
  - Automatizzare il click su Pubblica con AutoHotkey/UIAutomation e'
    teoricamente possibile ma volutamente NON attivo: e' fragile (si rompe a
    ogni aggiornamento dell'app) e rischioso (puo' pubblicare via FTP invece
    che sulla cartella locale).
  - Per evitare del tutto l'attesa: fai il Publish PRIMA di lanciare questo
    script; il controllo sulla data saltera' il passo da solo.
"""

import argparse
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

try:                      # log su file condiviso (tools/ea_log.py)
    import ea_log
except Exception:         # pragma: no cover
    ea_log = None

TOOL_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent


def find_mobirise_exe():
    """Trova Mobirise.exe: variabile d'ambiente, percorsi standard, PATH."""
    env = os.environ.get("MOBIRISE_EXE_PATH", "").strip()
    if env:
        p = Path(env)
        return p if p.is_file() else None
    local = os.environ.get("LOCALAPPDATA", "")
    candidates = []
    if local:
        candidates += [Path(local, "Programs", "Mobirise", "Mobirise.exe"),
                       Path(local, "Mobirise", "Mobirise.exe")]
    candidates += [Path(os.environ.get("ProgramFiles", ""), "Mobirise", "Mobirise.exe"),
                   Path(os.environ.get("ProgramFiles(x86)", ""), "Mobirise", "Mobirise.exe")]
    for c in candidates:
        try:
            if c.is_file():
                return c
        except OSError:
            pass
    found = shutil.which("Mobirise.exe")
    return Path(found) if found else None


def publish_needed(project_mulan: Path, out_index: Path) -> bool:
    """Serve il publish? True se output/index.html manca o e' piu' vecchio
    di project-mulan.mobirise (confronto sulla data di modifica)."""
    if not out_index.is_file():
        return True
    try:
        return out_index.stat().st_mtime < project_mulan.stat().st_mtime
    except OSError:
        return True


def run(cmd, cwd=None) -> int:
    # attraverso run_logged: l'output del sottoprocesso finisce anche nel file di log
    if ea_log is not None:
        return ea_log.run_logged(cmd, cwd)
    print()
    print("$ " + " ".join(str(c) for c in cmd))
    return subprocess.call([str(c) for c in cmd],
                           cwd=str(cwd) if cwd is not None else None)


def open_in_mobirise(project: Path) -> None:
    """Apre il progetto in Mobirise (exe rilevato) o con l'app associata.

    Su Windows Mobirise viene lanciato DETACHED: processo separato, con la
    propria finestra, senza ereditare la nostra console (cosi' i suoi
    messaggi di Chromium, es. errori GPU innocui, non finiscono nell'output
    del flusso e non possono interferire con la console di aggiorna.py)."""
    exe = find_mobirise_exe()
    if exe is not None:
        print(f'   Apro Mobirise: "{exe}"')
        try:
            kw = {}
            if os.name == "nt":
                kw["creationflags"] = (subprocess.DETACHED_PROCESS
                                       | subprocess.CREATE_NEW_PROCESS_GROUP)
                kw["close_fds"] = True
            subprocess.Popen([str(exe), str(project)], **kw)
            return
        except OSError as e:
            print(f"   [warn] impossibile avviare '{exe}': {e}")
    print("   Mobirise.exe non trovato nei percorsi standard: apro il file con")
    print("   l'applicazione associata (imposta MOBIRISE_EXE_PATH per forzarlo).")
    try:
        os.startfile(str(project))          # Windows
    except AttributeError:
        print(f"   Apri manualmente il progetto: {project}")


def _last_site_file() -> Path:
    """File dove ricordiamo l'ultima cartella progetto usata con successo."""
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base, "Mobirise-EQA", "ultima-cartella-progetto.txt")


def remember_site(site: Path) -> None:
    try:
        f = _last_site_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(str(site), encoding="utf-8")
    except OSError:
        pass


def recall_site():
    """Ultima cartella progetto usata (se esiste e contiene un progetto)."""
    try:
        f = _last_site_file()
        if f.is_file():
            p = Path(f.read_text(encoding="utf-8").strip())
            if (p / "project.mobirise").is_file():
                return p
    except OSError:
        pass
    return None


def main() -> int:
    ap = argparse.ArgumentParser(
        prog="aggiorna.py",
        description="Flusso completo Equal-Arts: pull tool, tag+translate, "
                    "publish condizionale da Mobirise, build multilingua, anteprima.")
    ap.add_argument("site", nargs="?", default=".",
                    help="cartella del progetto (default: cartella corrente)")
    ap.add_argument("--base-url", default="https://equal-arts.eu",
                    help="URL pubblico del sito (default: https://equal-arts.eu)")
    ap.add_argument("--pub-maxwait", type=int,
                    default=int(os.environ.get("PUB_MAXWAIT", "1800")),
                    help="attesa max del publish in secondi (default: 1800)")
    ap.add_argument("--port", type=int, default=8000,
                    help="porta del server di anteprima (default: 8000)")
    args = ap.parse_args()

    site = Path(args.site).resolve()
    if not (site / "project.mobirise").is_file() and args.site == ".":
        # lanciato da una cartella senza progetto: proviamo l'ultima usata
        last = recall_site()
        if last is not None:
            site = last
            print(f"[info] qui non c'e' un progetto: uso l'ultima cartella usata: {site}")
    pm = site / "project-mulan.mobirise"
    out_index = site / "output" / "index.html"
    if not (site / "project.mobirise").is_file():
        last = recall_site()
        print(f"[ERRORE] project.mobirise non trovato in {site}")
        if last is not None and last != site:
            print(f"         (nemmeno nell'ultima cartella usata: {last})")
        print("         lancia il comando dalla cartella del progetto, oppure:")
        print(f"         python {TOOLS_DIR / 'aggiorna.py'} C:\\Dati\\WebProjects\\levocidiastarte\\equal-arts.eu")
        return 1
    remember_site(site)

    print("=" * 70)
    print(" AGGIORNA TUTTO")
    print(f"   tool     : {TOOL_ROOT}")
    print(f"   progetto : {site}")
    print(f"   base-url : {args.base_url}")
    print("=" * 70)
    _LOG = ea_log.start("aggiorna") if ea_log is not None else None

    # --- 0) aggiorna il tool da GitHub ---------------------------------
    print("\n[0. pull] aggiornamento tool da GitHub...")
    rc = run(["git", "pull", "--ff-only"], cwd=TOOL_ROOT)
    if rc != 0:
        print("[warn] git pull fallito: proseguo con la versione locale del tool.")

    # --- 1) tag + translate --------------------------------------------
    print("\n[1. tag+translate] raccolta stringhe e traduzioni...")
    rc = run([sys.executable, TOOLS_DIR / "mulan_auto.py",
              "--base-url", args.base_url,
              "--stop-after", "translate", "--skip-checks"], cwd=site)
    if rc != 0:
        print("[ERRORE] flusso interrotto al tag+translate: controlla l'output sopra.")
        if ea_log is not None:
            ea_log.summarize()
        return 1

    # --- 2) publish da Mobirise, solo se davvero necessario ------------
    if not publish_needed(pm, out_index):
        print("\n[2. publish] output\\ risulta gia' aggiornato: passo diretto al build.")
    else:
        print("\n[2. publish] SERVE IL PUBLISH: output\\ e' piu' vecchio di project-mulan.mobirise.")
        open_in_mobirise(pm)
        print("\n   Fai PUBLISH su cartella locale output\\ (la solita): riparto DA")
        print(f"   SOLO appena il publish viene rilevato (controllo ogni 3s, max {args.pub_maxwait}s).")
        waited = 0
        while waited < args.pub_maxwait:
            time.sleep(3)
            waited += 3
            if not publish_needed(pm, out_index):
                time.sleep(2)   # margine: Mobirise puo' scrivere altri file
                print("\n[2. publish] Publish rilevato: output\\ aggiornato. Proseguo.")
                break
            if waited % 15 == 0:
                print(f"   ... in attesa del Publish ({waited}s trascorsi)")
        else:
            print(f"\n[attenzione] attesa publish scaduta dopo {args.pub_maxwait}s: proseguo col build.")
            print("             Se il publish non e' riuscito, il build usera' l'output precedente.")

    # --- 3) build multilingua + verifiche ------------------------------
    print("\n[3. build] output multilingua + verifiche...")
    rc = run([sys.executable, TOOLS_DIR / "mulan_auto.py",
              "--base-url", args.base_url,
              "--skip-tag", "--skip-translate"], cwd=site)
    if rc == 2:
        # mulan_auto esce 2 quando il BUILD e' riuscito ma le verifiche
        # (asset_check / i18n_check) hanno segnalato problemi: non e'
        # un errore di flusso, sono gli avvisi gia' stampati sopra.
        print("\n[attenzione] build riuscito, ma le verifiche hanno segnalato")
        print("             problemi (asset ROTTI / testi senza traduzione):")
        print("             rileggi i blocchi [asset_check] e [Check] sopra.")
    elif rc != 0:
        print("[ERRORE] flusso interrotto al build: controlla l'output sopra.")
        if ea_log is not None:
            ea_log.summarize()
        return 1

    # --- 4) anteprima opzionale ----------------------------------------
    try:
        ans = input(f"\nAvviare l'anteprima su http://localhost:{args.port} ? [S/n] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        ans = "n"
    if ans in ("", "s", "si", "y", "yes"):
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = subprocess.CREATE_NEW_CONSOLE  # finestra dedicata
        try:
            subprocess.Popen([sys.executable, "-m", "http.server", str(args.port),
                              "-d", str(site / "output-multilingua")], **kw)
            webbrowser.open(f"http://localhost:{args.port}/it/")
            print("   Server di anteprima avviato (Ctrl+C sulla sua finestra per fermarlo).")
        except OSError as e:
            print(f"   [warn] impossibile avviare il server: {e}")
            print(f"   A mano:  python -m http.server {args.port} -d output-multilingua")

    # riepilogo: solo le righe con errori/avvisi, senza scrollare l'output
    if ea_log is not None:
        ea_log.summarize()
    print("\n" + "=" * 70)
    print(" AGGIORNA TUTTO: COMPLETATO")
    print("=" * 70)
    if ea_log is not None:
        ea_log.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n[interrutto] flusso fermato dall'utente.")
        sys.exit(130)
