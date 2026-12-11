#!/usr/bin/env python3
"""Mulan i18n - automazione del flusso completo (un solo comando).

Esegue in ordine tutte le fasi automatizzabili del processo:

  1. tag       -> mulan.py tag          (prepara il progetto taggato)
  2. translate -> mulan.py translate   (traduce, riusando la cache)
  3. build     -> i18n_build.py        (costruisce output-multilingua)
  4. checks    -> asset_check.py + i18n_check.py su ogni pagina/lingua

L'UNICO passo manuale resta il Publish di Mobirise: dopo aver modificato
i testi nell'app, pubblica il sito nella cartella --site (di solito
"output"), poi lancia questo script. Se i testi NON sono cambiati puoi
rilanciarlo senza ripubblicare: la cache evita di ritradurre.

Esempi (da eseguire nella cartella del progetto, accanto a project.mobirise):

  python C:\\...\\Mobirise-EQA\\tools\\mulan_auto.py --base-url https://equal-arts.eu

  # prima traduzione, revisione umana dei .po, poi il resto:
  python tools/mulan_auto.py --stop-after translate
  #  (correggi i .po con Poedit, poi:)
  python tools/mulan_auto.py --skip-tag --skip-translate --base-url https://equal-arts.eu

  # solo la build + verifiche (dopo un nuovo Publish senza testi nuovi):
  python tools/mulan_auto.py --skip-tag --skip-translate --base-url https://equal-arts.eu

  # solo le verifiche:
  python tools/mulan_auto.py --check-only --base-url https://equal-arts.eu

Codici di uscita: 0 = tutto ok, 1 = errore in una fase, 2 = verifiche con
avvisi (asset rotti o blocchi di traduzione: leggi l'output).
"""

import argparse
import json
import os
import subprocess
import sys
import time

try:                      # log su file condiviso (tools/ea_log.py)
    import ea_log as _ea_log
except Exception:
    _ea_log = None

TOOL_DIR = os.path.dirname(os.path.abspath(__file__))
MULAN = os.path.join(TOOL_DIR, "mulan.py")
BUILDER = os.path.join(TOOL_DIR, "i18n_build.py")
ASSET_CHECK = os.path.join(TOOL_DIR, "asset_check.py")
I18N_CHECK = os.path.join(TOOL_DIR, "i18n_check.py")

BAR = "=" * 70
DEVNULL = subprocess.DEVNULL


# ---------------------------------------------------------------- git ----
def repo_root():
    """Root del repository del tool (risale da tools/), None se non c'e'."""
    d = TOOL_DIR
    for _ in range(4):
        if os.path.isdir(os.path.join(d, ".git")):
            return d
        d = os.path.dirname(d)
    return None


def check_tool_updates(timeout=10):
    """Quanti commit il tool e' in ritardo rispetto a origin/main.
    Ritorna -1 se non determinabile (es. offline, git assente)."""
    root = repo_root()
    if not root:
        return -1
    try:
        subprocess.run(["git", "-C", root, "fetch", "--quiet"],
                       timeout=timeout, stdout=DEVNULL, stderr=DEVNULL)
        r = subprocess.run(
            ["git", "-C", root, "rev-list", "--count", "HEAD..origin/main"],
            capture_output=True, text=True, timeout=timeout)
        if r.returncode == 0:
            return int((r.stdout or "0").strip() or 0)
    except Exception:
        pass
    return -1


