#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ea_log - log condiviso per i tool Equal-Arts/mulan.

Ogni tool, all'avvio, attiva il proprio log con:

    import ea_log
    log = ea_log.start("nome_tool")     # es. "aggiorna", "mulan_auto", ...

Da quel momento TUTTO cio' che il tool stampa (stdout e stderr) va anche
su  <cartella-corrente>/logs/<nome_tool>.log  (con intestazione data/ora
per ogni esecuzione). La cartella si cambia con la variabile d'ambiente
EA_LOG_DIR o con l'argomento base di start().

ROTAZIONE: a ogni avvio il log precedente viene spostato su
<nome_tool>-old.log (sovrascrivendo l'eventuale piu' vecchio). Restano
quindi al massimo 2 esecuzioni per tool: quella corrente (<nome>.log) e
la precedente (<nome>-old.log). Nessun accrescimento infinito.

Le barre di avanzamento scritte con '\\r' (es. il progresso di mulan
translate) finiscono solo in console: nel file verrebbero riga dopo
riga accavallate e gonfierebbero il log di centinaia di KB inutili.

I sottoprocessi vanno lanciati con run_logged() cosi' il loro output finisce
anch'esso nel log del tool chiamante. A fine esecuzione summarize() ristampa
solo le righe con errori/avvisi, per non cercarle a mano nell'output lungo.

Mai fatale: se il file di log non e' scrivibile si continua senza log.
"""

import datetime
import os
import subprocess
import sys
from pathlib import Path

# pattern cercati da summarize() per il riepilogo a fine esecuzione
ERROR_PATTERNS = ("ERRORE", "Traceback", "FALLITO", "ROTTI",
                  "[attenzione]", "[warn]")

_LOG_PATH = None
_LOG_FH = None
_START_OFF = 0


class _Tee:
    """Scrive su piu' stream (console + file di log).

    Sul file di log (log_file) i chunk contenenti '\\r' vengono saltati:
    sono le barre di avanzamento, utili solo in console.
    """

    def __init__(self, *streams, log_file=None):
        self._streams = streams
        self._log_file = log_file

    def write(self, s):
        n = 0
        for st in self._streams:
            if st is self._log_file and "\r" in s:
                continue  # barra di avanzamento: solo console, non nel file
            try:
                n = st.write(s) or n
            except Exception:
                pass
        # flush subito: il file di log deve essere leggibile in ogni momento
        # (es. da summarize() a fine esecuzione)
        for st in self._streams:
            try:
                st.flush()
            except Exception:
                pass
        return n

    def flush(self):
        for st in self._streams:
            try:
                st.flush()
            except Exception:
                pass


def log_dir(base=None) -> Path:
    """Cartella dei log: argomento > env EA_LOG_DIR > <cwd>/logs."""
    d = Path(base or os.environ.get("EA_LOG_DIR") or (Path.cwd() / "logs"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def rotate(path: Path):
    """Sposta il log precedente su <name>-old.log (sovrascrive il vecchio -old):
    restano al massimo 2 generazioni di log per tool."""
    try:
        if path.is_file() and path.stat().st_size > 0:
            old = path.with_name(path.stem + "-old.log")
            if old.exists():
                old.unlink()
            path.replace(old)
    except OSError:
        pass  # la rotazione e' un privilegio, non un requisito


def start(name, base=None):
    """Attiva il tee su logs/<name>.log e ritorna il path (o None)."""
    global _LOG_PATH, _LOG_FH, _START_OFF
    try:
        path = log_dir(base) / f"{name}.log"
        rotate(path)
        fh = open(path, "a", encoding="utf-8", errors="replace")
        _START_OFF = fh.tell()
        fh.write(f"\n========== {datetime.datetime.now():%Y-%m-%d %H:%M:%S} "
                 f"- {name} ==========\n")
        fh.flush()
        _LOG_PATH, _LOG_FH = path, fh
        sys.stdout = _Tee(sys.__stdout__, fh, log_file=fh)
        sys.stderr = _Tee(sys.__stderr__, fh, log_file=fh)
        print(f"[log] output completo su {path}")
        return path
    except Exception as e:
        print(f"[log] avviso: log su file non disponibile ({e})")
        return None


def run_logged(cmd, cwd=None) -> int:
    """Esegue un sottoprocesso riga per riga: l'output passa da sys.stdout,
    quindi finisce sia in console sia nel log corrente. stderr e' unito."""
    printable = (subprocess.list2cmdline([str(c) for c in cmd])
                 if os.name == "nt" else " ".join(str(c) for c in cmd))
    print(f"$ {printable}")
    try:
        proc = subprocess.Popen([str(c) for c in cmd],
                                cwd=str(cwd) if cwd is not None else None,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError as e:
        print(f"ERRORE: comando non trovato: {e}")
        return 127
    for line in proc.stdout or []:
        sys.stdout.write(line if line.endswith("\n") else line + "\n")
    proc.wait()
    return proc.returncode or 0


def summarize(path=None, patterns=ERROR_PATTERNS, max_lines=40):
    """Ristampa SOLO le righe di questa esecuzione che contengono errori
    o avvisi: il riepilogo da leggere a fondo console senza scrollare."""
    try:
        p = Path(path or _LOG_PATH or "")
        if not p.is_file():
            return
        with open(p, encoding="utf-8", errors="replace") as fh:
            fh.seek(_START_OFF if path in (None, _LOG_PATH) else 0)
            lines = fh.read().splitlines()
    except Exception:
        return
    hits = [(i, ln) for i, ln in enumerate(lines, 1)
            if any(pat in ln for pat in patterns)]
    if not hits:
        print("\n[riepilogo] nessun errore o avviso in questa esecuzione.")
        return
    print(f"\n[riepilogo] {len(hits)} righe con errori/avvisi "
          f"(dettagli completi: {p}):")
    for i, ln in hits[:max_lines]:
        print(f"  riga {i}: {ln}")
    if len(hits) > max_lines:
        print(f"  ... e altre {len(hits) - max_lines}: vedi il file di log.")


def close():
    """Ripristina stdout/stderr e chiude il file di log."""
    global _LOG_FH
    try:
        sys.stdout = sys.__stdout__
        sys.stderr = sys.__stderr__
    except Exception:
        pass
    try:
        if _LOG_FH:
            _LOG_FH.close()
    except Exception:
        pass
    _LOG_FH = None
