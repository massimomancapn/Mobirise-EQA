#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Mulan i18n Processor for Mobirise Projects — VERSIONE DEFINITIVA 10.0

Unifica le versioni 7-9.5 in un unico script con sottocomandi:

  python mulan.py tag              # project.mobirise -> project-mulan.mobirise + inventari
  python mulan.py translate        # -> assets/i18n/<lang>.json + translations.json (+ cache)
  python mulan.py all              # tag + translate
  python mulan.py test-engines     # prova i motori di traduzione configurati

Migliorie rispetto alla 9.5:
  - gli elementi dentro <mbr-parameters> (UI dell'editor) NON vengono piu'
    estratti/tradotti: era la fonte principale di spazzatura in cache
  - le immagini NON vengono piu' mandate ai traduttori (prima il percorso
    veniva "tradotto"): finiscono in i18n-images.json con slot per lingua
  - title/meta description delle pagine incluse nell'inventario
  - failover con 2 tentativi per motore e backoff prima dell'espulsione
  - source_lang automatico (google 'auto', deepl senza source, LLM senza nota)
  - cache salvata in modo atomico (niente file corrotti se il processo muore)
  - chiavi data-i18n gia' presenti PRESERVATE (nessuna ritraduzione a vuoto)
  - chi API via variabili d'ambiente: MULAN_GEMINI_API_KEY, MULAN_DEEPL_API_KEY
