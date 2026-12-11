#!/usr/bin/env python3
"""Mulan i18n - interfaccia grafica semplice (tkinter, solo stdlib).

Progettata per essere usata SENZA manuale: i pulsanti sono i passi del
flusso, in ordine, numerati; un'etichetta di guida dice sempre qual e' il
prossimo passo; il pulsante ? Aiuto apre un riepilogo essenziale.

Avvio (consigliato, dalla cartella del progetto):
    python C:\\...\\Mobirise-EQA\\tools\\mulan_gui.py

Le impostazioni (cartella progetto, site/out/base-url, motori, lingue)
vengono memorizzate e riproposte alla prossima apertura.
"""

import json
import os
import queue
import signal
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from tkinter import filedialog, messagebox, ttk

TOOL_DIR = os.path.dirname(os.path.abspath(__file__))
MULAN = os.path.join(TOOL_DIR, "mulan.py")
BUILDER = os.path.join(TOOL_DIR, "i18n_build.py")
AUTO = os.path.join(TOOL_DIR, "mulan_auto.py")
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".mulan_gui.json")

HELP_TEXT = """COME SI USA MULAN - I 6 PASSI (in ordine)

PASSO 1 - Verifica motori
  Controlla quali motori di traduzione sono pronti (chiavi API nelle
  variabili d'ambiente o nel file di configurazione).
  Non serve che funzionino tutti: c'e' il subentro automatico.

CONFIGURAZIONE PER PROGETTO (una tantum, consigliato):
  python tools\\mulan.py init-config
  (lanciato nella cartella del progetto) crea mulan-config.json,
  no-translate-config.json e seo-config.json DEL PROGETTO: da li'
  in poi ogni sito ha le sue lingue, i suoi brand da non tradurre e
  la sua SEO. La cartella del progetto ha SEMPRE la precedenza su
  quella del tool.

PASSO 2 - Tagga il progetto
  Legge project.mobirise e prepara project-mulan.mobirise con le
  etichette data-i18n. NON tocca il tuo progetto: crea una copia.

PASSO 3 - Traduci
  Traduce tutti i testi con i motori, riusando la cache (non si paga
  due volte lo stesso testo). Alla fine trovi translations.json.

  >> A QUESTO PUNTO: apri Mobirise e pubblica il sito (Publish) nella
     cartella "output". La GUI non puo' farlo per te: si fa dall'app. <<

PASSO 4 - Revisione umana (OPZIONALE)
  Esporta i testi in file .po (si aprono con Poedit), correggi a mano
  le traduzioni, poi reimportale con Importa .po.

PASSO 5 - Costruisci il sito multilingua
  Legge la cartella pubblicata e crea le pagine per lingua (it/, es/,
  fr/, de/) con SEO, selettore lingua e verifiche incluse.
  Usalo SEMPRE dopo ogni Publish di Mobirise.

PASSO 6 - Anteprima
  Avvia un mini server locale e apre il sito nel browser per controllare
  tutto prima di caricarlo online (FTP).

FILE CHE PUOI CORREGGERE A MANO (con qualsiasi editor):
  - translations.json     il database delle traduzioni DEL PROGETTO
                          (source -> lingua): qui le correzioni vincono
                          sempre sulle traduzioni automatiche
  - publish-strings.json  i testi che Mobirise genera da solo (banner
                          cookie, GDPR, bottoni); per progetto oppure
                          in tools/ (vale per tutti i siti)
  - no-translate-config.json  i termini da NON tradurre (brand);
                          per progetto, fallback su tools/
  - seo-config.json       le impostazioni SEO della build
  - mulan-config.json     lingue, motori, percorsi del progetto

CACHE DELLE TRADUZIONI (automatica, non si tocca):
  e' GLOBALE: ~/.mulan/mulan_translation_cache.json - la stessa frase
  si traduce una volta sola e la memoria serve a tutti i progetti.
  Le correzioni del singolo sito stanno in translations.json (vincono).

AGGIORNAMENTI DEL TOOL:
  se su GitHub ci sono versioni piu' nuove, appare un bottone giallo:
  'Aggiorna il tool'. Fa un pull sicuro (backup + stash), senza toccare
  i progetti. Da riga di comando: mulan_auto.py --self-update

GUIDA COMPLETA: GUIDA-COMPLETA.md nella cartella del repository.
"""