def self_update():
    """Aggiorna il tool con pull sicuro: backup dei file sporchi,
    stash, pull --ff-only, ripristino. Non tocca MAI i progetti."""
    root = repo_root()
    if not root:
        print("[ERRORE] non trovo il repository del tool (cartella .git)")
        return 1
    print(f"Aggiornamento del tool in {root}")

    behind = check_tool_updates()
    if behind == 0:
        print("Già aggiornato: nessun commit nuovo su origin/main.")
        return 0

    dirty = []
    r = subprocess.run(["git", "-C", root, "status", "--porcelain"],
                       capture_output=True, text=True)
    if r.returncode == 0 and r.stdout.strip():
        dirty = [l[3:].strip() for l in r.stdout.splitlines() if l.strip()]

    stashed = False
    if dirty:
        bdir = os.path.join(os.path.expanduser("~"), ".mulan",
                            "tool-backup-" + time.strftime("%Y%m%d-%H%M%S"))
        for rel in dirty:
            src = os.path.join(root, rel)
            dst = os.path.join(bdir, rel)
            if os.path.isfile(src):
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
        print(f"File locali modificati ({len(dirty)}): messi in stash + "
              f"copia di sicurezza in {bdir}")
        for rel in dirty:
            print(f"  {rel}")
        if subprocess.call(["git", "-C", root, "stash", "push", "-u", "-m",
                            "mulan_auto self-update"],
                           stdout=DEVNULL, stderr=DEVNULL) == 0:
            stashed = True
    else:
        print("Repository pulito: nessun file locale da proteggere.")

    rc = subprocess.call(["git", "-C", root, "pull", "--ff-only"])
    if rc != 0:
        print("[ERRORE] pull non riuscito: ripristino lo stato precedente.")
        if stashed:
            subprocess.call(["git", "-C", root, "stash", "pop"],
                            stdout=DEVNULL, stderr=DEVNULL)
        return rc

    if stashed:
        pop = subprocess.call(["git", "-C", root, "stash", "pop"],
                              stdout=DEVNULL, stderr=DEVNULL)
        if pop == 0:
            print("Modifiche locali ripristinate sopra la nuova versione.")
        else:
            print("[AVVISO] le tue modifiche locali sono nello stash e nella")
            print("copia di sicurezza: recupera/concata a mano con")
            print(f"  git -C {root} stash list")
            print(f"  git -C {root} stash show -p stash@{{0}}")
    print("Aggiornamento completato.")
    return 0


def project_snapshot(work, label, quiet=False):
    """Commit LOCALE nella cartella del progetto (nessun push, nessun
    server): punto di ripristino prima delle fasi che modificano dati
    (project-mulan.mobirise, translations.json, assets/i18n).
    Non blocca mai il flusso se git non e' disponibile."""
    try:
        if not os.path.isdir(os.path.join(work, ".git")):
            if subprocess.call(["git", "-C", work, "init", "-q"],
                               stdout=DEVNULL, stderr=DEVNULL) != 0:
                return False
            gi = os.path.join(work, ".gitignore")
            if not os.path.exists(gi):
                with open(gi, "w", encoding="utf-8") as f:
                    f.write("output/\noutput-multilingua/\n")
        if subprocess.call(["git", "-C", work, "add", "-A"],
                           stdout=DEVNULL, stderr=DEVNULL) != 0:
            return False
        r = subprocess.run(["git", "-C", work, "diff", "--cached", "--quiet"],
                           stdout=DEVNULL, stderr=DEVNULL)
        if r.returncode == 0:
            if not quiet:
                print(f"[snapshot] niente di nuovo da salvare ({label})")
            return True
        idargs = ["-c", "user.name=Mulan snapshot",
                  "-c", "user.email=mulan@localhost",
                  "-c", "commit.gpgsign=false"]
        msg = f"snapshot: {label} ({time.strftime('%Y-%m-%d %H:%M')})"
        if subprocess.call(["git", "-C", work] + idargs + ["commit", "-q", "-m", msg],
                           stdout=DEVNULL, stderr=DEVNULL) != 0:
            return False
        if not quiet:
            print(f"[snapshot] salvato: {msg}")
            print("           (verifica diff: git diff; rollback: git checkout -- <file>; "
                  "storico: git log --oneline)")
        return True
    except Exception:
        return False


def run(cmd, cwd, step):
    print(f"\n{BAR}\n[{step}] $ {subprocess.list2cmdline(cmd)}\n{BAR}")
    t0 = time.time()
    # output del sottoprocesso catturato riga per riga: finisce anche nel
    # file di log (logs/mulan_auto.log) oltre che in console
    if _ea_log is not None:
        code = _ea_log.run_logged(cmd, cwd)
    else:
        code = subprocess.call(cmd, cwd=cwd)
    dt = time.time() - t0
    if code == 0:
        print(f"[{step}] OK ({dt:.1f}s)")
    else:
        print(f"[{step}] FALLITO (codice {code})")
    return code


def languages_from_seo(work, explicit):
    """Lingue per le verifiche: --langs vince, altrimenti seo-config.json
    (prima quello del PROGETTO, poi tools/ come fallback)."""
    if explicit:
        return [l.strip() for l in explicit.split(",") if l.strip()]
    for cand in (os.path.join(work, "seo-config.json"),
                 os.path.join(TOOL_DIR, "seo-config.json")):
        if os.path.exists(cand):
            try:
                with open(cand, encoding="utf-8") as f:
                    locales = json.load(f).get("locales", {})
                langs = [l for l in locales if l != "en"]
                if langs:
                    return langs
            except Exception:
                pass
    return ["it", "es", "fr", "de"]


