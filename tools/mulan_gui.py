#!/usr/bin/env python3
"""Mulan i18n - interfaccia grafica semplice (tkinter, stdlib, zero dipendenze).

Costruisce la riga di comando per mulan.py e i18n_build.py, la mostra in
anteprima live e la esegue mostrando l'output nella finestra.

Avvio (dalla cartella del progetto, dove stanno project.mobirise ecc.):
    python tools/mulan_gui.py
"""

import os
import queue
import signal
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

TOOL_DIR = os.path.dirname(os.path.abspath(__file__))
MULAN = os.path.join(TOOL_DIR, "mulan.py")
BUILDER = os.path.join(TOOL_DIR, "i18n_build.py")

COMMANDS = [
    ("all - flusso completo (tag + translate)", "all"),
    ("all con pausa dopo la traduzione (revisione .po)", "all-stop-translate"),
    ("all con pausa dopo il tag (revisione .po completa)", "all-stop-tag"),
    ("tag - solo taggatura del project.mobirise", "tag"),
    ("translate - solo traduzione con i motori", "translate"),
    ("project - inventario dei file del sito", "project"),
    ("export-po - esporta i .po gettext per la revisione", "export-po"),
    ("import-po - importa i .po revisionati", "import-po"),
    ("build - genera il sito multilingua (i18n_build.py)", "build"),
]