# (testo breve sul bottone, comando)
STEPS = [
    ("1. Verifica motori", "test-engines"),
    ("2. Tagga il progetto", "tag"),
    ("3. Traduci", "translate"),
    ("4. Esporta .po", "export-po"),
    ("4b. Importa .po", "import-po"),
    ("5. Costruisci sito", "build"),
]


class App:
    def __init__(self, root):
        self.root = root
        root.title("Mulan i18n - tradurre un sito Mobirise in pi\u00f9 lingue")
        root.geometry("920x720")
        self.proc = None
        self.out_queue = queue.Queue()
        self.vars = {}

        pad = {"padx": 6, "pady": 3}
        frm = ttk.Frame(root)
        frm.pack(fill="x", padx=10, pady=(8, 4))

        # ---- intestazione: cartella progetto + Aiuto -------------------
        top = ttk.Frame(frm)
        top.grid(row=0, column=0, columnspan=3, sticky="we")
        top.columnconfigure(0, weight=1)
        ttk.Label(top, text="1) Cartella del progetto (dove sta project.mobirise):"
                  ).grid(row=0, column=0, sticky="w")
        self.btn_update = ttk.Button(top, text="", command=lambda: self.run_step("self-update"))
        # appare solo se il tool ha aggiornamenti su GitHub
        ttk.Button(top, text="? Aiuto", command=self.show_help).grid(row=0, column=2, sticky="e")

        row = 1
        self.v("cwd", os.getcwd())
        ttk.Entry(frm, textvariable=self.v("cwd")).grid(
            row=row, column=0, columnspan=2, sticky="we", **pad)
        ttk.Button(frm, text="Sfoglia...", command=self.pick_cwd).grid(row=row, column=2, **pad)
        row += 1

        # ---- pulsanti del flusso, in ordine ----------------------------
        ttk.Label(frm, text="2) Segui i passi in ordine (ogni pulsante dice cosa fa):"
                  ).grid(row=row, column=0, columnspan=3, sticky="w", pady=(8, 0))
        row += 1
        btnrow = ttk.Frame(frm)
        btnrow.grid(row=row, column=0, columnspan=3, sticky="we", pady=4)
        for i, (label, cmd) in enumerate(STEPS):
            ttk.Button(btnrow, text=label, width=18,
                       command=lambda c=cmd: self.run_step(c)).grid(
                row=0, column=i, padx=3, sticky="we")
        for i in range(len(STEPS)):
            btnrow.columnconfigure(i, weight=1)
        row += 1

        # etichetta di guida contestuale: dice sempre il prossimo passo
        self.lbl_next = tk.Label(frm, text="", foreground="#0a58ca",
                                 wraplength=880, justify="left", anchor="w")
        self.lbl_next.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        row += 1

        # ---- opzioni avanzate (ripiegabili) ----------------------------
        self.adv = ttk.LabelFrame(frm, text="Opzioni (normalmente puoi lasciare tutto com'\u00e8)")
        self.adv.grid(row=row, column=0, columnspan=3, sticky="we", pady=(4, 2))
        self.adv.columnconfigure(1, weight=1)
        ar = 0
        self.add_field(ar, "Motori di traduzione (vuoto = automatico):", "engines",
                       "es. gemini,deepl,google")
        ar += 1
        self.add_field(ar, "Lingue target (vuoto = quelle in config):", "langs",
                       "es. it,es,fr,de")
        ar += 1
        self.add_field(ar, "Cartella .po da esportare/importare:", "po_dir", "po", browse="dir")
        ar += 1
        self.add_field(ar, "Sito pubblicato da Mobirise (--site):", "site", "output", browse="dir")
        ar += 1
        self.add_field(ar, "Cartella risultato (--out):", "out", "output-multilingua", browse="dir")
        ar += 1
        self.add_field(ar, "Indirizzo pubblico (--base-url):", "base_url", "https://equal-arts.eu")
        ar += 1
        self.add_field(ar, "File .po da importare (separati da spazio):", "po_files", "", browse="po")
        ar += 1
        for key, label in (("no_seo", "Niente SEO (--no-seo)"),
                           ("no_shared", "Duplica assets per lingua (--no-shared-assets)"),
                           ("no_select", "Senza selettore lingua (--no-lang-select)")):
            self.v(key, False)
            ttk.Checkbutton(self.adv, text=label, variable=self.v(key)).grid(
                row=ar, column=1, sticky="w", padx=6, pady=1)
            ar += 1
        row += 1

        # ---- anteprima comando + output --------------------------------
        ttk.Label(frm, text="Comando che verr\u00e0 eseguito:").grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(6, 0))
        row += 1
        self.lbl_preview = tk.Label(frm, text="(premi un passo del flusso)",
                                    foreground="#555555", wraplength=880,
                                    justify="left", anchor="w")
        self.lbl_preview.grid(row=row, column=0, columnspan=3, sticky="we", **pad)
        row += 1

        btns = ttk.Frame(root)
        btns.pack(fill="x", padx=10, pady=4)
        ttk.Button(btns, text="6. Anteprima nel browser", command=lambda: self.run_step("preview")
                   ).pack(side="left")
        ttk.Button(btns, text="Apri cartella risultato", command=self.open_out
                   ).pack(side="left", padx=6)
        self.btn_stop = ttk.Button(btns, text="Termina processo", command=self.stop,
                                   state="disabled")
        self.btn_stop.pack(side="left", padx=6)

        self.txt = tk.Text(root, height=14, state="disabled", wrap="word")
        self.txt.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.load_settings()
        self.set_next_hint("start")
        root.after(150, self.pump)
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        # controllo aggiornamenti in background (mai bloccante, mai automatico)
        threading.Thread(target=self._check_updates, daemon=True).start()

    def _check_updates(self):
        try:
            from mulan_auto import check_tool_updates
            behind = check_tool_updates()
        except Exception:
            return
        if behind and behind > 0:
            self.root.after(0, lambda: self._show_update_button(behind))

    def _show_update_button(self, behind):
        self.btn_update.config(
            text=f"\u2b06 Aggiorna il tool ({behind})",
            state="normal")
        self.btn_update.grid(row=0, column=1, sticky="e", padx=(0, 6))
        self.log(f"\n[info] il tool ha {behind} aggiornamento(i) su GitHub: "
                 "premi 'Aggiorna il tool' per il pull sicuro.\n")

    # ---------------- campi / variabili ---------------------------------
    def v(self, key, default=None):
        if key not in self.vars:
            if isinstance(default, bool):
                self.vars[key] = tk.BooleanVar(value=default)
            else:
                self.vars[key] = tk.StringVar(value="" if default is None else default)
        return self.vars[key]

    def add_field(self, row, label, key, placeholder="", browse=None):
        ttk.Label(self.adv, text=label).grid(row=row, column=0, sticky="w", padx=6, pady=2)
        ttk.Entry(self.adv, textvariable=self.v(key)).grid(
            row=row, column=1, sticky="we", padx=6, pady=2)
        if placeholder and not self.v(key).get():
            self.v(key).set(placeholder)
        if browse == "dir":
            ttk.Button(self.adv, text="...", width=3,
                       command=lambda k=key: self.pick_dir(k)).grid(row=row, column=2)
        elif browse == "po":
            ttk.Button(self.adv, text="...", width=3,
                       command=lambda k=key: self.pick_po(k)).grid(row=row, column=2)

    def pick_cwd(self):
        d = filedialog.askdirectory(initialdir=self.v("cwd").get() or os.getcwd())
        if d:
            self.v("cwd").set(d)
            self.save_settings()

    def pick_dir(self, key):
        d = filedialog.askdirectory(initialdir=self.v("cwd").get() or os.getcwd())
        if d:
            self.v(key).set(d)

    def pick_po(self, key):
        files = filedialog.askopenfilenames(initialdir=self.v("cwd").get() or os.getcwd(),
                                            filetypes=[("Gettext PO", "*.po"), ("Tutti", "*.*")])
        if files:
            self.v(key).set(" ".join('"%s"' % f for f in files))

    # ---------------- costruzione comandi -------------------------------
    def build_cmd(self, action):
        cwd = self.v("cwd").get().strip() or os.getcwd()
        py = sys.executable or "python"
        mulan = MULAN if os.path.exists(MULAN) else os.path.join(cwd, "tools", "mulan.py")
        builder = BUILDER if os.path.exists(BUILDER) else os.path.join(cwd, "tools", "i18n_build.py")

        if action == "build":
            cmd = [py, builder,
                   "--site", self.v("site").get().strip() or "output",
                   "--out", self.v("out").get().strip() or "output-multilingua"]
            if self.v("base_url").get().strip():
                cmd += ["--base-url", self.v("base_url").get().strip()]
            if self.v("no_seo").get():
                cmd.append("--no-seo")
            if self.v("no_shared").get():
                cmd.append("--no-shared-assets")
            if self.v("no_select").get():
                cmd.append("--no-lang-select")
            return cmd, cwd

        if action == "preview":
            out_dir = self.v("out").get().strip() or "output-multilingua"
            full = out_dir if os.path.isabs(out_dir) else os.path.join(cwd, out_dir)
            return [py, "-m", "http.server", "8000", "-d", full], cwd

        if action == "import-po":
            files = self.v("po_files").get().split()
            return [py, mulan, "import-po"] + (files or ["po/it.po"]), cwd

        if action == "self-update":
            return [py, AUTO, "--self-update"], TOOL_DIR

        cmd = [py, mulan, action]
        if action == "translate":
            if self.v("engines").get().strip():
                cmd += ["--engines", self.v("engines").get().strip()]
            if self.v("langs").get().strip():
                cmd += ["--target-langs", self.v("langs").get().strip()]
        if action == "export-po":
            if self.v("langs").get().strip():
                cmd += ["--langs", self.v("langs").get().strip()]
            if self.v("po_dir").get().strip():
                cmd += ["--po-dir-out", self.v("po_dir").get().strip()]
        return cmd, cwd

    # ---------------- guida contestuale ---------------------------------
    NEXT_HINTS = {
        "start": "Inizia dal passo 1: 'Verifica motori'.",
        "test-engines": "Prossimo passo: 2. Tagga il progetto.",
        "tag": "Prossimo passo: 3. Traduci. (Poi pubblica da Mobirise: la GUI non pu\u00f2 farlo.)",
        "translate": "Pubblica ora il sito da Mobirise (Publish), poi premi 5. Costruisci sito. "
                     "(Facoltativo prima: 4. Esporta .po per rivedere le traduzioni a mano.)",
        "export-po": "Correggi i file .po con Poedit, poi premi 4b. Importa .po.",
        "import-po": "Fatto. Pubblica da Mobirise se non l'hai gi\u00e0 fatto, poi 5. Costruisci sito.",
        "build": "Prossimo passo: 6. Anteprima nel browser. A tutto posto? Carica online via FTP.",
        "preview": "Stai vedendo l'anteprima su http://localhost:8000/ - 'Termina processo' la ferma.",
    }

    def set_next_hint(self, action):
        self.lbl_next.config(text=self.NEXT_HINTS.get(action, ""))

    # ---------------- esecuzione ----------------------------------------
    def run_step(self, action):
        if self.proc and self.proc.poll() is None:
            messagebox.showwarning("Mulan", "C'\u00e8 gi\u00e0 un processo in esecuzione: "
                                            "aspetta o premi 'Termina processo'.")
            return
        cmd, cwd = self.build_cmd(action)
        self.log(f"\n$ (in {cwd}) {subprocess.list2cmdline(cmd)}\n")
        if action == "preview":
            self.log("Apri nel browser:  http://localhost:8000/          (inglese)\n"
                     "                   http://localhost:8000/it/     (italiano)\n"
                     "Quando hai finito premi 'Termina processo'.\n\n")
            webbrowser.open("http://localhost:8000/")
        self.btn_stop.config(state="normal")
        try:
            flags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
            self.proc = subprocess.Popen(cmd, cwd=cwd,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         text=True, encoding="utf-8", errors="replace",
                                         bufsize=1, creationflags=flags)
        except Exception as e:
            self.log(f"[ERRORE] {e}\n")
            self.btn_stop.config(state="disabled")
            return
        threading.Thread(target=self.reader, daemon=True).start()
        self.set_next_hint(action)
        self.save_settings()

    def reader(self):
        for line in self.proc.stdout:
            self.out_queue.put(line)
        code = self.proc.wait()
        self.out_queue.put(f"\n[processo terminato con codice {code}]\n")
        self.out_queue.put(None)

    def pump(self):
        try:
            while True:
                item = self.out_queue.get_nowait()
                if item is None:
                    self.btn_stop.config(state="disabled")
                    self.proc = None
                    continue
                self.log(item)
        except queue.Empty:
            pass
        self.root.after(150, self.pump)

    def log(self, text):
        self.txt.config(state="normal")
        self.txt.insert("end", text)
        self.txt.see("end")
        self.txt.config(state="disabled")

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                if os.name == "nt":
                    self.proc.send_signal(signal.CTRL_BREAK_EVENT)
                else:
                    self.proc.terminate()
            except Exception:
                self.proc.kill()

    def open_out(self):
        out_dir = self.v("out").get().strip() or "output-multilingua"
        cwd = self.v("cwd").get().strip() or os.getcwd()
        full = out_dir if os.path.isabs(out_dir) else os.path.join(cwd, out_dir)
        if os.path.isdir(full):
            if os.name == "nt":
                os.startfile(full)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", full])
            else:
                subprocess.Popen(["xdg-open", full])
        else:
            messagebox.showinfo("Mulan", "La cartella risultato non esiste ancora:\n"
                                         "premi prima '5. Costruisci sito'.")

    def show_help(self):
        win = tk.Toplevel(self.root)
        win.title("Aiuto - come si usa")
        win.geometry("760x560")
        txt = tk.Text(win, wrap="word", padx=12, pady=10)
        txt.pack(fill="both", expand=True, side="left")
        sb = ttk.Scrollbar(win, command=txt.yview)
        sb.pack(fill="y", side="right")
        txt.config(yscrollcommand=sb.set)
        txt.insert("1.0", HELP_TEXT)
        txt.config(state="disabled")

    # ---------------- impostazioni persistenti ---------------------------
    def save_settings(self):
        try:
            with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
                json.dump({k: var.get() for k, var in self.vars.items()}, f)
        except Exception:
            pass

    def load_settings(self):
        if not os.path.exists(SETTINGS_FILE):
            return
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                data = json.load(f)
            for k, val in data.items():
                if k in self.vars:
                    self.vars[k].set(val)
        except Exception:
            pass

    def on_close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askokcancel("Mulan", "Un processo \u00e8 in esecuzione. Uscire comunque?"):
                return
            self.stop()
        self.save_settings()
        self.root.destroy()


def main():
    root = tk.Tk()
    try:
        ttk.Style().theme_use("clam")
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        import ea_log
        ea_log.start("mulan_gui")
    except Exception:
        pass
    main()