def pages_in(site_dir):
    return [f for f in sorted(os.listdir(site_dir)) if f.endswith(".html")]


def do_checks(args, work, langs):
    """Verifiche post-build. Ritorna il numero di problemi trovati."""
    site = os.path.join(work, args.site)
    out = os.path.join(work, args.out)
    problems = 0
    pages = pages_in(site)

    print(f"\n{BAR}\n[verifiche] pagine: {', '.join(pages)}  lingue: {', '.join(langs)}\n{BAR}")

    for lang in langs:
        for page in pages:
            translated = os.path.join(out, lang, page)
            if not os.path.exists(translated):
                print(f"[verifiche] MANCA {args.out}/{lang}/{page}")
                problems += 1
                continue
            # asset: CSS/JS/immagini risolti?
            # run_logged (se disponibile): l'output passa da sys.stdout, quindi
            # finisce anche nel log del chiamante (altrimenti i sottoprocessi
            # scrivono solo in console, bypassando il Tee, e ogni invocazione
            # ruota il proprio log restando solo l'ultima pagina verificata)
            if _ea_log is not None:
                code = _ea_log.run_logged([sys.executable, ASSET_CHECK, translated],
                                          cwd=work)
            else:
                code = subprocess.call([sys.executable, ASSET_CHECK, translated],
                                       cwd=work)
            if code != 0:
                problems += 1
            # traduzioni applicate?
            original = os.path.join(site, page)
            if _ea_log is not None:
                code = _ea_log.run_logged(
                    [sys.executable, I18N_CHECK, original, translated,
                     "--lang", lang], cwd=work)
            else:
                code = subprocess.call(
                    [sys.executable, I18N_CHECK, original, translated, "--lang", lang],
                    cwd=work)
            if code != 0:
                problems += 1

    print(f"\n{BAR}\n[verifiche] "
          + ("TUTTE COMPLETATE: leggi l'output sopra per i dettagli."
             if problems == 0 else
             f"{problems} verifiche con problemi/avvisi (vedi sopra).")
          + f"\n{BAR}")
    return problems