class App:
    def __init__(self, root):
        self.root = root
        root.title("Mulan i18n - Equal Arts")
        root.geometry("860x680")
        self.proc = None
        self.out_queue = queue.Queue()

        pad = {"padx": 6, "pady": 4}
        frm = ttk.Frame(root)
        frm.pack(fill="both", expand=True, padx=10, pady=10)

        row = 0
        ttk.Label(frm, text="Cartella di lavoro (progetto):").grid(row=row, column=0, sticky="w", **pad)
        self.var_cwd = tk.StringVar(value=os.getcwd())
        ttk.Entry(frm, textvariable=self.var_cwd, width=55).grid(row=row, column=1, sticky="we", **pad)
        ttk.Button(frm, text="Sfoglia...", command=self.pick_cwd).grid(row=row, column=2, **pad)

        row += 1
        ttk.Label(frm, text="Comando:").grid(row=row, column=0, sticky="w", **pad)
        self.var_cmd = tk.StringVar(value=COMMANDS[1][0])
        cb = ttk.Combobox(frm, textvariable=self.var_cmd, values=[c[0] for c in COMMANDS],
                          state="readonly", width=55)
        cb.grid(row=row, column=1, columnspan=2, sticky="we", **pad)
        cb.bind("<<ComboboxSelected>>", lambda e: self.refresh())

        def add(row, label, var, width=40, browse=None):
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w", **pad)
            ttk.Entry(frm, textvariable=var, width=width).grid(row=row, column=1, sticky="we", **pad)
            if browse:
                ttk.Button(frm, text="...", width=3,
                           command=lambda: browse(var)).grid(row=row, column=2, **pad)
            return row + 1

        self.var_engines = tk.StringVar()
        row = add(row, "Motori (es. mock,gemini,deepl):", self.var_engines)
        self.var_langs = tk.StringVar()
        row = add(row, "Lingue target (es. it,es,fr):", self.var_langs)
        self.var_stop_after = tk.StringVar(value="")
        ttk.Label(frm, text="Pausa dopo fase (--stop-after):").grid(row=row, column=0, sticky="w", **pad)
        ttk.Combobox(frm, textvariable=self.var_stop_after, values=["", "tag", "translate"],
                     state="readonly", width=12).grid(row=row, column=1, sticky="w", **pad)
        row += 1
        self.var_po_dir = tk.StringVar()
        row = add(row, "Cartella .po (--po-dir, vuoto = niente export):", self.var_po_dir, browse=self.pick_dir)
        self.var_po_dir_out = tk.StringVar(value="po")
        row = add(row, "Cartella .po in export (--po-dir-out):", self.var_po_dir_out, browse=self.pick_dir)
        self.var_project = tk.StringVar(value="mulan-project.json")
        row = add(row, "Inventario (--project):", self.var_project)
        self.var_po_files = tk.StringVar()
        row = add(row, "File .po da importare (separati da spazio):", self.var_po_files, browse=self.pick_po)
        self.var_site = tk.StringVar()
        row = add(row, "Cartella sito pubblicato (--site):", self.var_site, browse=self.pick_dir)
        self.var_out = tk.StringVar()
        row = add(row, "Cartella output build (--out):", self.var_out, browse=self.pick_dir)
        self.var_base_url = tk.StringVar()
        row = add(row, "URL pubblico (--base-url, es. https://equal-arts.eu):", self.var_base_url)
        self.var_variants = tk.StringVar(value="mulan-project.json")
        row = add(row, "Inventario varianti (--variants):", self.var_variants)
        self.var_seo = tk.StringVar(value="tools/seo-config.json")
        row = add(row, "Config SEO (--seo-config):", self.var_seo)
        self.var_no_seo = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Disattiva SEO (--no-seo)",
                        variable=self.var_no_seo).grid(row=row, column=1, sticky="w", **pad)
        row += 1
        self.var_no_shared = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Duplica assets per lingua (--no-shared-assets)",
                        variable=self.var_no_shared).grid(row=row, column=1, sticky="w", **pad)
        row += 1
        self.var_no_select = tk.BooleanVar(value=False)
        ttk.Checkbutton(frm, text="Senza selettore lingua (--no-lang-select)",
                        variable=self.var_no_select).grid(row=row, column=1, sticky="w", **pad)
        row += 1

        frm.columnconfigure(1, weight=1)

        ttk.Label(root, text="Riga di comando:").pack(anchor="w", padx=10)
        self.var_preview = tk.StringVar()
        ttk.Label(root, textvariable=self.var_preview, foreground="#0a58ca",
                  wraplength=820, justify="left").pack(anchor="w", padx=12)

        btns = ttk.Frame(root)
        btns.pack(fill="x", padx=10, pady=6)
        self.btn_run = ttk.Button(btns, text="Esegui", command=self.run)
        self.btn_run.pack(side="left")
        self.btn_stop = ttk.Button(btns, text="Termina", command=self.stop, state="disabled")
        self.btn_stop.pack(side="left", padx=6)

        self.txt = tk.Text(root, height=16, state="disabled", wrap="word")
        self.txt.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        for var in (self.var_cmd, self.var_engines, self.var_langs, self.var_stop_after,
                    self.var_po_dir, self.var_po_dir_out, self.var_project, self.var_po_files,
                    self.var_site, self.var_out, self.var_base_url, self.var_variants,
                    self.var_seo, self.var_no_seo, self.var_no_shared, self.var_no_select):
            var.trace_add("write", lambda *a: self.refresh())

        self.refresh()
        root.after(150, self.pump)
        root.protocol("WM_DELETE_WINDOW", self.on_close)

    def pick_cwd(self):
        d = filedialog.askdirectory(initialdir=self.var_cwd.get() or os.getcwd())
        if d:
            self.var_cwd.set(d)

    def pick_dir(self, var):
        d = filedialog.askdirectory(initialdir=self.var_cwd.get() or os.getcwd())
        if d:
            var.set(d)

    def pick_po(self, var):
        files = filedialog.askopenfilenames(initialdir=self.var_cwd.get() or os.getcwd(),
                                            filetypes=[("Gettext PO", "*.po"), ("Tutti", "*.*")])
        if files:
            var.set(" ".join('"%s"' % f for f in files))

    def build_cmd(self):
        cmd_key = dict(COMMANDS)[self.var_cmd.get()]
        cwd = self.var_cwd.get().strip() or os.getcwd()
        py = sys.executable or "python"
        mulan = os.path.join(cwd, "tools", "mulan.py")
        if not os.path.exists(mulan):
            mulan = MULAN
        builder = os.path.join(cwd, "tools", "i18n_build.py")
        if not os.path.exists(builder):
            builder = BUILDER

        if cmd_key == "build":
            cmd = [py, builder]
            if self.var_site.get().strip():
                cmd += ["--site", self.var_site.get().strip()]
            if self.var_out.get().strip():
                cmd += ["--out", self.var_out.get().strip()]
            if self.var_base_url.get().strip():
                cmd += ["--base-url", self.var_base_url.get().strip()]
            if self.var_variants.get().strip():
                cmd += ["--variants", self.var_variants.get().strip()]
            if self.var_seo.get().strip():
                cmd += ["--seo-config", self.var_seo.get().strip()]
            if self.var_no_seo.get():
                cmd.append("--no-seo")
            if self.var_no_shared.get():
                cmd.append("--no-shared-assets")
            if self.var_no_select.get():
                cmd.append("--no-lang-select")
            return cmd, cwd

        cmd = [py, mulan]
        if cmd_key == "all-stop-translate":
            cmd += ["all", "--stop-after", "translate"]
        elif cmd_key == "all-stop-tag":
            cmd += ["all", "--stop-after", "tag"]
        else:
            cmd.append(cmd_key)

        if cmd_key in ("all", "all-stop-translate", "all-stop-tag", "translate"):
            if self.var_engines.get().strip():
                cmd += ["--engines", self.var_engines.get().strip()]
            if self.var_langs.get().strip():
                cmd += ["--target-langs", self.var_langs.get().strip()]
            if cmd_key in ("all", "all-stop-translate") and self.var_po_dir.get().strip():
                cmd += ["--po-dir", self.var_po_dir.get().strip()]
        if cmd_key == "project":
            if self.var_project.get().strip():
                cmd += ["--project-out", self.var_project.get().strip()]
        if cmd_key == "export-po":
            if self.var_langs.get().strip():
                cmd += ["--langs", self.var_langs.get().strip()]
            if self.var_po_dir_out.get().strip():
                cmd += ["--po-dir-out", self.var_po_dir_out.get().strip()]
            if self.var_project.get().strip():
                cmd += ["--project", self.var_project.get().strip()]
        if cmd_key == "import-po":
            cmd += self.var_po_files.get().split()
        return cmd, cwd

    def refresh(self):
        try:
            cmd, _ = self.build_cmd()
            self.var_preview.set(subprocess.list2cmdline(cmd))
        except Exception as e:
            self.var_preview.set(f"Errore anteprima: {e}")

    def run(self):
        if self.proc and self.proc.poll() is None:
            messagebox.showwarning("Mulan", "Un processo è già in esecuzione.")
            return
        cmd, cwd = self.build_cmd()
        if not os.path.exists(cmd[1]):
            messagebox.showerror("Mulan", f"Script non trovato:\n{cmd[1]}")
            return
        self.log(f"$ (in {cwd}) {subprocess.list2cmdline(cmd)}\n\n")
        self.btn_run.config(state="disabled")
        self.btn_stop.config(state="normal")
        try:
            flags = 0
            if os.name == "nt":
                flags = subprocess.CREATE_NEW_PROCESS_GROUP
            self.proc = subprocess.Popen(cmd, cwd=cwd,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                         text=True, encoding="utf-8", errors="replace",
                                         bufsize=1, creationflags=flags)
        except Exception as e:
            self.log(f"[ERRORE] {e}\n")
            self.btn_run.config(state="normal")
            self.btn_stop.config(state="disabled")
            return
        threading.Thread(target=self.reader, daemon=True).start()

    def reader(self):
        for line in self.proc.stdout:
            self.out_queue.put(line)
        self.out_queue.put(f"\n[processo terminato con codice {self.proc.wait()}]\n")
        self.out_queue.put(None)

    def pump(self):
        try:
            while True:
                item = self.out_queue.get_nowait()
                if item is None:
                    self.btn_run.config(state="normal")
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

    def on_close(self):
        if self.proc and self.proc.poll() is None:
            if not messagebox.askokcancel("Mulan", "Un processo è in esecuzione. Uscire comunque?"):
                return
            self.stop()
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
    main()
