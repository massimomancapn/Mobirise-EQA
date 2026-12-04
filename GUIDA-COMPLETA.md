# Guida completa — Sito Mobirise multilingua statico (pipeline Mulan i18n)

Questa guida copre **tutto** il ciclo di vita: dalla configurazione alla
pubblicazione online, compresa la creazione di un selettore lingua
JavaScript personalizzato. È scritta per essere seguita passo passo.

> **Come funziona in una frase**: il sito resta in Mobirise in una sola
> lingua; dopo la pubblicazione, uno script Python genera le cartelle
> `it/`, `es/`, `fr/`, ... con tutte le pagine tradotte, le immagini
> localizzate e i tag SEO (`hreflang`, `lang`), più un selettore lingua
> nel menù. Nessuna traduzione al volo, nessun contenuto duplicato
> nell'editor.

---

## Indice

1. [Panoramica e flusso di lavoro](#1-panoramica-e-flusso-di-lavoro)
2. [Requisiti e installazione](#2-requisiti-e-installazione)
3. [Struttura dei file: dove sta tutto](#3-struttura-dei-file-dove-sta-tutto)
4. [Procedura passo passo](#4-procedura-passo-passo)
5. [Riferimento comandi](#5-riferimento-comandi)
6. [Riferimento configurazione](#6-riferimento-configurazione)
7. [Immagini localizzate per lingua](#7-immagini-localizzate-per-lingua)
8. [SEO integrata (automatica)](#8-seo-integrata-automatica)
9. [Cache delle traduzioni](#9-cache-delle-traduzioni)
10. [Anatomia delle chiavi data-i18n](#10-anatomia-delle-chiavi-data-i18n)
11. [Creare un JavaScript del selettore alternativo](#11-creare-un-javascript-del-selettore-alternativo)
12. [Verifica post-build](#12-verifica-post-build)
13. [Risoluzione problemi](#13-risoluzione-problemi)
14. [Revisione umana con gettext (.po)](#14-revisione-umana-con-gettext-po)
15. [Interfaccia grafica semplice (mulan_gui.py)](#15-interfaccia-grafica-semplice-mulan_guipy)

---

## 1. Panoramica e flusso di lavoro

```
 project.mobirise (una sola lingua)
        │
        ▼
 [1] python tools/mulan.py tag
        │   → project-mulan.mobirise   (progetto con data-i18n: APRilo in Mobirise)
        │   → assets/i18n/en.json      (inventario testi: chiave → testo sorgente)
        │   → i18n-images.json         (inventario immagini, con slot per lingua)
        ▼
 [2] python tools/mulan.py translate
        │   → assets/i18n/<lingua>.json (traduzioni, per riferimento/JS)
        │   → translations.json         (input della build statica)
        │   → assets/i18n/manifest.json (lingue disponibili: serve al selettore JS)
        │   → mulan_translation_cache.json (cache aggiornata: non si paga 2 volte)
        ▼
 [3] Mobirise → "Publish"  (cartella qualsiasi, es. C:\siti\eqa-pubblicato)
        ▼
 [4] python tools/i18n_build.py --site <cartella-pubblicata> --out <cartella-finale> ...
        │   → <cartella-finale>/index.html        (lingua default + hreflang + selettore)
        │   → <cartella-finale>/it/index.html     (tradotto, immagini localizzate)
        │   → <cartella-finale>/es/index.html ...
        │   → <cartella-finale>/assets/           (condivisa, una sola copia)
        ▼
 [5] Pubblichi il CONTENUTO di <cartella-finale> sul tuo hosting
```

Punti chiave:

- **Mobirise non sa nulla del multilingua**: gestisce solo la lingua di
  partenza. Tutte le altre nascono in post-produzione.
- **Le traduzioni sono in cache** in `mulan_translation_cache.json`
  (formato `{lingua: {testo_sorgente: traduzione}}`): un testo tradotto una
  volta non si paga/traduce mai più.
- **Il selettore lingua** (`assets/js/lang-select.js`) viene copiato e
  collegato automaticamente dalla build in ogni pagina: zero interventi
  manuali su HTML o Mobirise.

---

## 2. Requisiti e installazione

- **Python 3.8+** (`python --version`; su Windows prova anche `py --version`)
- **Mobirise 5.x** installato
- Una sola libreria Python:

```bash
pip install beautifulsoup4
```

- (Opzionale, per la traduzione con Ollama) [Ollama](https://ollama.com)
  in esecuzione locale con un modello tipo `llama3`:
  `ollama pull llama3`

Non serve alcun account online obbligatorio: senza chiavi API il sistema
usa Ollama locale, l'endpoint gratuito Google e il motore `mock` (test).

---

## 3. Struttura dei file: dove sta tutto

Tutti i comandi si eseguono **dalla cartella radice del repo** (quella che
contiene `project.mobirise`). Esempio:

```
Mobirise-EQA/                      ← cartella di lavoro (repo)
├── project.mobirise               ← il tuo progetto Mobirise (LINGUA DI PARTENZA)
├── mulan_translation_cache.json   ← cache traduzioni (non cancellare!)
├── i18n-images.json               ← inventario immagini + varianti per lingua
├── tools/
│   ├── mulan.py                   ← [1]+[2] tag + traduzione
│   ├── mulan-config.json          ← CONFIGURAZIONE (lingue, motori, percorsi)
│   ├── no-translate-config.json   ← termini da non tradurre (brand, partner)
│   ├── i18n_build.py              ← [4] build statica multilingua
│   ├── i18n_scan.py               ← (opzionale) inventario read-only
│   ├── README-i18n.md             ← documentazione sintetica del pacchetto
│   └── web/
│       └── lang-select.js         ← selettore lingua (iniettato dalla build)
├── timeline-images-en/            ← es. immagini in inglese (varianti)
└── GUIDA-COMPLETA.md              ← questa guida
```

File **generati** (non modificarli a mano, tranne dove indicato):

| File | Chi lo genera | A cosa serve |
|---|---|---|
| `project-mulan.mobirise` | `mulan.py tag` | da aprire in Mobirise al posto dell'originale |
| `assets/i18n/en.json` | `mulan.py tag` | inventario testi sorgente |
| `assets/i18n/<lang>.json` | `mulan.py translate` | traduzioni per lingua (riferimento) |
| `assets/i18n/manifest.json` | `mulan.py translate` | lingue disponibili per il selettore JS |
| `translations.json` | `mulan.py translate` | input della build |
| `i18n-images.json` | `mulan.py tag` (+ eventuali tue modifiche a `variants`) | mappa immagini per lingua |
| `i18n-sources.json` | `i18n_scan.py` (opzionale) | matching di fallback per la build |

> **Nota importante**: `project.mobirise` originale resta intatto. Per
> lavorare in Mobirise usa sempre **`project-mulan.mobirise`** (è quello
> con i tag di traduzione). Rinominalo o importalo, e da lì in poi è il tuo
> progetto principale.

---

## 4. Procedura passo passo

> In tutti gli esempi sei nella cartella radice del repo.
> Su Windows sostituisci `python3` con `python` (o `py`).

### Passo 0 — Prepara la cartella di lavoro

1. Clona o scarica il repo e apri un terminale nella sua cartella radice:

   ```bash
   cd percorso/del/repo/Mobirise-EQA
   ```

2. Verifica che ci siano `project.mobirise`, `mulan_translation_cache.json`
   e `tools/mulan-config.json`.

3. Se il tuo progetto Mobirise aggiornato è altrove, copialo qui
   sovrascrivendo `project.mobirise`.

4. Installa la dipendenza:

   ```bash
   pip install beautifulsoup4
   ```

### Passo 1 — Configura lingue e motori

Apri `tools/mulan-config.json` e controlla (riferimento completo al
[paragrafo 6](#6-riferimento-configurazione)):

- `DEFAULT_LANG`: la lingua **di partenza** del sito (quella dentro Mobirise).
  Per Equal Arts il sito pubblicato è EN → `"en"`.
- `LANGUAGES`: le lingue da generare, **senza** la default:
  `["it", "es", "fr", "de"]`.
- `IMAGE_VARIANTS_DIRS`: le cartelle delle immagini tradotte (par. 7).
- `GEMINI_API_KEY` / `DEEPL_API_KEY`: lascia vuote e usa le variabili
  d'ambiente (consigliato):

  ```bash
  # Linux/macOS
  export MULAN_GEMINI_API_KEY="la-tua-chiave"
  export MULAN_DEEPL_API_KEY="la-tua-chiave"
  # Windows (PowerShell)
  setx MULAN_GEMINI_API_KEY "la-tua-chiave"
  setx MULAN_DEEPL_API_KEY "la-tua-chiave"
  ```

Verifica rapida dei motori disponibili:

```bash
python3 tools/mulan.py test-engines
```

Ogni motore risponde `OK` oppure `FALLITO`: senza chiavi è normale che
gemini/deepl falliscano — la coda failover prosegue automaticamente col
successivo.

### Passo 2 — Tagga il progetto

```bash
python3 tools/mulan.py tag
```

Cosa fa:

- legge `project.mobirise` e aggiunge `data-i18n="..."` a ogni testo
  traducibile (preservando le chiavi già presenti);
- ignora tutto ciò che è dentro `<mbr-parameters>` (UI dell'editor);
- **non** manda le immagini al traduttore: le inventa in `i18n-images.json`;
- cattura anche `title`/`meta description` delle pagine.

Output atteso (i numeri variano col progetto):

```
[Mulan] Configurazione caricata da .../tools/mulan-config.json
[Allineamento] 363 stringhe, 13 immagini.
[Mulan] Progetto taggato -> project-mulan.mobirise
[Mulan] Inventario immagini -> i18n-images.json
```

**Fai adesso**: apri `project-mulan.mobirise` in Mobirise e lavora d'ora in
poi su quel progetto (è identico, solo taggato).

### Passo 3 — Traduci

```bash
python3 tools/mulan.py translate
```

- riusa la cache: alla prima esecuzione traduce tutto; nelle successive
  **solo i testi nuovi**;
- per ogni lingua scrive `assets/i18n/<lang>.json` e aggiorna
  `translations.json` + `assets/i18n/manifest.json`;
- coda motori (dal config): `gemini → llama3 (Ollama) → deepl → google →
  mock`, 2 tentativi ciascuno con backoff; se un motore è assente si passa
  al successivo.

Per una prova senza costi e senza rete:

```bash
python3 tools/mulan.py translate --engines mock
```

(`mock` "traduce" lasciando il testo sorgente: serve a provare l'intero
meccanismo. Le lingue restano comunque registrate nel manifest.)

Se vuoi tradurre solo alcune lingue, senza toccare il config:

```bash
python3 tools/mulan.py translate --target-langs it,es
```

Puoi correggere una traduzione a mano in `assets/i18n/<lang>.json`
(oppure in cache, par. 8) e rieseguire `translate`: le tue correzioni non
vengono sovrascritte.

### Passo 4 — Prepara le immagini localizzate (se servono)

Se hai testi dentro le immagini (loghi, grafiche timeline, ...), vedi
[paragrafo 7](#7-immagini-localizzate-per-lingua). Se non ti serve, salta.

### Passo 5 — Pubblica da Mobirise

In Mobirise (con aperto `project-mulan.mobirise`):

1. **Publish** → scegli cartella locale, ad esempio
   `C:\siti\eqa-pubblicato` (o `~/siti/eqa-pubblicato`).
2. Ricorda il percorso: lo passerai alla build.

**Verifica facoltativa ma consigliata** (una tantum): controlla che
Mobirise abbia mantenuto i tag di traduzione nell'HTML pubblicato:

```bash
grep -c "data-i18n" C:/siti/eqa-pubblicato/index.html
```

Se il numero è > 0 è tutto ok. Se è 0, non preoccupare: la build ha un
fallback per testo esatto che copre comunque menu e bottoni.

### Passo 6 — Build statica multilingua

```bash
python3 tools/i18n_build.py \
  --site C:/siti/eqa-pubblicato \
  --out  C:/siti/eqa-finale \
  --translations translations.json \
  --images i18n-images.json \
  --base-url https://equal-arts.eu
```

Adatta i percorsi (`--site` e `--out`) al tuo sistema. Su Linux/macOS:

```bash
python3 tools/i18n_build.py \
  --site ~/siti/eqa-pubblicato \
  --out  ~/siti/eqa-finale \
  --translations translations.json \
  --images i18n-images.json \
  --base-url https://equal-arts.eu
```

La build, **automaticamente**:

- sostituisce i testi per chiave `data-i18n` (e in fallback per testo
  sorgente identico: menu e bottoni coperti comunque);
- traduce `<title>`, meta description e gli attributi `placeholder`,
  `alt`, `title`, `aria-label`;
- sostituisce le immagini con le varianti per lingua (par. 7);
- imposta `lang="..."` su `<html>` di ogni pagina;
- riscrive i link interni (`../assets/...` nelle pagine di lingua);
- inietta i tag `<link rel="alternate" hreflang=...>` in ogni pagina;
- copia `lang-select.js` in `assets/js/` e lo collega con
  `<script defer src="assets/js/lang-select.js"></script>` prima di
  `</body>` di **ogni** pagina;
- copia `assets/i18n/manifest.json` nell'output (il selettore ne ha
  bisogno per sapere quali lingue esistono);
- esegue il pacchetto SEO automatico (hreflang anche nelle pagine di
  lingua, canonical, Open Graph/Twitter localizzati, `sitemap.xml`
  multilingua, `robots.txt`, JSON-LD — [par. 8](#8-seo-integrata-automatica)).

Output atteso:

```
Languages: it, es, fr, de (default: en)
Building it/ ...
  it/index.html: 120 key replacements, 14 fallback replacements, 6 attribute replacements, lang-select injected
...
Language selector bundled: 1x assets/js/lang-select.js
i18n manifest bundled: 1x assets/i18n/manifest.json
Done -> C:/siti/eqa-finale
```

### Passo 7 — Verifica e pubblica online

1. Verifica locale (par. 11) — 5 minuti ben spesi.
2. Carica **il contenuto della cartella `<out>`** (non la cartella stessa)
   sul tuo hosting con FTP/SFTP/rsync come faresti con un qualunque sito
   statico. La struttura finale sarà:

   ```
   /                    ← index.html lingua default
   /it/  /es/  /fr/ ... ← una cartella per lingua
   /assets/             ← condivisa (una sola copia per tutte le lingue)
   ```

---

## 5. Riferimento comandi

Tutti i comandi si eseguono dalla radice del repo.

### `python3 tools/mulan.py <comando> [opzioni]`

| Comando | Cosa fa |
|---|---|
| (nessuno) / `all` | `tag` + `translate` in un colpo solo |
| `tag` | aggiunge `data-i18n` a `project.mobirise` → `project-mulan.mobirise`; genera `assets/i18n/en.json`, `i18n-images.json` |
| `translate` | traduce usando la cache e la coda motori; genera `assets/i18n/<lang>.json`, `translations.json`, `assets/i18n/manifest.json` |
| `test-engines` | prova ogni motore configurato e stampa OK/FALLITO |
| `project` | inventario completo dei file (hash, tipo, stringhe JS/PHP, varianti) → `mulan-project.json` |
| `untag` | rimuove tutti gli attributi `data-i18n` da `project.mobirise` → `project-clean.mobirise` (file vergine) |
| `export-po` | esporta i testi in file `.po` gettext (`<lang>.po`) per la revisione umana |
| `import-po` | importa i `.po` revisionati nella cache, in `translations.json` e in `assets/i18n/<lang>.json` |

Opzioni:

| Opzione | Default | Significato |
|---|---|---|
| `--engines a,b,c` | da config | ordine motori, es. `--engines mock` o `--engines gemini,google` |
| `--target-langs it,es` | da config | traduce solo queste lingue |
| `--input FILE` | `project.mobirise` | altro file progetto |
| `--project-root DIR` | `.` | (`project`) cartella da inventariare |
| `--project-out FILE` | `mulan-project.json` | (`project`) inventario da scrivere |
| `--output FILE` | `project-clean.mobirise` | (`untag`) nome del file vergine da scrivere |
| `--stop-after tag\|translate` | — | (`all`) interrompe il flusso dopo la fase indicata (vedi §14) |
| `--po-dir DIR` | — | (`translate`/`all`) se impostata, alla fine esporta anche i `.po` in quella cartella |
| `--langs it,es` | da config | (`export-po`) lingue da esportare |
| `--po-dir-out DIR` | `po` | (`export-po`) cartella di destinazione dei `.po` |
| `--project FILE` | `mulan-project.json` | (`export-po`) inventario con le stringhe JS/PHP |
| `file.po ...` | — | (`import-po`) uno o più file `.po` da importare |

Motori disponibili: `gemini` (API Google), `llama3` (Ollama locale,
`OLLAMA_HOST` nel config), `deepl` (API DeepL), `google` (endpoint
gratuito translate.googleapis.com), `mock` (nessuna traduzione, per test).

Chiavi API (variabili d'ambiente, consigliate):
`MULAN_GEMINI_API_KEY`, `MULAN_DEEPL_API_KEY`.

### `python3 tools/i18n_build.py --site X --out Y [opzioni]`

| Opzione | Default | Significato |
|---|---|---|
| `--site` | (obbligatoria) | cartella pubblicata da Mobirise |
| `--out` | (obbligatoria) | cartella finale multilingua (viene ricreata da zero) |
| `--translations` | `translations.json` | output di `mulan.py translate` |
| `--images` | `i18n-images.json` | manifest immagini con `variants` |
| `--sources` | `i18n-sources.json` | inventario per il matching di fallback (se assente, si usa solo `data-i18n` + testo sorgente da `--translations`) |
| `--base-url` | vuoto | es. `https://equal-arts.eu`: serve per gli hreflang assoluti |
| `--i18n-dir` | `assets/i18n` | dove trovare `manifest.json` per il selettore |
| `--lang-select-js` | `tools/web/lang-select.js` | JS alternativo del selettore (par. 10) |
| `--no-lang-select` | off | non copiare/iniettare il selettore |
| `--seo-config` | `tools/seo-config.json` | opzioni SEO (canonical, open graph, sitemap, JSON-LD) |
| `--variants` | `mulan-project.json` | varianti per lingua di file custom (JS/PHP/CSS); ignorato se assente |
| `--no-seo` | off | disattiva tutto il SEO extra |
| `--no-shared-assets` | off | duplica `assets/` in ogni cartella lingua (normale sito statico condivide tutto: lasciare off) |

### `python3 tools/i18n_scan.py [project.mobirise] [opzioni]`

Inventario **read-only**, utile per ispezionare senza toccare nulla:

| Opzione | Default | Significato |
|---|---|---|
| `project` | `project.mobirise` | file progetto |
| `--sources-out` | `i18n-sources.json` | inventario testi (formato `{key: {source, attr}}`), usabile con `i18n_build --sources` |
| `--images-out` | `i18n-images.json` | manifest immagini |
| `--report-out` | `i18n-report.txt` | report leggibile |
| `--default-lang` | `it` | lingua di riferimento del report |

---

## 6. Riferimento configurazione

`tools/mulan-config.json` (il file viene cercato prima nella cartella
corrente, poi in `tools/`; i valori mancanti usano i predefiniti interni):

| Chiave | Default | Significato |
|---|---|---|
| `INPUT_FILE` | `project.mobirise` | progetto di partenza |
| `OUTPUT_FILE` | `project-mulan.mobirise` | progetto taggato (da aprire in Mobirise) |
| `DEFAULT_LANG` | `en` | lingua di partenza del sito (quella in Mobirise) |
| `LANGUAGES` | `["it","es","fr","de"]` | lingue da generare (senza la default) |
| `LANG_LABELS` | `{}` | etichette del selettore: `{"it": "Italiano", "en": "English", ...}` |
| `AUTO_REDIRECT` | `true` | redirect alla prima visita verso la lingua del browser |
| `I18N_DIR` | `assets/i18n` | cartella dei file i18n generati |
| `ENABLE_TRANSLATIONS` | `true` | se `false`, `translate` genera solo gli inventari |
| `CACHE_FILE` | `mulan_translation_cache.json` | cache globale |
| `NO_TRANSLATE_CONFIG_FILE` | `no-translate-config.json` | termini protetti |
| `ENGINE_ORDER` | `gemini,llama3,deepl,google,mock` | coda failover |
| `ENGINE_ATTEMPTS` | `2` | tentativi per motore |
| `ENGINE_BACKOFF_SECONDS` | `2` | pausa fra tentativi |
| `OLLAMA_HOST` | `http://localhost:11434` | endpoint Ollama |
| `GEMINI_API_KEY` / `DEEPL_API_KEY` | vuote | oppure env `MULAN_GEMINI_API_KEY` / `MULAN_DEEPL_API_KEY` |
| `IMAGE_VARIANTS_DIRS` | `{}` | cartelle delle immagini per lingua (par. 7) |
| `FILE_VARIANTS_DIRS` | `{}` | cartelle delle varianti di file custom JS/PHP/CSS per lingua (par. 7) |
| `FILE_VARIANT_EXTS` | `.js,.php,.css,.json,.txt,.md` | estensioni candidate alle varianti di file |

`tools/no-translate-config.json`: termini mai tradotti, es.
`"Equal Arts"`, `"Erasmus+"`, nomi dei partner. Un termine presente qui non
viene mai toccato dai motori.

---

## 7. Immagini localizzate per lingua

Serve quando un'immagine contiene testo (loghi con claim, grafiche con
etichette, screenshot).

### Come funziona

1. `mulan.py tag` mette in `i18n-images.json` ogni immagine del progetto:

   ```json
   {
     "images": [
       {
         "key": "img_...",
         "src": "assets/images/eqarts-timeline-01-kickoff-1128x633.png",
         "variants": {},
         "dest": "assets/images"
       }
     ]
   }
   ```

2. Per ogni lingua serve un file con lo **stesso nome** dell'originale.
   Due modi per dirglielo:

   **Automatico** — in `tools/mulan-config.json`:

   ```json
   "IMAGE_VARIANTS_DIRS": {
     "en": "timeline-images-en",
     "it": "timeline-images-it"
   }
   ```

   poi rilanci `mulan.py tag`: ogni `variants` si riempie da solo se il
   file esiste in quella cartella.

   **Manuale** — compila direttamente `variants` in `i18n-images.json`:

   ```json
   "variants": { "en": "timeline-images-en/eqarts-timeline-01-kickoff-1128x633.png" }
   ```

3. Rilancia `mulan.py translate` (rigenera `translations.json`) e poi la
   build: per ogni pagina di lingua, la variante viene **copiata** accanto
   all'originale come `<nome>-<lingua>.<estensione>` e il tag `<img src>`
   riscritto. Le lingue senza variante mostrano l'immagine di default.

### Convenzione per i nomi

Usa il formato Mobirise `<nome>-<larghezza>x<altezza>.<ext>`, es.:

```
eqarts-timeline-01-kickoff-1128x633.png     ← default (nella cartella del progetto)
timeline-images-en/eqarts-timeline-01-kickoff-1128x633.png  ← variante EN
```

### Il file di progetto: `mulan.py project` (PHP/JS/CSS custom)

Se il sito contiene **codice tuo** (JavaScript, PHP, CSS con testi dentro),
il file di progetto elenca TUTTI i file e ne tiene traccia:

```bash
python3 tools/mulan.py project --project-root C:\siti\eqa-pubblicato --project-out mulan-project.json
```

Genera `mulan-project.json`: ogni file con hash SHA1 (rileva le modifiche,
con diff automatico modificati/aggiunti/rimossi ad ogni riesecuzione), tipo,
numero di **stringhe traducibili trovate in JS/PHP** (con esempi in
`strings_preview`) e, se configurato, le varianti per lingua:

```json
{
  "files": [
    { "path": "assets/js/custom.js", "type": "js", "sha1": "...",
      "translatable_strings": 2,
      "strings_preview": ["Welcome back to your dashboard", "..."],
      "variants": { "it": "custom-it/custom.js" } }
  ]
}
```

Le varianti si compilano in due modi:

- **automatico**: in `tools/mulan-config.json` aggiungi le cartelle dove
  tieni le versioni tradotte (stesso nome di file):

  ```json
  "FILE_VARIANTS_DIRS": { "it": "custom-it", "es": "custom-es" }
  ```

- **manuale**: compila `variants` direttamente in `mulan-project.json`.

Poi passa il file alla build:

```bash
python3 tools/i18n_build.py --site ... --out ... --variants mulan-project.json ...
```

La build copia ogni variante nell'output come `<nome>-<lingua>.<ext>` e
riscrive i riferimenti (`<script src>`, `<a href>`, ...) nelle pagine di
lingua: `/it/` usa `custom-it.js` (tradotto), la default usa `custom.js`.

> **Nota onesta**: l'inventario *trova* le stringhe e tiene il conto; la
> *traduzione automatica* del contenuto di JS/PHP (riscrittura dei literal)
> è il passo successivo — oggi prepari le varianti tradotte a mano o col tuo
> flusso, il file di progetto fa da inventario e la build fa il resto.

---

## 8. SEO integrata (automatica)

A patto di aver passato `--base-url`, la build esegue **da sola** un
pacchetto SEO trasparente su **ogni pagina** (default e per lingua). Tutte
le opzioni vivono in `tools/seo-config.json`:

| Funzione | Cosa fa | Opzione |
|---|---|---|
| **hreflang** | `<link rel="alternate" hreflang=...>` per ogni lingua + `x-default` in ogni pagina (default **e** di lingua) | sempre attivo |
| **canonical** | `<link rel="canonical">` auto-referenzialto per ogni pagina (`/it/` punta a `/it/`, non alla default) | `canonical` |
| **Open Graph** | `og:title`, `og:description` (localizzati con le traduzioni di `pagetitle_`/`metadescr_`), `og:url`, `og:locale` (`it_IT`, `en_US`, ...), `og:site_name`, `og:image` | `open_graph` |
| **Twitter Card** | `twitter:card`, `twitter:title`, `twitter:description`, `twitter:image` | `twitter_card` |
| **sitemap.xml** | sitemap multilingua con `<xhtml:link>` alternates per ogni pagina | `sitemap` |
| **robots.txt** | `Allow: /` + riferimento alla sitemap | `robots_txt` |
| **JSON-LD** | dati strutturati schema.org iniettati in ogni pagina | `jsonld` |

Esempio di `tools/seo-config.json`:

```json
{
  "canonical": true,
  "open_graph": true,
  "twitter_card": true,
  "sitemap": true,
  "robots_txt": true,
  "site_name": "Equal Arts",
  "og_image": "assets/images/og-default.png",
  "og_image_overrides": { "it": "assets/images/og-it.png" },
  "locales": { "en": "en_US", "it": "it_IT", "es": "es_ES" },
  "jsonld": [
    { "@context": "https://schema.org", "@type": "Organization",
      "name": "Equal Arts", "url": "https://equal-arts.eu",
      "logo": "https://equal-arts.eu/assets/images/logo.png" }
  ]
}
```

Note:

- `og:image` e i `jsonld` vanno in **URL assoluti**: i percorsi relativi
  vengono comunque prefissati con `--base-url`;
- `og:title`/`og:description` usano le traduzioni `pagetitle_*` e
  `metadescr_*` della lingua: la condivisione social è localizzata gratis;
- senza `--base-url` i blocchi che richiedono URL assoluti si disattivano
  da soli (con avviso in console) e restano solo hreflang e traduzioni;
- per disattivare tutto: `--no-seo`; per usare un config diverso:
  `--seo-config percorso/file.json`.

---

## 9. Cache delle traduzioni

`mulan_translation_cache.json`:

```json
{
  "it": { "Activities": "Attività", "...": "..." },
  "es": { "Activities": "Actividades", "...": "..." }
}
```

- la chiave è il **testo sorgente** (non la chiave i18n): quindi lo stesso
  testo riusato in 10 punti si traduce una volta sola;
- `translate` la legge prima di chiamare qualunque motore e la aggiorna in
  modo atomico (mai cache corrotte a metà scrittura);
- **correggere una traduzione**: modifica la voce in cache **e** in
  `assets/i18n/<lang>.json`, poi rilancia la build (il build legge da
  `translations.json`, quindi ricrea con `mulan.py translate`);
- **reset parziale**: cancella da cache solo le voci sbagliate e rilancia
  `translate` (le voci mancanti vengono ritradotte);
- **reset totale**: rinomina il file (non cancellarlo: è il tuo asset più
  prezioso dopo il progetto).

---

## 10. Anatomia delle chiavi data-i18n

Le chiavi sono **identificatori stabili** generati dal contenuto: se non
cambi il testo o il percorso di un'immagine, la chiave non cambia.

```
img_eqarts-timeline-01-kickoff-L995_8cf04a_BsFHpMqcXGj
│   └──────────┬──────────────┘     │     │      └─ CID del blocco Mobirise
│              │                    │     └─ hash (base64 md5, 6 char)
│              │                    └─ posizione nel file (stabilità)
│              └─ slug: nome file / testo normalizzato
└─ tipo: img_ (immagine), testo nudo = testo, form_... = attributi
```

- sugli **attributi** il tag è `data-i18n-placeholder`, `data-i18n-alt`,
  `data-i18n-title`, `data-i18n-aria-label` (applicati dalla build);
- le chiavi **non** sono salvate nel cache (il cache usa i testi sorgente);
- se rinomini un'immagine o cambi un testo in Mobirise, la chiave cambia:
  rilancia `mulan.py tag` + `translate`.

---

## 11. Creare un JavaScript del selettore alternativo

La build inietta in ogni pagina questo tag (con `../` nelle pagine di
lingua, gestito automaticamente):

```html
<script defer src="assets/js/lang-select.js"></script>
```

Il tuo JS (se sostituisci quello standard) deve rispettare **tre
contratti**:

1. **Manifest**: leggere `assets/i18n/manifest.json` (dalla pagina di
   default) oppure `../assets/i18n/manifest.json` (dalle pagine di lingua):

   ```json
   {
     "default_language": "en",
     "available_languages": ["en", "it", "es"],
     "languages": [ { "code": "en", "label": "English" },
                    { "code": "it", "label": "Italiano" } ],
     "options": { "auto_redirect": true }
   }
   ```

   (se `languages` manca, usa `available_languages` con etichette =
   codice maiuscolo)

2. **Struttura cartelle**: pagina di default nella root, una sottocartella
   per lingua, **stesso nome di file** in tutte (`/index.html`,
   `/it/index.html`, ...). Il link alla lingua X è quindi:
   - da pagina default: `X/<pagina-corrente>.html`
   - da pagina di lingua: `../X/<pagina-corrente>.html` (o `../` per la
     default)

3. **Comportamento**: marcare la lingua corrente, ricordare la scelta
   esplicita (`localStorage`) e, se vuoi supportare il redirect, onorare
   `options.auto_redirect` reindirizzando **una sola volta per sessione**
   e solo se l'utente non ha già scelto.

### Template pronto da copiare

Copia questo in un file, es. `tools/web/my-lang-select.js`, modificalo e
usa `--lang-select-js tools/web/my-lang-select.js` nella build:

```javascript
/*!
 * my-lang-select.js — template selettore lingua (Mulan static i18n)
 * Copia, modifica e passa alla build con: --lang-select-js <percorso>
 */
(function () {
  "use strict";

  var CHOICE_KEY = "my-lang-choice";       // localStorage: scelta esplicita
  var REDIRECT_KEY = "my-lang-redirected"; // sessionStorage: redirect già fatto

  // ---- utilità -----------------------------------------------------------

  function loadManifest() {
    // due tentativi: pagina di default (root) e pagine di lingua (sottocartella)
    var urls = ["assets/i18n/manifest.json", "../assets/i18n/manifest.json"];
    return urls.reduce(function (chain, url) {
      return chain.then(function (found) {
        if (found) return found;
        return fetch(url)
          .then(function (r) { return r.ok ? r.json() : null; })
          .catch(function () { return null; });
      });
    }, Promise.resolve(null)).then(function (m) {
      if (!m) throw new Error("manifest.json non trovato");
      return m;
    });
  }

  function availableCodes(manifest) {
    if (manifest.languages && manifest.languages.length) return manifest.languages;
    return (manifest.available_languages || []).map(function (c) {
      return { code: c, label: c.toUpperCase() };
    });
  }

  function currentPage() {
    var name = window.location.pathname.split("/").pop();
    return (name && /\.html?$/i.test(name)) ? name : "index.html";
  }

  function currentLang(manifest, codes) {
    // 1) <html lang="..."> (la build lo imposta sempre)
    var htmlLang = (document.documentElement.getAttribute("lang") || "")
      .toLowerCase().slice(0, 2);
    if (codes.some(function (l) { return l.code === htmlLang; })) return htmlLang;
    // 2) primo segmento di percorso corrispondente a una lingua
    var seg = window.location.pathname.split("/");
    for (var i = 0; i < seg.length; i++) {
      var s = (seg[i] || "").toLowerCase();
      if (/^[a-z]{2}$/.test(s) &&
          codes.some(function (l) { return l.code === s; })) return s;
    }
    return manifest.default_language || "en";
  }

  // >>> PERSONALIZZA QUI: come costruire il collegamento a una lingua
  function targetHref(current, code, manifest) {
    var page = currentPage();
    var fromDefault = current === manifest.default_language;
    if (fromDefault) {
      return code === manifest.default_language ? page : code + "/" + page;
    }
    return code === manifest.default_language ? "../" + page
                                              : "../" + code + "/" + page;
  }

  // >>> PERSONALIZZA QUI: dove e come mostrare il selettore
  function buildMenu(manifest, codes, current) {
    var navList =
      document.querySelector("ul.navbar-nav.nav-dropdown") ||  // Mobirise
      document.querySelector("nav ul") ||                      // HTML generico
      document.querySelector("header ul");
    if (!navList) return;

    var li = document.createElement("li");
    li.className = "nav-item";

    codes.forEach(function (l, idx) {
      if (idx > 0) li.appendChild(document.createTextNode(" | "));
      var a = document.createElement("a");
      a.href = targetHref(current, l.code, manifest);
      a.textContent = (l.code === current ? "✔ " : "") + l.label;
      if (l.code === current) a.setAttribute("aria-current", "true");
      a.addEventListener("click", function () {
        try { localStorage.setItem(CHOICE_KEY, l.code); } catch (e) {}
      });
      li.appendChild(a);
    });
    navList.appendChild(li);
  }

  // >>> PERSONALIZZA QUI: politica di redirect alla prima visita
  function maybeRedirect(manifest, codes, current) {
    if (manifest.options && manifest.options.auto_redirect === false) return;
    var wanted = null;
    try { wanted = localStorage.getItem(CHOICE_KEY); } catch (e) {}
    if (wanted) return;                       // l'utente ha già scelto
    try {
      if (sessionStorage.getItem(REDIRECT_KEY)) return;  // già fatto oggi
    } catch (e) {}
    if (current !== manifest.default_language) return;  // solo dalla default

    var browserLang = (navigator.language || "").toLowerCase().slice(0, 2);
    if (!browserLang || browserLang === manifest.default_language) return;
    if (!codes.some(function (l) { return l.code === browserLang; })) return;

    try { sessionStorage.setItem(REDIRECT_KEY, "1"); } catch (e) {}
    window.location.replace(targetHref(current, browserLang, manifest));
  }

  // ---- avvio -------------------------------------------------------------

  function init(manifest) {
    var codes = availableCodes(manifest);
    if (!codes.length) return;
    var current = currentLang(manifest, codes);
    buildMenu(manifest, codes, current);
    maybeRedirect(manifest, codes, current);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", function () {
      loadManifest().then(init)
        .catch(function (e) { console.warn("[my-lang-select]", e.message); });
    });
  } else {
    loadManifest().then(init)
      .catch(function (e) { console.warn("[my-lang-select]", e.message); });
  }
})();
```

Per usarlo:

```bash
python3 tools/i18n_build.py --site ... --out ... \
  --lang-select-js tools/web/my-lang-select.js
```

Il file viene copiato in `assets/js/lang-select.js` (nome standard) e
iniettato con il tag standard: nessun'altra differenza nel sito.

Riferimento: l'implementazione completa di riferimento è
`tools/web/lang-select.js` (dropdown Bootstrap per Mobirise + fallback
inline per HTML generico).

---

## 12. Verifica post-build

Dopo la build, controlla (da cartella `<out>`):

```bash
# 1. le cartelle per lingua esistono
ls it es fr de

# 2. i tag hreflang sono presenti in ogni pagina (anche di lingua)
grep -c 'hreflang' index.html it/index.html

# 2b. canonical e open graph sono presenti
grep -c 'rel="canonical"' index.html it/index.html
grep -c 'property="og:title"' it/index.html

# 2c. sitemap e robots sono stati generati
grep -c 'xhtml:link' sitemap.xml
cat robots.txt

# 3. la lingua è impostata su <html>
grep -o '<html lang="[^"]*"' it/index.html      # atteso: <html lang="it">

# 4. il selettore è collegato e presente
grep -c 'lang-select.js' index.html it/index.html
ls assets/js/lang-select.js assets/i18n/manifest.json

# 5. una traduzione a campione è davvero nella pagina
grep -o 'Attività' it/index.html | head -1
```

Prova nel browser (importante, simulando il visitatore):

1. apri `file:///.../index.html` o meglio servilo:
   `python3 -m http.server -d <out> 8000` → `http://localhost:8000`;
2. in una finestra **anonima** il redirect ti porta alla lingua del browser
   (se disponibile) una sola volta;
3. il selettore nel menu mostra ✔ sulla lingua corrente e linka le altre;
4. torna alla lingua scelta con il selettore: nei visit successivi il
   redirect **non** deve più scattare (scelta ricordata).

### 12b. Verifica automatica dei blocchi tradotti (i18n_check.py)

`tools/i18n_check.py` confronta la pagina pubblicata (originale) con la
pagina tradotta e classifica ogni blocco di testo:

- **tradotti/applicati**: il testo è stato sostituito con la traduzione;
- **saltati (bug)**: la traduzione c'era nel database ma non è stata
  applicata → è un bug della pipeline, segnalamelo;
- **senza traduzione**: il testo non è nel database (testi nuovi,
  non taggati, marchi/nomi propri o rumore) → resta in lingua originale.

```bash
# dalla cartella di lavoro
python C:\...\Mobirise-EQA\tools\i18n_check.py output\index.html output-multilingua\it\index.html --lang it
python C:\...\Mobirise-EQA\tools\i18n_check.py output\page1.html output-multilingua\it\page1.html --lang it
```

Con `--translations translations.json` (facoltativo) distingue meglio i
testi già noti. Se `saltati (bug)` è maggiore di 0 c'è un problema nella
build; se `senza traduzione` contiene testi reali, ri-esegui
tag → translate (il DB va aggiornato) o correggili con i .po gettext.

### 12c. Verifica dei riferimenti agli asset (asset_check.py)

`tools/asset_check.py <pagina>` controlla che **tutti** gli asset
referenziati da una pagina esistano davvero sul disco (CSS, JS,
immagini, font, PDF: attributi `src`, `href`, `data-src`, `data-href`,
`srcset`, `url(...)` negli stili). La web root la individua da solo.

```bash
python C:\...\Mobirise-EQA\tools\asset_check.py output-multilingua\it\index.html
python C:\...\Mobirise-EQA\tools\asset_check.py output\index.html   # confronto con l'originale
```

- **"Tutti gli asset referenziati esistono"** → pagina autosufficiente;
- **"N ROTTI" con elenco** → quei file mancano: o Mobirise non li ha
  pubblicati (tipico dei PDF linkati a mano: copiali in
  `output\assets\files\` e rifai la build), o c'è un problema di
  relink;
- se su `output\index.html` (originale) ci sono già rotti, il problema
  nasce nel publish di Mobirise, non nella build.

Nota: Mobirise pubblica molti riferimenti come `data-src`/`data-href`
(caricamento differito): la build li riscrive tutti verso `../assets/`
nelle pagine di lingua. **Non copiare più `assets` nelle cartelle di
lingua**: la cartella condivisa `output-multilingua\assets` basta.

---

## 13. Risoluzione problemi

| Sintomo | Causa probabile | Rimedio |
|---|---|---|
| `Configurazione caricata da ...` non compare | config non trovato | verifica `tools/mulan-config.json`; il programma lo cerca anche lì |
| Il selettore non appare | manca `assets/i18n/manifest.json` nell'output | rilancia `mulan.py translate`, poi la build (il messaggio `! manifest not found` lo dice) |
| Il selettore appare ma i link vanno in 404 | pagine con nomi diversi per lingua | mantieni lo **stesso nome di file** in ogni cartella lingua |
| Testi non tradotti ma altre sì | quel testo non era taggato (aggiunto dopo) | rilancia `mulan.py tag` + `translate` + build |
| Traduzione sbagliata ripetuta | voce vecchia in cache | correggi cache + `assets/i18n/<lang>.json`, rilancia `translate` |
| Tutte le immagini EN al posto di IT | `variants` vuoto per quella immagine | par. 7: cartella `IMAGE_VARIANTS_DIRS` con lo stesso nome file |
| `pip install` fallisce su Windows | più Python installati | usa `py -m pip install beautifulsoup4` e `py tools\mulan.py ...` |
| Ho perso il project.mobirise senza tag | il file attuale contiene `data-i18n` | `py tools\mulan.py untag` → `project-clean.mobirise` vergine; verificalo in Mobirise, poi rinominalo |
| Ollama non risponde | servizio non avviato | `ollama serve` + `ollama pull llama3`; il failover passa comunque al motore dopo |
| Bottoni/menu non tradotti | Mobirise ha spogliato gli attributi | è previsto: il fallback per testo esatto li copre; se anche il testo differisce, rigenera `i18n-sources.json` con `i18n_scan.py` e passa `--sources` |

---

## 14. Revisione umana con gettext (.po)

La traduzione automatica va bene per una prima stesura, ma per i testi
importanti (e per le stringhe PHP/JavaScript scritte a mano) conviene una
revisione umana. Mulan esporta e importa **file `.po` gettext standard**,
apribili con [Poedit](https://poedit.net), [Lokalize](https://apps.kde.org/lokalize/),
VS Code (estensione gettext) o qualsiasi editor di testo.

I `.po` coprono **tutto**: le stringhe HTML/Mobirise (da `translations.json`)
e i letterali trovati nei file JS/PHP (dall'inventario `mulan-project.json`).

### 14.1 Flusso con pausa e ripresa

```bash
# 1) tagga e traduci, poi fermati PRIMA della build ed esporta i .po
python3 tools/mulan.py all --stop-after translate --po-dir po

# → il flusso si interrompe qui: nella cartella po/ trovi it.po, es.po, ...
# → apri i file con Poedit (o a mano), correggi le traduzioni e salva

# 2) reimporta le correzioni
python3 tools/mulan.py import-po po/it.po po/es.po

# 3) riprendi: pubblica da Mobirise e lancia la build
python3 tools/i18n_build.py --site <pubblicato> --out <finale> ... 
```

Varianti di pausa:

- `--stop-after tag`: si ferma subito dopo la taggatura (nessun costo di
  traduzione): utile quando vuoi esportare i `.po` **prima** di spendere API.
  Poi riprendi con `python3 tools/mulan.py translate`.
- `--stop-after translate`: si ferma dopo la traduzione (comportamento
  predefinito del flusso guidato sopra).
- `--po-dir po` (con `translate` o `all`): alla fine della traduzione esporta
  anche i `.po` nella cartella indicata.

### 14.2 Comandi export/import in dettaglio

```bash
# esporta solo l'italiano, includendo le stringhe JS/PHP dell'inventario
python3 tools/mulan.py export-po --langs it --po-dir-out po --project mulan-project.json

# esporta tutte le lingue configurate
python3 tools/mulan.py export-po --po-dir-out po

# importa una o più correzioni
python3 tools/mulan.py import-po po/it.po
python3 tools/mulan.py import-po po/it.po po/es.po po/fr.po
```

Cosa succede all'import, per ogni `msgstr` non vuoto:

1. la traduzione entra nella **cache** (`mulan_translation_cache.json`), così
   le prossime traduzioni non la rifanno;
2. se il testo corrisponde a una chiave in `translations.json`, aggiorna
   `translations.json` e `assets/i18n/<lang>.json`;
3. le stringhe JS/PHP corrette restano in cache e verranno usate dalla futura
   generazione automatica delle varianti (par. 7).

### 14.3 Formato dei file

Ogni voce ha il testo sorgente (`msgid`) e la traduzione (`msgstr`), con un
commento che dice da dove viene:

```po
#. key: titolo_hero          <- stringa taggata nel project.mobirise
msgid "Welcome to Equal Arts"
msgstr "Benvenuti in Equal Arts"

#. src: assets/js/custom.js  <- letterale trovato in un file JS/PHP custom
msgid "Please save your changes before leaving"
msgstr ""
```

- `msgstr ""` vuoto = da tradurre/verificare. All'import i vuoti vengono
  **saltati** (nessuna sovrascrittura accidentale).
- Il file è già precompilato: cache + `translations.json` + (per la lingua
  predefinita) il testo sorgente stesso.
- Il formato è gettext standard: puoi farlo revisionare a un traduttore
  professionista che userà i suoi strumenti abituali.

---

## 15. Interfaccia grafica semplice (mulan_gui.py)

Se non vuoi ricordarti le opzioni da riga di comando:

```bash
python3 tools/mulan_gui.py
```

Si apre una finestra (tkinter, inclusa in Python, **zero dipendenze**) che:

1. sceglie la **cartella di lavoro** (il progetto) e il **comando**
   (flusso completo, pausa per revisione, solo tag/translate, inventario,
   export/import `.po`, build);
2. compila i campi che servono (motori, lingue, cartella `.po`, sito/output,
   URL pubblico, SEO, varianti);
3. mostra in **anteprima live** la riga di comando esatta che verrà eseguita
   (utile anche per imparare la sintassi);
4. il pulsante **Esegui** lancia il comando e ne mostra l'output in tempo
   reale nella parte bassa della finestra; **Termina** interrompe il processo.

La GUI non sostituisce nulla: costruisce ed esegue esattamente i comandi
descritti in questo documento (mulan.py e i18n_build.py).

---

## In sintesi: i 4 comandi che farai sempre

```bash
python3 tools/mulan.py all                                       # 1. tag + traduci
# ... Publish da Mobirise ...                                    # 2. pubblica
python3 tools/i18n_build.py --site <pubblicato> --out <finale> \
  --translations translations.json --images i18n-images.json \
  --base-url https://equal-arts.eu                               # 3. build
# carica <finale> sul tuo hosting                                # 4. deploy
```

Tutto il resto (selettore, manifest, hreflang, immagini, attributi) è
automatico.