def main():
    ap = argparse.ArgumentParser(
        description="Automazione completa del flusso Mulan i18n "
                    "(tag -> translate -> build -> verifiche)")
    ap.add_argument("--work", default=".",
                    help="cartella del progetto (dove sta project.mobirise); default: cartella corrente")
    ap.add_argument("--site", default="output",
                    help="cartella pubblicata da Mobirise; default: output")
    ap.add_argument("--out", default="output-multilingua",
                    help="cartella risultato; default: output-multilingua")
    ap.add_argument("--base-url", default="",
                    help="es. https://equal-arts.eu (attiva SEO, canonical, sitemap)")
    ap.add_argument("--langs", default="",
                    help="lingue da verificare, separate da virgola (default: da seo-config.json)")
    ap.add_argument("--engines", default="",
                    help="(translate) motori separati da virgola")
    ap.add_argument("--target-langs", default="",
                    help="(translate) lingue target separate da virgola")
    ap.add_argument("--skip-tag", action="store_true", help="salta la fase tag")
    ap.add_argument("--skip-translate", action="store_true", help="salta la fase translate")
    ap.add_argument("--skip-build", action="store_true", help="salta la fase build")
    ap.add_argument("--skip-inject", action="store_true",
                    help="salta l'iniezione dei blocchi custom (inject-config.json)")
    ap.add_argument("--skip-checks", action="store_true", help="salta le verifiche finali")
    ap.add_argument("--check-only", action="store_true",
                    help="esegue solo le verifiche (equivale a tutti gli --skip-*)")
    ap.add_argument("--no-snapshots", action="store_true",
                    help="disattiva i commit locali di sicurezza nella cartella progetto")
    ap.add_argument("--self-update", action="store_true",
                    help="aggiorna il tool (pull sicuro: backup file sporchi + stash) e termina")
    ap.add_argument("--stop-after", choices=["tag", "translate", "build"],
                    help="si ferma dopo la fase indicata (es. per revisionare i .po)")
    args = ap.parse_args()

    if args.self_update:
        sys.exit(self_update())

    if args.check_only:
        args.skip_tag = args.skip_translate = args.skip_build = True
        args.skip_checks = False

    work = os.path.abspath(args.work)
    if not os.path.isdir(work):
        print(f"[ERRORE] cartella progetto inesistente: {work}")
        sys.exit(1)
    site = os.path.join(work, args.site)

    print(BAR)
    print("MULAN AUTO - flusso automatizzato")
    print(f"  progetto : {work}")
    print(f"  sito     : {args.site}   output: {args.out}")
    print(f"  base-url : {args.base_url or '(non impostata: SEO disattivata)'}")
    print(BAR)

    langs = languages_from_seo(work, args.langs)
    rc = 0

    # ---- avviso aggiornamenti del tool (mai automatico: tu decidi) ------
    behind = check_tool_updates()
    if behind > 0:
        print(f"\n[AVVISO] il tool ha {behind} aggiornamento(i) su GitHub.")
        print("  Aggiorna quando vuoi con:")
        print(f"  python {sys.argv[0]} --self-update\n")

    # ---- snapshot di sicurezza prima della prima fase che modifica dati -
    if not args.no_snapshots:
        snap_label = "pre-flusso"
        if args.skip_tag:
            snap_label = "pre-traduzione" if not args.skip_translate else "pre-build"
        project_snapshot(work, snap_label)

    # ---- 1. tag --------------------------------------------------------
    if not args.skip_tag:
        cmd = [sys.executable, MULAN, "tag"]
        if run(cmd, work, "1. tag") != 0:
            sys.exit(1)
    else:
        print("\n[1. tag] saltato (--skip-tag)")

    # ---- 2. translate ---------------------------------------------------
    if not args.skip_translate:
        cmd = [sys.executable, MULAN, "translate"]
        if args.engines:
            cmd += ["--engines", args.engines]
        if args.target_langs:
            cmd += ["--target-langs", args.target_langs]
        if run(cmd, work, "2. translate") != 0:
            sys.exit(1)
    else:
        print("\n[2. translate] saltato (--skip-translate)")

    if args.stop_after == "translate":
        print(f"""
{BAR}
STOP DOPO TRADUZIONE (come richiesto con --stop-after translate).

Prossimi passi manuali:
  1. Se hai modificato i testi in Mobirise: apri Mobirise e PUBLISH
     nella cartella '{args.site}'.
  2. (Facoltativo) Correggi le traduzioni nei file .po con Poedit, poi:
        python {MULAN} import-po po/*.po
  3. Completa il flusso con:
        python {sys.argv[0]} --skip-tag --skip-translate --base-url {args.base_url or '<base-url>'}
{BAR}""")
        sys.exit(0)

    if args.stop_after == "tag":
        print(f"\n{BAR}\nSTOP DOPO TAG (come richiesto). Rilancia senza --stop-after per continuare.\n{BAR}")
        sys.exit(0)

    # ---- 2.5 iniezione blocchi custom (inject-config.json) ----------------
    if not args.skip_inject and os.path.exists(
            os.path.join(work, "inject-config.json")):
        cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                            "inject_html.py"),
               "--site", args.site]
        if run(cmd, work, "2.5 inject") != 0:
            sys.exit(1)
    elif os.path.exists(os.path.join(work, "inject-config.json")):
        print("\n[2.5 inject] saltato (--skip-inject)")

    # ---- 3. build --------------------------------------------------------
    if not args.skip_build:
        if not os.path.isdir(site):
            print(f"""
[ERRORE] Non trovo la cartella pubblicata: {site}

Questo e' l'unico passo che NON posso fare io: apri Mobirise e premi
PUBLISH nella cartella '{args.site}', poi rilancia questo comando.
{BAR}""")
            sys.exit(1)
        cmd = [sys.executable, BUILDER,
               "--site", args.site, "--out", args.out]
        if args.base_url:
            cmd += ["--base-url", args.base_url]
        if run(cmd, work, "3. build") != 0:
            sys.exit(1)
    else:
        print("\n[3. build] saltato (--skip-build)")

    if args.stop_after == "build":
        print(f"\n{BAR}\nSTOP DOPO BUILD (come richiesto). Verifiche: rilancia con --check-only.\n{BAR}")
        sys.exit(0)

    # ---- 4. verifiche ------------------------------------------------------
    if not args.skip_checks:
        problems = do_checks(args, work, langs)
        print(f"""
PROSSIMO PASSO: anteprima nel browser prima di caricare online (FTP):

    python -m http.server 8000 -d {args.out}
    poi apri  http://localhost:8000/          (inglese, default)
    e         http://localhost:8000/it/       (esempio: italiano)
""")
        if _ea_log is not None:
            _ea_log.summarize()
        sys.exit(2 if problems else 0)

    if _ea_log is not None:
        _ea_log.summarize()
    sys.exit(rc)


if __name__ == "__main__":
    try:
        import ea_log
        _EA_LOG = ea_log.start("mulan_auto")
    except Exception:
        _EA_LOG = None
    main()