"""
import os
import sys
import json
import re
import time
import base64
import hashlib
import argparse
import random
import urllib.request
import urllib.parse
import shutil
from pathlib import Path
from collections import OrderedDict
from typing import Dict, Any, List

try:
    from bs4 import BeautifulSoup, NavigableString
    try:  # nodi 'meta': NON sono testo visibile, non vanno mai taggati
        from bs4.element import Comment, CData, ProcessingInstruction, Declaration, Doctype
        _META_NODES = (Comment, CData, ProcessingInstruction, Declaration, Doctype)
    except ImportError:
        _META_NODES = ()
    try:
        from js_strings import harvest_strings as _js_harvest
    except ImportError:  # esecuzione da altra cwd: prova la dir dello script
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        try:
            from js_strings import harvest_strings as _js_harvest
        except ImportError:
            _js_harvest = None
except ImportError:
    print("Error: BeautifulSoup4 is required. Install it with: pip install beautifulsoup4")
    sys.exit(1)

VERSION = "10.3"

CONFIG = {
    'INPUT_FILE': 'project.mobirise',
    'OUTPUT_FILE': 'project-mulan.mobirise',
    'TRANSLATIONS_FILE': 'en.json',
    'TRANSLATIONS_JSON': 'translations.json',
    'IMAGES_MANIFEST': 'i18n-images.json',
    'REPORT_FILE': 'i18n-report.txt',
    'I18N_DIR': os.path.join('assets', 'i18n'),
    'DEFAULT_LANG': 'en',
    'LANGUAGES': ['it', 'es', 'fr', 'de'],
    'ENABLE_TRANSLATIONS': True,
    'CACHE_FILE': 'mulan_translation_cache.json',
    'CACHE_GLOBAL': True,
    'NO_TRANSLATE_CONFIG_FILE': 'no-translate-config.json',
    'ENGINE_ORDER': ['gemini', 'llama3', 'deepl', 'google', 'mock'],
    'ENGINE_ATTEMPTS': 2,
    'ENGINE_BACKOFF_SECONDS': 2,
    'GEMINI_API_KEY': '',
    'DEEPL_API_KEY': '',
    'OLLAMA_HOST': 'http://localhost:11434',
    'IMAGE_VARIANTS_DIRS': {},
    'IMAGE_EXTS': ['.jpg', '.jpeg', '.png', '.gif', '.svg', '.webp'],
    'LANG_LABELS': {},
    'AUTO_REDIRECT': True,
    'FILE_VARIANTS_DIRS': {},
    'FILE_VARIANT_EXTS': ['.js', '.php', '.css', '.json', '.txt', '.md'],
    # traduzione anche dei testi embedded nel JavaScript (inline e file .js)
    'JS_I18N': True,
    'JS_MAX_STRINGS': 2000,
}


def find_config_file(name):
    """Risolve un file di configurazione: prima la cartella del PROGETTO
    (working directory), poi la cartella tools/ come fallback.
    La configurazione e' del progetto: copia/crea i file nella cartella di
    lavoro (mulan.py init-config) per personalizzare un sito."""
    local = os.path.join(os.getcwd(), name)
    if os.path.exists(local):
        return local
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


def _resolve_global_cache(script_dir):
    """Cache GLOBALE delle traduzioni (una sola, condivisa da tutti i
    progetti: stessa frase = una sola voce, beneficio per ogni sito).

    Se CACHE_GLOBAL e' true e CACHE_FILE non ha un percorso esplicito,
    la cache vive in ~/.mulan/ (fuori da repo e progetti: cosi' il repo
    del tool non si sporca mai e i pull non confliggono piu').

    Migrazione automatica una tantum: se la cache globale manca (o e'
    piu' vecchia) e esiste una copia nella cartella progetto, nel repo
    o in tools/, viene copiata lì: nessuna traduzione accumulata si perde.

    Per una cache PRIVATA di un singolo progetto: nel mulan-config.json
    del progetto imposta "CACHE_GLOBAL": false (cache nella cartella
    progetto) oppure "CACHE_FILE": "percorso/completo/cache.json"."""
    if not CONFIG.get('CACHE_GLOBAL', True):
        return
    cf = CONFIG['CACHE_FILE']
    if os.path.isabs(cf) or os.path.dirname(cf) not in ('', '.'):
        return  # percorso esplicito: rispettato com'e'
    global_dir = os.path.join(os.path.expanduser('~'), '.mulan')
    try:
        os.makedirs(global_dir, exist_ok=True)
    except Exception:
        return
    global_path = os.path.join(global_dir, os.path.basename(cf))
    if os.path.abspath(cf) == os.path.abspath(global_path):
        return
    gp_t = os.path.getmtime(global_path) if os.path.exists(global_path) else 0
    candidates = (
        os.path.join(os.getcwd(), os.path.basename(cf)),      # progetto
        os.path.join(os.path.dirname(script_dir), os.path.basename(cf)),  # root repo
        os.path.join(script_dir, os.path.basename(cf)),       # tools/
    )
    for cand in candidates:
        if os.path.exists(cand) and os.path.getmtime(cand) > gp_t:
            try:
                shutil.copyfile(cand, global_path)
                gp_t = os.path.getmtime(global_path)
                print(f"[Mulan] Cache traduzioni migrata in {global_path}")
                print(f"        (da {cand} - copia piu' recente; l'originale resta al suo posto)")
            except Exception as e:
                print(f"[Warning] migrazione cache verso {global_path} fallita: {e}")
    CONFIG['CACHE_FILE'] = global_path


def load_config(path='mulan-config.json'):
    script_cfg = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
    local_cfg = os.path.join(os.getcwd(), path)
    # progetto prima (cwd), tools/ come fallback
    cfg_path = local_cfg if os.path.exists(local_cfg) \
        else (script_cfg if os.path.exists(script_cfg) else path)
    if cfg_path:
        try:
            with open(cfg_path, 'r', encoding='utf-8') as f:
                user = json.load(f)
            for k, v in user.items():
                if k in CONFIG:
                    CONFIG[k] = v
            print(f"[Mulan] Configurazione caricata da {cfg_path}")
        except Exception as e:
            print(f"[Warning] Impossibile leggere {cfg_path}: {e}")
    else:
        print(f"[Warning] {path} non trovato: uso i valori predefiniti")
    CONFIG['GEMINI_API_KEY'] = os.environ.get('MULAN_GEMINI_API_KEY', CONFIG['GEMINI_API_KEY'])
    CONFIG['DEEPL_API_KEY'] = os.environ.get('MULAN_DEEPL_API_KEY', CONFIG['DEEPL_API_KEY'])
    _resolve_global_cache(os.path.dirname(os.path.abspath(__file__)))


def print_progress_bar(iteration, total, prefix='', suffix='', length=40):
    percent = f"{100 * (iteration / float(total)):.1f}"
    filled = int(length * iteration // total)
    bar = '█' * filled + '░' * (length - filled)
    sys.stdout.write(f'\r{prefix} |{bar}| {percent}% {suffix}')
    sys.stdout.flush()


# --- GESTIONE CACHE (formato invariato: {lang: {testo_sorgente: traduzione}}) ---
class TranslationCache:
    def __init__(self, cache_path: str):
        self.cache_path = cache_path
        self.cache = {}
        self.load()

    def load(self):
        if os.path.exists(self.cache_path):
            try:
                with open(self.cache_path, 'r', encoding='utf-8') as f:
                    self.cache = json.load(f)
                total = sum(len(v) for v in self.cache.values())
                print(f"[Mulan] Cache caricata: {total} traduzioni in {len(self.cache)} lingue")
            except Exception:
                self.cache = {}

    def get(self, text: str, lang: str):
        return self.cache.get(lang, {}).get(text, None)

    def set(self, text: str, lang: str, translation: str):
        self.cache.setdefault(lang, {})[text] = translation

    def save(self):
        tmp = self.cache_path + '.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.cache, f, ensure_ascii=False, indent=4)
            os.replace(tmp, self.cache_path)
            total = sum(len(v) for v in self.cache.values())
            print(f"[Mulan] Cache salvata ({total} traduzioni).")
        except Exception as e:
            print(f"Error saving cache: {e}")


# --- PROTEZIONE TERMINI (no-translate-config.json: {"protected_terms": [...]}) ---
class TranslationProtector:
    def __init__(self, config_path: str):
        self.protected_terms = []
        if os.path.exists(config_path):
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    self.protected_terms = json.load(f).get("protected_terms", [])
                if self.protected_terms:
                    print(f"[Mulan] Termini protetti: {len(self.protected_terms)}")
            except Exception:
                pass

    def protect_html(self, html_content: str) -> str:
        if not html_content or not self.protected_terms:
            return html_content
        soup = BeautifulSoup(html_content, 'html.parser')
        modified = False
        for term in self.protected_terms:
            # separatori flessibili: 'Equal Arts' protegge anche
            # 'Equal-Arts' / 'equal  arts'; maiuscole/minuscole ignorate
            words = [re.escape(w) for w in term.split()]
            pattern = re.compile(r'\b' + r'[\s\-]+'.join(words) + r'\b',
                                 re.IGNORECASE)
            for node in soup.find_all(string=True):
                parent = node.parent
                if parent is None or parent.name in ('script', 'style', 'code'):
                    continue
                if parent.get('translate') == 'no':
                    continue
                if pattern.search(str(node)):
                    wrapped = BeautifulSoup(
                        pattern.sub(f'<span translate="no">{term}</span>', str(node)),
                        'html.parser')
                    node.replace_with(wrapped)
                    modified = True
        return str(soup) if modified else html_content


class KeyGenerator:
    @staticmethod
    def clean_text(text: str) -> str:
        cleaned = re.sub(r'[^\w\s-]', '', text.lower())
        return re.sub(r'[-\s]+', '_', cleaned).strip('_')[:30]

    @classmethod
    def generate(cls, text: str) -> str:
        base = cls.clean_text(text) or "txt"
        suffix = re.sub(r'[^\w]', '',
                        base64.b64encode(hashlib.md5(text.encode('utf-8')).digest()).decode())[:6]
        return f"{base}_{suffix}"


def in_skipped(el) -> bool:
    return any(p.name in ('mbr-parameters', 'script', 'style', 'code') for p in el.parents)


# --- ESTRATTORE A DOPPIO PASSO (inject -> harvest) ---
class EnhancedMobiriseExtractor:
    ATTRS = ['placeholder', 'alt', 'title', 'aria-label']

    def __init__(self, protector: TranslationProtector):
        self.protector = protector
        self.translations_db = OrderedDict()   # key -> source text (da tradurre)
        self.images_db = OrderedDict()         # key -> src (NON da tradurre)

    @staticmethod
    def should_skip_src(text: str) -> bool:
        if not text or not isinstance(text, str) or not text.strip():
            return True
        s = text.strip()
        return s.startswith('data:') or s.startswith('{{')

    @staticmethod
    def should_skip(text: str) -> bool:
        if not text or not isinstance(text, str) or not text.strip():
            return True
        s = text.strip()
        if len(s) < 2:
            return True
        if re.match(r'^\d+([.,]\d+)*$', s):
            return True
        if re.match(r'^#[0-9a-fA-F]{3,8}$', s):
            return True
        if re.match(r'^https?://', s) or s.startswith('data:') or s.startswith('@PROJECT_PATH@'):
            return True
        if s.startswith('{{') or MOUSTACHE.search(s):
            return True
        return False

    def process_html_text(self, html_content: str) -> str:
        if '<' not in html_content or '>' not in html_content:
            if not html_content.strip() or self.should_skip(html_content):
                return html_content
            soup = BeautifulSoup("<span>" + html_content + "</span>", 'html.parser')
            el = soup.span
            if not el.get('data-i18n'):
                el['data-i18n'] = KeyGenerator.generate(html_content.strip())
            return str(soup.span.next)

        html_content = self.protector.protect_html(html_content)
        soup = BeautifulSoup(html_content, 'html.parser')
        modified = False

        for node in soup.find_all(string=True):
            parent = node.parent
            if parent is None or parent.name in ('script', 'style', 'code'):
                continue
            if _META_NODES and isinstance(node, _META_NODES):
                continue  # commenti/doctype: taggarli assegnerebbe data-i18n
                          # a un antenato (es. la <section> del blocco) e al
                          # build la traduzione CANCELLEREBBE tutto il blocco
            if in_skipped(parent) or parent.name == 'mbr-parameters':
                continue
            if parent.get('translate') == 'no':
                continue
            text_val = str(node).strip()
            if self.should_skip(text_val):
                continue
            if not parent.get('data-i18n'):
                parent['data-i18n'] = KeyGenerator.generate(text_val)
                modified = True

        for attr in self.ATTRS:
            for el in soup.find_all(**{attr: True}):
                if in_skipped(el):
                    continue
                val = str(el.get(attr, '')).strip()
                if self.should_skip(val):
                    continue
                if not el.get(f'data-i18n-{attr}') and not el.get('data-i18n'):
                    el[f'data-i18n-{attr}'] = KeyGenerator.generate(val)
                    modified = True

        for img in soup.find_all('img', src=True):
            if in_skipped(img):
                continue
            src_val = img['src'].strip()
            if self.should_skip_src(src_val):
                continue
            if not img.get('data-i18n'):
                key = KeyGenerator.generate(os.path.basename(src_val))
                img['data-i18n'] = key
                img['data-i18n-img'] = key
                modified = True

        return str(soup) if modified else html_content

    def parse_recursive_inject(self, data: Any) -> Any:
        if isinstance(data, dict):
            out = {}
            for k, v in data.items():
                if isinstance(v, str) and (k in ('_customHTML',) or ('<' in v and '>' in v)):
                    out[k] = self.process_html_text(v)
                else:
                    out[k] = self.parse_recursive_inject(v)
            return out
        if isinstance(data, list):
            return [self.parse_recursive_inject(i) for i in data]
        return data

    def parse_recursive_harvest(self, data: Any, page: str = '?', comp: str = '?'):
        if isinstance(data, dict):
            comp = data.get('_name') or data.get('_anchor') or comp
            for k, v in data.items():
                if isinstance(v, str) and (k == '_customHTML' or ('<' in v and '>' in v)):
                    soup = BeautifulSoup(v, 'html.parser')
                    for el in soup.find_all(attrs={"data-i18n": True}):
                        if el.name == 'img':
                            src = el.get('src', '').strip()
                            if src and not self.should_skip_src(src):
                                self.images_db[el['data-i18n']] = src
                            continue
                        if in_skipped(el):
                            continue
                        if el.find(attrs={"data-i18n": True}):
                            continue  # contenitore con discendenti gia' taggati:
                                      # il suo get_text() e' la concatenazione dei
                                      # figli, tradurla al build cancellerebbe la struttura
                        txt = el.get_text().strip()
                        if txt and not self.should_skip(txt):
                            self.translations_db[el['data-i18n']] = txt
                    for attr in self.ATTRS:
                        for el in soup.find_all(attrs={f"data-i18n-{attr}": True}):
                            if in_skipped(el):
                                continue
                            val = str(el.get(attr, '')).strip()
                            if val and not self.should_skip(val):
                                self.translations_db[el[f'data-i18n-{attr}']] = val
                    if _js_harvest and CONFIG.get('JS_I18N', True):
                        for sc in soup.find_all('script'):
                            if sc.get('src'):
                                continue
                            code = sc.string if sc.string is not None else sc.get_text()
                            if not code:
                                continue
                            if len(self.translations_db) >= CONFIG.get('JS_MAX_STRINGS', 2000):
                                break
                            for js_str in _js_harvest(str(code)):
                                if self.should_skip(js_str):
                                    continue
                                key = 'js_' + hashlib.md5(
                                    js_str.encode('utf-8')).hexdigest()[:10]
                                self.translations_db[key] = js_str
                elif k in ('title', 'meta_descr') and isinstance(v, str) and v.strip():
                    key = f"{'pagetitle' if k == 'title' else 'metadescr'}_{page.replace('.html', '')}"
                    self.translations_db[key] = v.strip()
                else:
                    self.parse_recursive_harvest(v, page, comp)
        elif isinstance(data, list):
            for item in data:
                self.parse_recursive_harvest(item, page, comp)

    def execute_double_pass(self, project_data: Dict[str, Any]) -> Dict[str, Any]:
        injected = self.parse_recursive_inject(project_data)
        self.translations_db.clear()
        self.images_db.clear()
        for page_name, page in injected.get('pages', {}).items():
            self.parse_recursive_harvest(page, page_name)
        print(f"[Allineamento] {len(self.translations_db)} stringhe, "
              f"{len(self.images_db)} immagini.")
        return injected


MOUSTACHE = re.compile(r'\{\{.*?\}\}', re.S)


# --- INVENTARIO DI PROGETTO (tutti i file, hash, stringhe JS/PHP) ---
PROJECT_SKIP_DIRS = {'.git', 'node_modules', '__pycache__', '.vibe', '.idea',
                     '.vscode', '.svn'}


def _classify_file(ext):
    if ext in ('.html', '.htm'):
        return 'html'
    if ext in ('.php',):
        return 'php'
    if ext in ('.js', '.mjs'):
        return 'js'
    if ext == '.css':
        return 'css'
    if ext in CONFIG['IMAGE_EXTS']:
        return 'image'
    if ext == '.json':
        return 'json'
    return 'other'


LITERAL_RE = re.compile(r'(["\'])([^"\'\n]{3,200}?)\1')


def _extract_strings(path):
    try:
        text = path.read_text(encoding='utf-8', errors='ignore')
    except Exception:
        return []
    found = []
    for m in LITERAL_RE.finditer(text):
        s = m.group(2).strip()
        if len(s) < 4 or re.search(r'[{}<>$\\]', s):
            continue
        if not re.search(r'\s', s):
            continue
        if not re.search(r'[A-Za-z\u00c0-\u00ff]{2}', s):
            continue
        if s not in found:
            found.append(s)
    return found


DATA_I18N_JSON_RE = re.compile(r'\s*data-i18n(?:-[a-z-]+)?=\\"[^"\\\\]*\\"')


def cmd_untag(args):
    """Rimuove tutti gli attributi data-i18n(-<attr>) e rigenera il file vergine."""
    src = Path(CONFIG['INPUT_FILE'])
    if not src.exists():
        print(f"[Mulan] Errore: {src} non trovato")
        sys.exit(1)
    text = src.read_text(encoding='utf-8')
    cleaned, n = DATA_I18N_JSON_RE.subn('', text)
    out = Path(getattr(args, 'output', '') or 'project-clean.mobirise')
    out.write_text(cleaned, encoding='utf-8')
    json.loads(cleaned)
    print(f"[Mulan] {n} attributi data-i18n rimossi da {src}")
    print(f"[Mulan] File vergine -> {out} (JSON valido)")
    print(f"[Mulan] Verificalo in Mobirise, poi usalo come nuovo INPUT_FILE")


def cmd_project(args):
    root = Path(args.project_root).resolve()
    if not root.exists():
        print(f"[Mulan] Errore: cartella {root} inesistente")
        sys.exit(1)
    out_path = Path(args.project_out)
    prev = {}
    if out_path.exists():
        try:
            prev = {f['path']: f.get('sha1') for f in
                    json.loads(out_path.read_text(encoding='utf-8')).get('files', [])}
        except Exception:
            prev = {}

    files = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in PROJECT_SKIP_DIRS)
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            rel = p.relative_to(root).as_posix()
            ext = p.suffix.lower()
            entry = {"path": rel,
                     "sha1": hashlib.sha1(p.read_bytes()).hexdigest(),
                     "bytes": p.stat().st_size,
                     "type": _classify_file(ext)}
            if entry['type'] in ('js', 'php'):
                strings = _extract_strings(p)
                entry['translatable_strings'] = len(strings)
                if strings:
                    entry['strings_preview'] = strings[:5]
            variants = {}
            if ext in CONFIG['FILE_VARIANT_EXTS']:
                for lang, folder in (CONFIG.get('FILE_VARIANTS_DIRS') or {}).items():
                    cand = Path(folder) / fn
                    if cand.exists():
                        variants[lang] = cand.as_posix()
            if variants:
                entry['variants'] = variants
            files.append(entry)
    files.sort(key=lambda f: f['path'])

    changes = {"added": [], "modified": [], "removed": []}
    if prev:
        new_paths = {f['path']: f['sha1'] for f in files}
        for p, h in new_paths.items():
            if p not in prev:
                changes['added'].append(p)
            elif prev[p] != h:
                changes['modified'].append(p)
        for p in prev:
            if p not in new_paths:
                changes['removed'].append(p)

    data = {"version": 1,
            "comment": ["Inventario completo del progetto (mulan.py project).",
                        "La build usa i campi 'variants' per copiare i file "
                        "JS/PHP/CSS per lingua e riscrivere i riferimenti.",
                        "Rigenerare dopo ogni modifica; il diff e' automatico."],
            "generated": time.strftime("%Y-%m-%d %H:%M:%S"),
            "root": str(root),
            "files": files}
    if prev:
        data['changes'] = changes
    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                        encoding='utf-8')

    counts = {}
    for f in files:
        counts[f['type']] = counts.get(f['type'], 0) + 1
    print(f"[Mulan] Inventario progetto: {len(files)} file -> {out_path}")
    print("  tipi:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    tr = sum(f.get('translatable_strings', 0) for f in files)
    with_variants = sum(1 for f in files if f.get('variants'))
    if tr:
        print(f"  stringhe traducibili in JS/PHP: {tr} (esempi in 'strings_preview')")
    if with_variants:
        print(f"  file con varianti per lingua: {with_variants}")
    if prev:
        print(f"  modificati: {len(changes['modified'])}, "
              f"aggiunti: {len(changes['added'])}, rimossi: {len(changes['removed'])}")


# --- GETTEXT: EXPORT/IMPORT .po (revisione umana prima della build) ---

def _po_escape(s):
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _po_dequote(s):
    s = s.strip()
    if len(s) >= 2 and s.startswith('"') and s.endswith('"'):
        return s[1:-1]
    return s


def _po_unescape(s):
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            out.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\"}.get(nxt, nxt))
            i += 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def write_po(path, entries, lang):
    lines = [f"# Mulan i18n - traduzioni [{lang}]",
             "#, fuzzy",
             'msgid ""',
             'msgstr ""',
             f'"Language: {lang}\\n"',
             '"MIME-Version: 1.0\\n"',
             '"Content-Type: text/plain; charset=UTF-8\\n"',
             '"Content-Transfer-Encoding: 8bit\\n"',
             ""]
    for source, (translation, contexts) in sorted(entries.items()):
        for ctx in contexts:
            lines.append(f"#. {ctx}")
        lines.append(f'msgid "{_po_escape(source)}"')
        lines.append(f'msgstr "{_po_escape(translation or "")}"')
        lines.append("")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines), encoding="utf-8")


def parse_po(path):
    entries = {}
    msgid, msgstr, cur, buf = None, None, None, []

    def flush():
        if msgid is not None and msgstr is not None and msgid != "":
            entries[msgid] = msgstr

    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not line.strip() or line.strip().startswith("#"):
                continue
            if line.startswith("msgid "):
                flush()
                msgid, msgstr, cur = _po_unescape(_po_dequote(line[6:])), None, "id"
                buf = []
            elif line.startswith("msgstr "):
                msgstr, cur = _po_unescape(_po_dequote(line[7:])), "str"
            elif line.strip().startswith('"') and cur:
                cont = _po_unescape(_po_dequote(line.strip()))
                if cur == "id":
                    msgid += cont
                else:
                    msgstr = (msgstr or "") + cont
    flush()
    return entries


def _po_sources(args):
    """Raccoglie (cache, html_sources, json_trs)."""
    entries = {}
    cache = TranslationCache(CONFIG['CACHE_FILE'])
    translations_json = Path(CONFIG['TRANSLATIONS_JSON'])
    html_sources = {}
    json_trs = {}
    if translations_json.exists():
        data = json.loads(translations_json.read_text(encoding='utf-8'))
        for key, v in data.get("strings", {}).items():
            if not (isinstance(v, dict) and v.get("source")):
                continue
            src = v["source"]
            html_sources.setdefault(src, []).append(f"key: {key}")
            for lk, lv in v.items():
                if lk != "source" and isinstance(lv, str) and lv.strip():
                    json_trs.setdefault(src, {})[lk] = lv
    proj = Path(getattr(args, 'project', '') or '')
    if proj.exists():
        inv = json.loads(proj.read_text(encoding='utf-8'))
        proj_root = Path(inv.get("root", "."))
        for f in inv.get("files", []):
            if f.get("type") in ("js", "php"):
                p = proj_root / f["path"]
                for s in _extract_strings(p):
                    html_sources.setdefault(s, []).append(f"src: {f['path']}")
    return cache, html_sources, json_trs


def cmd_export_po(args):
    cache, html_sources, json_trs = _po_sources(args)
    langs = ([l.strip() for l in args.langs.split(",") if l.strip()]
             if args.langs else CONFIG['LANGUAGES'])
    po_dir = Path(args.po_dir)
    for lang in langs:
        entries = {}
        for src, contexts in html_sources.items():
            prefill = cache.get(src, lang)
            if prefill is None:
                prefill = json_trs.get(src, {}).get(lang)
            if prefill is None and lang == CONFIG['DEFAULT_LANG']:
                prefill = src
            entries[src] = (prefill, contexts)
        write_po(po_dir / f"{lang}.po", entries, lang)
        done = sum(1 for _, (t, _) in entries.items() if t)
        print(f"[Mulan] {po_dir / (lang + '.po')}: {len(entries)} voci "
              f"({done} precompilate, {len(entries) - done} da completare)")
    print("[Mulan] Revisiona/invia i .po, poi: mulan.py import-po <file.po>")


def cmd_import_po(args):
    cache = TranslationCache(CONFIG['CACHE_FILE'])
    translations_json = Path(CONFIG['TRANSLATIONS_JSON'])
    data = {"strings": {}}
    if translations_json.exists():
        data = json.loads(translations_json.read_text(encoding='utf-8'))
    i18n_dir = Path(CONFIG['I18N_DIR'])
    applied = 0
    for po_file in args.po_files:
        lang = Path(po_file).stem
        entries = parse_po(po_file)
        by_source = {}
        for key, v in data.get("strings", {}).items():
            if isinstance(v, dict) and v.get("source"):
                by_source.setdefault(v["source"], []).append(key)
        lang_db = {}
        lang_json = i18n_dir / f"{lang}.json"
        if lang_json.exists():
            lang_db = json.loads(lang_json.read_text(encoding='utf-8'))
        for msgid, msgstr in entries.items():
            if not msgstr.strip():
                continue
            cache.set(msgid, lang, msgstr)
            applied += 1
            for key in by_source.get(msgid, []):
                data["strings"][key][lang] = msgstr
                lang_db[key] = msgstr
        lang_json.parent.mkdir(parents=True, exist_ok=True)
        with open(lang_json, "w", encoding='utf-8') as f:
            json.dump(lang_db, f, ensure_ascii=False, indent=2)
        print(f"[Mulan] {po_file}: {len(entries)} voci lette, "
              f"{applied} applicate [{lang}]")
    if translations_json.exists() or applied:
        with open(translations_json, "w", encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    cache.save()
    print(f"[Mulan] Cache aggiornata ({applied} traduzioni). "
          f"Rilancia la build per rigenerare il sito.")


# --- MOTORE UNIVERSALE DI CODA FAILOVER ---
class UniversalFailoverTranslationService:
    def __init__(self, cache: TranslationCache):
        self.cache = cache
        self.available_engines = [e for e in CONFIG['ENGINE_ORDER'] if e]
        self.failures = {}

    def _execute_google(self, text, target_lang, source_lang):
        base_url = "https://translate.googleapis.com/translate_a/single"
        params = {"client": "gtx", "sl": source_lang or "auto", "tl": target_lang,
                  "dt": "t", "q": text}
        url = f"{base_url}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(url)
        req.add_header("User-Agent", random.choice([
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.37",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/17.2 Safari/605.1.15"]))
        with urllib.request.urlopen(req, timeout=8) as response:
            data = json.loads(response.read().decode('utf-8'))
            return "".join(seg[0] for seg in data[0] if seg and seg[0])

    def _execute_deepl(self, text, target_lang, source_lang=None):
        if not CONFIG['DEEPL_API_KEY']:
            raise ValueError("API Key per DeepL mancante.")
        domain = "api-free.deepl.com" if "free" in CONFIG['DEEPL_API_KEY'].lower() else "api.deepl.com"
        url = f"https://{domain}/v2/translate"
        params = {'text': text, 'target_lang': target_lang.upper()}
        if source_lang and source_lang != 'auto':
            params['source_lang'] = source_lang.upper()
        req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode('utf-8'))
        req.add_header("Authorization", f"DeepL-Auth-Key {CONFIG['DEEPL_API_KEY']}")
        with urllib.request.urlopen(req, timeout=8) as response:
            return json.loads(response.read().decode('utf-8'))['translations'][0]['text']

    def _execute_llm_local(self, text, target_lang, model_name, source_lang=None):
        url = f"{CONFIG['OLLAMA_HOST']}/api/generate"
        prompt = (f"Translate this text snippet into '{target_lang}'. Do NOT explain, "
                  f"do NOT reply with anything else than the pure translated text:\n\n{text}")
        payload = json.dumps({"model": model_name, "prompt": prompt, "stream": False,
                              "options": {"temperature": 0.1}}).encode('utf-8')
        req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=20) as response:
            return json.loads(response.read().decode('utf-8'))['response'].strip()

    def _execute_gemini_online(self, text, target_lang, source_lang=None):
        if not CONFIG['GEMINI_API_KEY']:
            raise ValueError("API Key per Google Gemini assente.")
        url = ("https://generativelanguage.googleapis.com/v1beta/models/"
               f"gemini-1.5-flash:generateContent?key={CONFIG['GEMINI_API_KEY']}")
        prompt = (f"You are an expert website translator. Translate the following text into "
                  f"the language code '{target_lang}'. Provide ONLY the final translated string, "
                  f"without any introduction, markdown formatting or notes:\n\n{text}")
        payload = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                              "generationConfig": {"temperature": 0.1}}).encode('utf-8')
        req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=15) as response:
            res = json.loads(response.read().decode('utf-8'))
            return res['candidates'][0]['content']['parts'][0]['text'].strip()

    def _try_engine(self, engine, text, target_lang, source_lang):
        if engine == 'gemini':
            return self._execute_gemini_online(text, target_lang, source_lang)
        if any(x in engine for x in ('llama', 'mistral', 'gemma', 'phi', 'qwen')):
            return self._execute_llm_local(text, target_lang, engine, source_lang)
        if engine == 'deepl':
            return self._execute_deepl(text, target_lang, source_lang)
        if engine == 'google':
            return self._execute_google(text, target_lang, source_lang)
        raise ValueError(f"Motore sconosciuto: {engine}")

    def translate_text(self, text: str, target_lang: str, source_lang: str = None) -> str:
        if not text or not text.strip():
            return text
        cached = self.cache.get(text, target_lang)
        if cached:
            return cached
        if 'mock' in self.available_engines and self.available_engines.index('mock') == 0:
            return text

        while self.available_engines:
            engine = self.available_engines[0]
            if engine == 'mock':
                return text
            attempts = max(1, int(CONFIG.get('ENGINE_ATTEMPTS', 2)))
            for attempt in range(1, attempts + 1):
                try:
                    translated = self._try_engine(engine, text, target_lang, source_lang)
                    if translated and translated.strip():
                        self.cache.set(text, target_lang, translated.strip())
                        return translated.strip()
                    raise ValueError("risposta vuota")
                except Exception as e:
                    if attempt < attempts:
                        time.sleep(CONFIG.get('ENGINE_BACKOFF_SECONDS', 2))
                        continue
                    self.failures[engine] = self.failures.get(engine, 0) + 1
                    print(f"\n  [Failover] Motore '{engine}' fallito ({self.failures[engine]}x): {e}")
                    self.available_engines.pop(0)
                    if self.available_engines:
                        print(f"  [Failover] Subentro: '{self.available_engines[0]}'")
        return text


def harvest_inject_blocks(extractor) -> int:
    """Tagga e raccoglie i file-blocco elencati in inject-config.json.

    I blocchi custom esterni (iniettati a build-time da inject_html.py,
    senza passare dall'editor Mobirise) devono entrare nel DB traduzioni:
    qui viene applicato lo stesso trattamento dei _customHTML del progetto
    (chiavi data-i18n sui testi/attributi/immagini + harvest del JS inline).
    I file vengono modificati SOLO aggiungendo le chiavi mancanti
    (idempotente: i tag gia' presenti sono preservati)."""
    cfg_path = find_config_file('inject-config.json')
    if not os.path.exists(cfg_path):
        return 0
    try:
        with open(cfg_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        print(f"[Mulan][AVVISO] inject-config.json non leggibile: {e}")
        return 0
    entries = data if isinstance(data, list) else data.get('blocks', [])
    if not entries:
        return 0
    base = os.path.dirname(os.path.abspath(cfg_path))
    processed = 0
    for e in entries:
        block_rel = e.get('block')
        page_rel = e.get('page', 'index.html')
        if not block_rel:
            continue
        bp = os.path.join(base, block_rel)
        if not os.path.exists(bp):
            print(f"[Mulan][AVVISO] blocco inject non trovato: {block_rel}")
            continue
        with open(bp, 'r', encoding='utf-8') as f:
            html = f.read()
        tagged = extractor.process_html_text(html)
        if tagged != html:
            with open(bp, 'w', encoding='utf-8') as f:
                f.write(tagged)
        page_stem = os.path.splitext(os.path.basename(page_rel))[0] + '.html'
        extractor.parse_recursive_harvest({'_customHTML': tagged}, page_stem)
        processed += 1
    if processed:
        print(f"[Mulan] Blocchi custom (inject-config.json): {processed} "
              f"taggati e raccolti nell'inventario")
    return processed


# --- SOTTUCOMANDI ---
def cmd_tag():
    if not os.path.exists(CONFIG['INPUT_FILE']):
        print(f"Error: input file '{CONFIG['INPUT_FILE']}' not found.")
        sys.exit(1)
    with open(CONFIG['INPUT_FILE'], 'r', encoding='utf-8') as f:
        project_data = json.load(f)

    extractor = EnhancedMobiriseExtractor(TranslationProtector(find_config_file(CONFIG['NO_TRANSLATE_CONFIG_FILE'])))
    processed = extractor.execute_double_pass(project_data)
    harvest_inject_blocks(extractor)

    with open(CONFIG['OUTPUT_FILE'], 'w', encoding='utf-8') as f:
        json.dump(processed, f, ensure_ascii=False, indent=2)
    print(f"[Mulan] Progetto taggato -> {CONFIG['OUTPUT_FILE']}")

    write_inventories(extractor)
    return extractor


def write_inventories(extractor):
    os.makedirs(CONFIG['I18N_DIR'], exist_ok=True)
    images = []
    for key, src in extractor.images_db.items():
        entry = {"key": key, "src": re.sub(r'^@PROJECT_PATH@/', '', src),
                 "variants": {}, "dest": "assets/images"}
        basename = os.path.basename(entry["src"])
        for lang, folder in CONFIG.get('IMAGE_VARIANTS_DIRS', {}).items():
            candidate = os.path.join(folder, basename)
            if os.path.exists(candidate):
                entry["variants"][lang] = candidate
        images.append(entry)

    manifest = {
        "default_lang": CONFIG['DEFAULT_LANG'],
        "comment": [
            "Fill 'variants' with the source path of the translated image for each language.",
            "i18n_build.py copies each variant into the published site and rewrites the <img src>.",
            "Languages with no variant keep the default image.",
            "IMAGE_VARIANTS_DIRS in mulan-config.json auto-fills variants when files exist."],
        "images": images,
    }
    with open(CONFIG['IMAGES_MANIFEST'], 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(CONFIG['TRANSLATIONS_FILE'] and os.path.join(CONFIG['I18N_DIR'], CONFIG['TRANSLATIONS_FILE']), 'w', encoding='utf-8') as f:
        json.dump(extractor.translations_db, f, ensure_ascii=False, indent=2)
    print(f"[Mulan] Inventario immagini -> {CONFIG['IMAGES_MANIFEST']} "
          f"({sum(1 for i in images if i['variants'])} con varianti)")


def cmd_translate(extractor=None):
    os.makedirs(CONFIG['I18N_DIR'], exist_ok=True)
    if extractor is None:
        with open(CONFIG['OUTPUT_FILE'], 'r', encoding='utf-8') as f:
            data = json.load(f)
        extractor = EnhancedMobiriseExtractor(TranslationProtector(find_config_file(CONFIG['NO_TRANSLATE_CONFIG_FILE'])))
        extractor.execute_double_pass(data)
        harvest_inject_blocks(extractor)

    languages = [l for l in CONFIG['LANGUAGES'] if l != CONFIG['DEFAULT_LANG']]
    print(f"[Mulan] Cache traduzioni: {CONFIG['CACHE_FILE']}")
    cache = TranslationCache(CONFIG['CACHE_FILE'])
    translator = UniversalFailoverTranslationService(cache)
    total = len(extractor.translations_db)
    strings_out = {}
    saved = [CONFIG['DEFAULT_LANG']]

    if CONFIG['ENABLE_TRANSLATIONS'] and languages and total:
        print(f"[Mulan] Motori: {translator.available_engines}")
        for lang in languages:
            print(f"[Mulan] Lingua [{lang}]...")
            lang_path = os.path.join(CONFIG['I18N_DIR'], f"{lang}.json")
            existing = {}
            if os.path.exists(lang_path):
                try:
                    with open(lang_path, 'r', encoding='utf-8') as ef:
                        existing = json.load(ef)
                    print(f"  [Conservativo] {len(existing)} traduzioni esistenti in {lang}.json")
                except Exception:
                    pass
            lang_db = OrderedDict()
            for i, (key, original) in enumerate(extractor.translations_db.items(), 1):
                if key in existing and str(existing[key]).strip():
                    lang_db[key] = existing[key]
                else:
                    lang_db[key] = translator.translate_text(original, lang,
                                                             CONFIG['DEFAULT_LANG'])
                print_progress_bar(i, total, prefix=f'  [{lang}]', suffix=f'{i}/{total}')
            print()
            with open(lang_path, 'w', encoding='utf-8') as f:
                json.dump(lang_db, f, ensure_ascii=False, indent=2)
            print(f"[Mulan] File completato: {lang_path}")
            saved.append(lang)
            for key, original in extractor.translations_db.items():
                strings_out.setdefault(key, {"source": original})[lang] = lang_db[key]
    else:
        print("[Mulan] Traduzione automatica disabilitata o nessuna lingua target.")
        for key, original in extractor.translations_db.items():
            strings_out.setdefault(key, {"source": original})

    with open(CONFIG['TRANSLATIONS_JSON'], 'w', encoding='utf-8') as f:
        json.dump({"default_lang": CONFIG['DEFAULT_LANG'], "languages": saved,
                   "strings": strings_out}, f, ensure_ascii=False, indent=2)
    print(f"[Mulan] translations.json -> {CONFIG['TRANSLATIONS_JSON']} "
          f"(per tools/i18n_build.py)")

    lang_labels = CONFIG.get('LANG_LABELS', {})
    manifest = {"default_language": CONFIG['DEFAULT_LANG'],
                "available_languages": saved,
                "languages": [{"code": l,
                               "label": lang_labels.get(l, l.upper())} for l in saved],
                "options": {"auto_redirect": bool(CONFIG.get('AUTO_REDIRECT', True))},
                "last_updated": time.strftime("%Y-%m-%d %H:%M:%S")}
    with open(os.path.join(CONFIG['I18N_DIR'], 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    cache.save()


def cmd_test_engines():
    cache = TranslationCache(CONFIG['CACHE_FILE'])
    service = UniversalFailoverTranslationService(cache)
    print(f"[Mulan] Test motori: {service.available_engines}")
    for engine in list(service.available_engines):
        if engine == 'mock':
            print(f"  {engine}: OK (mock)")
            continue
        try:
            result = service._try_engine(engine, "Hello, world!", "it", None)
            print(f"  {engine}: OK -> \"{result}\"")
        except Exception as e:
            print(f"  {engine}: FALLITO -> {e}")


def cmd_init_config():
    """Crea la configurazione DEL PROGETTO nella cartella corrente.

    Tutti i file di configurazione si cercano prima nella cartella del
    progetto (working directory) e poi in tools/ come fallback: cosi'
    ogni sito ha le sue lingue, i suoi termini protetti e la sua SEO,
    mentre il tool resta generico."""
    tool_dir = os.path.dirname(os.path.abspath(__file__))
    created, kept = [], []

    cfg = {
        "DEFAULT_LANG": CONFIG['DEFAULT_LANG'],
        "LANGUAGES": CONFIG['LANGUAGES'],
        "LANG_LABELS": CONFIG['LANG_LABELS'] or {
            "en": "English", "it": "Italiano", "es": "Espa\u00f1ol",
            "fr": "Fran\u00e7ais", "de": "Deutsch"},
        "IMAGE_VARIANTS_DIRS": CONFIG['IMAGE_VARIANTS_DIRS'],
        "FILE_VARIANTS_DIRS": CONFIG['FILE_VARIANTS_DIRS'],
        "AUTO_REDIRECT": CONFIG['AUTO_REDIRECT'],
        "CACHE_GLOBAL": CONFIG.get('CACHE_GLOBAL', True),
    }
    local_cfg = os.path.join(os.getcwd(), 'mulan-config.json')
    if os.path.exists(local_cfg):
        kept.append(local_cfg)
    else:
        with open(local_cfg, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        created.append(local_cfg)

    for name in ('no-translate-config.json', 'seo-config.json'):
        dst = os.path.join(os.getcwd(), name)
        src = os.path.join(tool_dir, name)
        if os.path.exists(dst):
            kept.append(dst)
        elif os.path.exists(src):
            shutil.copyfile(src, dst)
            created.append(dst)

    print("\n[Mulan] Configurazione per progetto:")
    for f in created:
        print(f"  creato : {f}")
    for f in kept:
        print(f"  esiste : {f} (non toccato)")
    print("""
Regola di risoluzione: per OGNI file di configurazione viene usato
prima quello nella cartella del progetto, poi tools/ come fallback.

Prossimi passi:
  1. Personalizza mulan-config.json (DEFAULT_LANG, LANGUAGES, ...)
  2. Aggiungi i brand del sito a no-translate-config.json
  3. Regola site_name/locales in seo-config.json
  4. Le chiavi API restano nelle variabili d'ambiente
     (MULAN_GEMINI_API_KEY / MULAN_DEEPL_API_KEY)

Nota: publish-strings.json (testi GDPR/cookie di Mobirise) resta in
tools/: e' curato centralmente e aggiornato col tool. Se un progetto
ne serve uno proprio, crea lì un mulan-config.json per override o un
publish-strings.json nella cartella progetto (ha la precedenza).
""")


def main():
    ap = argparse.ArgumentParser(description=f"Mulan i18n Processor v{VERSION}")
    ap.add_argument('command', choices=['tag', 'translate', 'all', 'test-engines',
                                        'project', 'untag', 'export-po', 'import-po',
                                        'init-config'],
                    nargs='?', default='all')
    ap.add_argument('--engines', type=str, help="ordine motori separato da virgola")
    ap.add_argument('--target-langs', type=str, help="lingue target separate da virgola")
    ap.add_argument('--input', type=str, help="override INPUT_FILE")
    ap.add_argument('--project-root', type=str, default='.',
                    help="(project) cartella da inventariare")
    ap.add_argument('--project-out', type=str, default='mulan-project.json',
                    help="(project) file inventario da scrivere")
    ap.add_argument('--output', type=str, default='project-clean.mobirise',
                    help="(untag) nome del file vergine da scrivere")
    ap.add_argument('--stop-after', choices=['tag', 'translate'],
                    help="(all) interrompe il flusso dopo la fase indicata")
    ap.add_argument('--po-dir', type=str, default='',
                    help="(translate/all) se impostato, esporta anche i .po gettext")
    ap.add_argument('--langs', type=str, default='',
                    help="(export-po) lingue separate da virgola (vuoto = tutte)")
    ap.add_argument('--po-dir-out', type=str, default='po',
                    help="(export-po) cartella di destinazione dei .po")
    ap.add_argument('--project', type=str, default='mulan-project.json',
                    help="(export-po) inventario con le stringhe JS/PHP")
    ap.add_argument('po_files', nargs='*',
                    help="(import-po) file .po da importare")
    args = ap.parse_args()

    load_config()
    if args.engines:
        CONFIG['ENGINE_ORDER'] = [e.strip().lower() for e in args.engines.split(',') if e.strip()]
    if args.target_langs:
        CONFIG['LANGUAGES'] = [l.strip().lower() for l in args.target_langs.split(',') if l.strip()]
    if args.input:
        CONFIG['INPUT_FILE'] = args.input

    if args.command == 'init-config':
        cmd_init_config()
    elif args.command == 'test-engines':
        cmd_test_engines()
    elif args.command == 'project':
        cmd_project(args)
    elif args.command == 'untag':
        cmd_untag(args)
    elif args.command == 'export-po':
        args.po_dir = args.po_dir_out
        cmd_export_po(args)
    elif args.command == 'import-po':
        if not args.po_files:
            print("[Mulan] Errore: specificare almeno un file .po")
            sys.exit(1)
        cmd_import_po(args)
    elif args.command == 'tag':
        cmd_tag()
    elif args.command == 'translate':
        cmd_translate()
        if args.po_dir:
            args.langs = ""
            cmd_export_po(args)
    else:
        ex = cmd_tag()
        if args.stop_after == 'tag':
            print("[Mulan] --stop-after tag: flusso interrotto. "
                  "Riprendi con: mulan.py translate")
            return
        cmd_translate(ex)
        if args.stop_after == 'translate':
            print("[Mulan] --stop-after translate: flusso interrotto prima della "
                  "build. Rivedi le traduzioni e poi lancia i18n_build.py")
        elif args.po_dir:
            args.langs = ""
            cmd_export_po(args)


if __name__ == "__main__":
    try:
        import ea_log
        ea_log.start("mulan")
    except Exception:
        pass
    main()
