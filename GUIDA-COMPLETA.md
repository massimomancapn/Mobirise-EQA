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

0. [Progettare il sito in Mobirise (prima di tradurlo)](#0-progettare-il-sito-in-mobirise-prima-di-tradurlo)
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
15. [Interfaccia grafica (mulan_gui.py)](#15-interfaccia-grafica-mulan_guipy)
16. [Automazione del flusso (mulan_auto.py)](#16-automazione-del-flusso-mulan_autopy)
17. [I file JSON che puoi correggere a mano](#17-i-file-json-che-puoi-correggere-a-mano)

---

## 0. Progettare il sito in Mobirise (prima di tradurlo)

La pipeline traduce **ciò che Mobirise pubblica**: se il progetto è
costruito in modo pulito, la traduzione viene quasi perfetta al primo
giro. Queste regole valgono sia per un sito nuovo sia quando aggiorni
uno esistente.

### 0.1 Regole d'oro

1. **Scrivi i testi definitivi nella lingua di partenza** (per Equal
   Arts: inglese). Ogni testo cambiato in Mobirise dopo la traduzione
   va ritradotto: meglio arrivare alla versione buona *prima* di
   lanciare `mulan.py translate`.
2. **Titoli e bottoni come testo semplice.** Un titolo scritto come
   `Project Timeline` dentro un `H3` viene tradotto mantenendo l'H3.
   Evita di incollare testo dentro elementi annidati inutilmente
   (es. un paragrafo dentro un link dentro un titolo): più la struttura
   è piatta, più la sostituzione è precisa.
3. **Nomi di marca e termini da non tradurre**: aggiungili a
   `tools/no-translate-config.json` (par. 6). La build **blocca** le
   traduzioni che perderebbero un termine protetto: se vedi un testo
   rimasto in inglese, controlla prima di tutto lì (es. "Equal Arts",
   "Erasmus+", i nomi dei partner).
4. **Testi dentro le immagini** non sono traducibili: se serve, prepara
   una variante per lingua (par. 7). Gli `alt` delle immagini, invece,
   si traducono: scrivili sensati.
5. **Una pagina = un nome file stabile.** Il selettore lingua rimappa
   `index.html` su `it/index.html` ecc.: se rinomini una pagina dopo la
   build, i link tra lingue si rompono.

### 0.2 Cosa genera Mobirise al Publish (e come lo gestisce la build)

Al Publish, Mobirise scrive nella cartella `output/`:

- le pagine HTML con i CSS/JS/immagini in `assets/` (in alcune versioni
  come riferimenti differiti `data-href`/`data-src`: la build li
  promuove a `href`/`src` veri — nel log: `N deferred refs promoted`);
- testi **generati dall'app**, non presenti nel progetto: banner cookie
  ("ACCEPT"/"REJECT"/"GOT IT"), nota cookie, riquadro GDPR della
  newsletter ("Terms of Service", "Privacy Policy", ...). Sono gestiti
  automaticamente da `tools/publish-strings.json`, caricato dalla build:
  se Mobirise aggiunge un testo nuovo di questo tipo, aggiungi lì la
  voce con le 4 traduzioni (par. 17);
- il footer "Site made with Mobirise Website Builder v6.1.16,
  https://mobirise.com" (la firma dell'app): **la build lo elimina
  automaticamente da ogni pagina generata** — nel log compare
  `branding stripped` per ogni pagina dove è stato rimosso. Non c'è
  nulla da configurare: la frase non esiste nel `project.mobirise`, la
  genera l'app al Publish, quindi viene tolta in uscita. La rimozione
  copre TUTTE le copie che Mobirise scrive: quella visibile (anche
  spezzata su piu' nodi con caratteri invisibili ZWNJ/ZWSP) e quelle
  nascoste nei **commenti HTML** `<!-- ... -->`;
- anche i link promozionali Mobirise del footer ("Free AI Website
  Builder", "Drag and Drop Website Builder", "No Code Website
  Builder", ...) vengono rimossi, sia come elementi sia nei commenti:
  la regola e' generica: viene rimosso QUALSIASI `<a>` che punta a
  `mobirise.com` o `mobiri.se`, con o senza testo (anche solo icona o
  logo). I tuoi link (Erasmus+, partner, social) non vengono toccati.

### 0.3 Cosa NON tocca la pipeline

- il tuo `project.mobirise` (la taggatura produce una **copia**,
  `project-mulan.mobirise`: è quella da aprire in Mobirise);
- la cartella `output/` pubblicata (viene solo letta);
- gli script JS di Mobirise (countdown, formoid, ...) e le loro logiche;
- la cartella `output/` nel senso della firma Mobirise: i file lì restano
  come li ha scritti l'app (la build non li modifica), la firma viene
  tolta solo dalle copie generate in `output-multilingua/`, che sono
  quelle da mettere online.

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

Ci sono **due mondi separati**: il **repo del tool** (programmi e default,
mai dati del sito) e la **cartella del progetto** (il tuo sito: progetto
Mobirise, traduzioni, configurazione). Tutti i comandi si eseguono
**dalla cartella del progetto** (quella che contiene `project.mobirise`):

```
C:\Dati\WebProjects\<sito>\        ← CARTELLA DEL PROGETTO (da qui lanci tutto)
├── project.mobirise               ← il tuo progetto Mobirise (LINGUA DI PARTENZA)
├── translations.json              ← database traduzioni del sito (generato)
├── i18n-images.json               ← inventario immagini + varianti per lingua
├── mulan-config.json              ← CONFIGURAZIONE DEL PROGETTO (lingue, motori)
├── no-translate-config.json       ← termini da non tradurre (brand, partner)
├── seo-config.json                ← SEO del progetto (canonical, sitemap, ...)
├── output/                        ← Publish di Mobirise (solo lettura per la build)
└── output-multilingua/            ← risultato della build (da caricare online)

C:\Users\<tuonome>\.mulan\         ← CACHE GLOBALE (condivisa tra i progetti)
└── mulan_translation_cache.json   ← "frase X = traduzione Y" per ogni lingua

Mobirise-EQA\                      ← REPO DEL TOOL (solo programmi + default)
├── tools/
│   ├── mulan.py                   ← [1]+[2] tag + traduzione
│   ├── mulan_auto.py              ← flusso completo + self-update + snapshot
│   ├── mulan_gui.py               ← interfaccia grafica a 6 passi
│   ├── i18n_build.py              ← [4] build statica multilingua
│   ├── i18n_check.py / asset_check.py  ← verifiche post-build
│   ├── mulan-config.json          ← configurazione di default (fallback)
│   ├── publish-strings.json       ← testi GDPR/cookie di Mobirise (comune)
│   ├── no-translate-config.json / seo-config.json  ← default (fallback)
│   ├── README-i18n.md             ← documentazione sintetica del pacchetto
│   └── web/
│       └── lang-select.js         ← selettore lingua (iniettato dalla build)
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

1. Clona o scarica il repo del tool e apri un terminale **nella cartella
   del tuo progetto** (quella con `project.mobirise`):

   ```bash
   cd C:\Dati\WebProjects\levocidiastarte\equal-arts.eu
   ```

2. Se è un progetto nuovo, crea la configurazione per progetto (una
   tantum, non sovrascrive ciò che esiste):

   ```bash
   python C:\...\Mobirise-EQA\tools\mulan.py init-config
   ```

3. La cache delle traduzioni è globale (par. 9): alla prima esecuzione
   viene creata in `~\.mulan\` e, se esiste una cache vecchia (repo o
   progetto), ne viene migrato il contenuto automaticamente.

4. Installa la dipendenza:

   ```bash
   pip install beautifulsoup4
   ```

### Passo 1 — Configura lingue e motori

La configurazione è **per progetto**: dalla cartella di lavoro crea i
file di config del progetto (una tantum; non tocca quelli esistenti):

```bash
python C:\...\Mobirise-EQA\tools\mulan.py init-config
```

Poi apri il `mulan-config.json` **del progetto** e controlla (riferimento
completo al [paragrafo 6](#6-riferimento-configurazione)):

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

Output atteso (i numeri variano col progetto; per Equal Arts sono indicativi):

```
Languages: it, es, fr, de (default: en)
Building it/ ...
  it/index.html: 0 key replacements, 116 fallback replacements, 0 attribute replacements,
                 0 file variants, 68 asset refs relinked, 67 deferred refs promoted,
                 8 publish-strings, lang-select injected
  it/page1.html: ... 35 deferred refs promoted, 6 publish-strings, lang-select injected
...
Language selector bundled: 1x assets/js/lang-select.js
i18n manifest bundled: 1x assets/i18n/manifest.json
SEO: sitemap.xml written (2 pages, 5 languages)
SEO: robots.txt written
Done -> C:/siti/eqa-finale
```

Significato dei contatori di ogni riga:

- **key replacements**: testi sostituiti via attributo `data-i18n`;
- **fallback replacements**: testi sostituiti trovando il sorgente
  identico (minuscole/maiuscole indifferenti) nel database;
- **attribute replacements**: `alt`, `placeholder`, `title`, `aria-label`;
- **file variants**: immagini sostituite con la variante per lingua;
- **asset refs relinked**: percorsi `assets/...` riscritti per puntare
  agli asset condivisi nella cartella superiore;
- **deferred refs promoted**: `data-href`/`data-src` del publish Mobirise
  promossi a `href`/`src` veri (senza questo le pagine di lingua non
  avrebbero grafica);
- **publish-strings**: testi GDPR/cookie generati da Mobirise tradotti
  con `tools/publish-strings.json` (caricato in automatico).

> Nota: se vedi `0` ovunque e testi in inglese, il database
> `translations.json` non è nella cartella corrente: la build lo cerca
> nella working directory, non nel repo.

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

#### Testi embedded nel JavaScript

`i18n_build.py` sostituisce anche i testi dentro gli `<script>` inline di
ogni pagina (contatore `N js strings` nel log). Le stringhe entrano nel
database con `mulan.py tag` (chiavi `js_<hash>`, flag `'JS_I18N': true` in
mulan-config.json) e vengono tradotte dal normale `mulan.py translate`.
Le espressioni `${...}` dei template literal non vengono mai toccate.

Attenzione: i file `assets/js/*.js` standalone restano nella lingua sorgente
perche' gli asset sono condivisi tra le lingue; per averli tradotti usa
`--no-shared-assets` (il `.js` viene duplicato e riscritto per lingua) oppure
`--no-js` per disattivare del tutto la sostituzione JS.

#### Blocchi custom esterni (inject-config.json)

Se Mobirise non permette di aggiungere un blocco (HTML block assente,
estensioni che non applicano le modifiche), metti il blocco in un file HTML
(es. `blocks-ea/ea-cards4.html`) ed elencalo in `inject-config.json` nella
cartella progetto: `mulan_auto` lo inietta nelle pagine pubblicate (fase
`2.5 inject`, tra translate e build) e lo traduce in tutte le lingue.
Dettagli in `tools/README-i18n.md` sezione 7. Escludibile con `--skip-inject`.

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

### 6.1 Configurazione per progetto (regola generale)

La configurazione è **del progetto**, non del tool: per OGNI file di
configurazione (`mulan-config.json`, `no-translate-config.json`,
`seo-config.json`, `publish-strings.json`) viene usato **prima quello
nella cartella del progetto** (la working directory da cui lanci i
comandi) e poi, solo se manca, quello in `tools/` come fallback.

Per inizializzare la configurazione di un progetto nuovo o appena
recuperato, un solo comando **dalla cartella del progetto**:

```bash
python C:\...\Mobirise-EQA\tools\mulan.py init-config
```

Crea (senza sovrascrivere ciò che esiste):

- `mulan-config.json` — lingue, etichette selettore, cartelle immagini;
- `no-translate-config.json` — brand/termini da non tradurre;
- `seo-config.json` — canonical, Open Graph, sitemap, JSON-LD.

`publish-strings.json` (testi GDPR/cookie generati da Mobirise) resta in
`tools/` curato centralmente: ricevi gli aggiornamenti con `git pull`.
Se un singolo progetto ne serve uno proprio, mettilo nella cartella del
progetto: ha la precedenza.

### 6.2 mulan-config.json (il file viene cercato prima nel progetto,
poi in `tools/`; i valori mancanti usano i predefiniti interni):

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

`no-translate-config.json` (progetto, fallback `tools/`): termini mai
tradotti, es. `"Equal Arts"`, `"Erasmus+"`, nomi dei partner. Un termine
presente qui non viene mai toccato dai motori, e la build **blocca** le
traduzioni che lo perdono.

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

2. Per ogni lingua serve un file con lo **stesso nome** dell'originale
   (la lingua di partenza NON va configurata: usa l'immagine originale).
   Il modo giusto per dirglielo è la **convenzione cartelle**:

   **Automatico (consigliato)** — nel `mulan-config.json` della cartella
   del progetto (fallback: `tools/mulan-config.json`):

   ```json
   "IMAGE_VARIANTS_DIRS": {
     "it": "timeline-images-it",
     "es": "timeline-images-es",
     "fr": "timeline-images-fr"
   }
   ```

   poi metti la versione tradotta dell'immagine nella cartella della
   lingua, **con lo stesso identico nome file** e rilanci `mulan.py tag`:
   ogni `variants` si riempie da solo (nel log: `Inventario immagini
   ... (N con varianti)`). Aggiungere un'immagine tradotta in futuro =
   solo salvare il file nella cartella e rilanciare il flusso: **mai
   editing manuale del JSON**.

   **Manuale (solo casi particolari)** — compila direttamente `variants`
   in `i18n-images.json`:

   ```json
   "variants": { "it": "timeline-images-it/eqarts-timeline-01-kickoff-1128x633.png" }
   ```

   ⚠️ Attenzione: `i18n-images.json` viene **rigenerato** a ogni `tag` e
   le modifiche manuali vengono perse: usalo solo per casi che la
   convenzione cartelle non copre (es. file tradotto con nome diverso).

3. Rilancia `mulan.py translate` (rigenera `translations.json`) e poi la
   build: per ogni pagina di lingua, la variante viene **copiata** nel
   sito e il tag `<img src>` riscritto. Le lingue senza variante
   mostrano l'immagine di default. Lo "scambio" al cambio lingua è
   automatico: ogni pagina statica contiene già l'immagine della sua
   lingua (nessun JavaScript).

   Verifica: `Select-String -Path output-multilingua\it\index.html -Pattern "<nome-immagine>"`
   — la pagina EN punta all'originale, quella IT alla variante.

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

## 9. Cache delle traduzioni (GLOBALE)

La cache è **globale e condivisa tra tutti i progetti**: vive fuori dai
repo e dalle cartelle progetto, in `~\.mulan\mulan_translation_cache.json`
(es. `C:\Users\<tuonome>\.mulan\...`). Così la stessa frase si traduce
**una volta sola** e la memoria serve a ogni sito; e il repo del tool non
si sporca mai (i `git pull` non confliggono più).

```json
{
  "it": { "Activities": "Attività", "...": "..." },
  "es": { "Activities": "Actividades", "...": "..." }
}
```

- la chiave è il **testo sorgente** (non la chiave i18n): lo stesso testo
  riusato in 10 punti si traduce una volta sola;
- `translate` la legge prima di chiamare qualunque motore e la aggiorna in
  modo atomico (mai cache corrotte a metà scrittura);
- **le correzioni del singolo sito non si toccano**: vanno in
  `translations.json` del progetto, che **vince sempre** sulla cache;
  la cache viene consultata solo per i testi nuovi;
- **correggere un testo in tutti i progetti** (refusi, nomi):
  `python tools/fix-string.py "vecchio" "nuovo" --work <cartella>` —
  corregge cache globale + progetto + i file i18n;
- **migrazione automatica**: al primo avvio della versione nuova, se la
  cache globale manca (o è più vecchia) viene copiata da quella
  preesistente (progetto o repo): nessuna traduzione accumulata si perde;
- **cache privata per un progetto** (es. cliente che chiede isolamento):
  nel `mulan-config.json` del progetto metti `"CACHE_GLOBAL": false`
  (cache nella cartella progetto) oppure
  `"CACHE_FILE": "C:\percorso\cache.json"`;
- **reset parziale**: cancella da cache solo le voci sbagliate e rilancia
  `translate` (le voci mancanti vengono ritradotte);
- **reset totale**: rinomina il file (non cancellarlo: è il tuo asset più
  prezioso dopo i progetti).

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
| Grafica sparita solo nelle pagine di lingua | il publish Mobirise usa `data-href`/`data-src` differiti | risolto dalla build: `N deferred refs promoted` nel log; se è 0 controlla di aver pubblicato di nuovo con Mobirise aggiornato |
| Pagine di lingua senza fogli di stile (solo EN ok) | versione vecchia della build | `git pull`, poi rebuild; verifica con `(Select-String -Path output-multilingua\\it\\index.html -Pattern 'stylesheet').Count` > 0 |
| Un testo resta in inglese (es. "Equal Arts") | guardia dei termini protetti: la traduzione lo avrebbe alterato | comportamento corretto; per cambiare la lista: `tools/no-translate-config.json` (par. 17) |
| Titoli senza la dimensione H1/H3 nelle pagine di lingua | versione vecchia della build (tag distrutti) | risolto: la sostituzione avviene dentro l'elemento foglia, i tag titolo sono preservati; `git pull` e rebuild |
| Testo della timeline non tradotto | differenza di maiuscola tra pagina e database (es. "Kick-Off" vs "Kick-off") | risolto: il fallback è case-insensitive; se persiste, correggi `translations.json` (par. 17) |
| Banner cookie / GDPR / ACCEPT non tradotti | testi generati da Mobirise al publish | gestiti dalla build in modo indipendente dalla versione: il popup viene individuato per STRUTTURA (id/classi/attributi con "cookie") e il testo cercato con corrispondenza esatta, normalizzata o pattern `re:`; se un testo resta senza traduzione la build lo SEGNALA nel log (`! testo popup cookie senza traduzione: ...`) e basta aggiungere la voce a `tools/publish-strings.json` (par. 17) |
| Un nome proprio è scritto male ovunque (es. "Harriett") | refuso nel progetto Mobirise e nel database | `python tools/fix-string.py "Harriett" "Harriet" --work <cartella>`, poi Publish + rebuild |
| La spunta sulla lingua scelta non si vede | colore simile allo sfondo | risolto in `lang-select.js` v1.3: colore calcolato dalla luminanza dello sfondo effettivo |
| Build: `WinError 32` / `WinError 145` / "cartella occupata" | `http.server`, Esplora risorse o il client FTP tiene aperta `--out` | chiudi il processo (o ferma l'anteprima con Ctrl+C), poi rilancia; la build riprova da sola per 30s |
| Build: `PermissionError` su `--out` | cartella in rilascio (appena chiusa) o permessi | attendi qualche secondo e rilancia; se persiste, cancella la cartella a mano |
| Build: ricorsione infinita percorsi | `--out` dentro o uguale a `--site` | scegli `--out` fuori dalla cartella `--site` |
| `Select-String` conta corrispondenze "sbagliate" | PowerShell cerca senza distinzione maiuscole/minuscole | aggiungi `-CaseSensitive` quando cerchi parole con maiuscole significative |
| Cerco `rel="stylesheet"` e trovo 0 | BeautifulSoup riodina gli attributi (`rel` può venire prima di `href`) | cerca il valore (`stylesheet`), non la sequenza esatta degli attributi |
| `git pull` bloccato da file modificati | vecchie versioni: i dati del sito stavano nel repo del tool | risolto: i dati vivono nella cartella progetto e la cache è globale (par. 9); per pull di sicurezza: `mulan_auto.py --self-update` |
| Voglio tornare alla versione di prima della traduzione | le fasi modificano `translations.json` e i file i18n | snapshot automatici (par. 16): `git diff` / `git checkout -- <file>` / `git log --oneline` nella cartella progetto |
| Modifiche a `project.mobirise` perse dopo `git pull` | Mobirise possiede la sua copia interna: il `.mobirise` è solo un esport | salva/chiudi Mobirise prima di fare pull; conflitti: backup → `git checkout -- <file>` → pull → riapplica |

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

## 15. Interfaccia grafica (mulan_gui.py)

La GUI è pensata per essere usata **senza manuale**: i pulsanti sono i
passi del flusso, in ordine, e un'etichetta blu dice sempre qual è il
passo successivo.

```bash
python tools\mulan_gui.py        # Windows (dalla cartella che vuoi)
python3 tools/mulan_gui.py       # Linux/macOS
```

Si apre una finestra (tkinter, incluso in Python: **zero dipendenze**):

1. **Cartella del progetto**: dove sta `project.mobirise` (bottone
   "Sfoglia..." per sceglierla; viene ricordata per le prossime volte).
2. **I 6 passi, in ordine**, un pulsante per passo:

   | Bottone | Cosa fa | Comando eseguito |
   |---|---|---|
   | 1. Verifica motori | controlla le chiavi API | `mulan.py test-engines` |
   | 2. Tagga il progetto | crea la copia taggata | `mulan.py tag` |
   | 3. Traduci | traduce riusando la cache | `mulan.py translate` |
   | 4. Esporta .po | per revisione umana (facoltativo) | `mulan.py export-po` |
   | 4b. Importa .po | reimporta le correzioni | `mulan.py import-po` |
   | 5. Costruisci sito | genera le pagine per lingua | `i18n_build.py` |

3. **Etichetta di guida** (blu): dopo ogni passo ti dice esattamente
   qual è il passo successivo — compreso il promemoria di pubblicare
   da Mobirise, unico passo che la GUI non può fare.
4. **Opzioni**: normalmente puoi lasciarle così come sono (già
   precompilate). Servono solo in casi particolari (motori specifici,
   lingue diverse, cartelle con nomi diversi).
5. **Anteprima del comando**: prima di eseguire vedi la riga di comando
   esatta (utile anche per imparare la sintassi da terminale).
6. **Bottoni di servizio**: "6. Anteprima nel browser" (avvia il mini
   server e apre il sito), "Apri cartella risultato", "Termina processo".
7. **? Aiuto**: riepilogo essenziale dei 6 passi in una finestra, più
   l'elenco dei file JSON che puoi correggere a mano.
8. **⬆ Aggiorna il tool** (bottone giallo, appare solo se su GitHub ci
   sono versioni più nuove): pull sicuro, senza toccare i progetti.

Le impostazioni (cartella progetto, lingue, percorsi) vengono salvate in
`~/.mulan_gui.json` e riproposte alla riapertura: la seconda volta la GUI
è già pronta col tuo sito.

L'output di ogni comando appare in tempo reale nella parte bassa della
finestra. La GUI non inventa nulla: esegue esattamente i comandi descritti
in questa guida.

---

## 16. Automazione del flusso (mulan_auto.py)

Per aggiornare un sito esistente **senza toccare la GUI né ricordare
comandi**, un solo comando esegue tutte le fasi automatizzabili:

```bash
# dalla cartella del progetto (accanto a project.mobirise e output/)
python C:\...\Mobirise-EQA\tools\mulan_auto.py --base-url https://equal-arts.eu
```

In più, automaticamente:

- **snapshot di sicurezza** (git locale, nessun server): prima delle fasi
  che modificano dati viene fatto un commit nella cartella del progetto
  (`snapshot: pre-traduzione ...`). Per verificare che nulla si sia
  rotto: `git diff`; per tornare indietro: `git checkout -- <file>`;
  storico: `git log --oneline`. Disattivabili con `--no-snapshots`;
- **controllo aggiornamenti del tool**: se su GitHub ci sono versioni
  più nuove stampa un avviso (ma NON aggiorna mai da solo: tu decidi).

Cosa fa, in ordine:

1. `tag` — prepara la copia taggata del progetto;
2. `translate` — traduce i testi nuovi (la cache evita di ripagare i
   testi già tradotti);
3. `build` — genera `output-multilingua/` dalla cartella `output/`;
4. verifiche — `asset_check.py` + `i18n_check.py` su ogni pagina e lingua,
   con riepilogo finale e suggerimento per l'anteprima.

**L'unico passo manuale resta il Publish di Mobirise**, e solo se hai
modificato i contenuti nell'app: apri Mobirise, PUBLISH nella cartella
`output/`, poi lancia `mulan_auto.py`. Se i testi non sono cambiati puoi
rilanciarlo direttamente (cache + build sono idempotenti).

Opzioni utili:

```bash
--work <cartella>          # se lanci lo script da un'altra posizione
--site output              # cartella pubblicata (default: output)
--out output-multilingua   # cartella risultato (default: output-multilingua)
--base-url <URL>           # attiva SEO/canonical/sitemap
--langs it,es,fr,de        # lingue da verificare (default: da seo-config.json)
--skip-tag --skip-translate  # solo build + verifiche (dopo un Publish)
--check-only               # solo verifiche
--stop-after translate     # pausa per revisionare i .po (ti dice cosa fare)
--no-snapshots             # niente commit locali di sicurezza
--self-update              # aggiorna il tool (pull sicuro) e termina
```

### 16.1 Aggiornare il tool (`--self-update`)

```bash
python C:\...\Mobirise-EQA\tools\mulan_auto.py --self-update
```

Pull **sicuro**: se nel repo del tool ci sono file modificati localmente,
li mette in stash e ne fa una copia di sicurezza in `~\.mulan\tool-backup-...`,
poi `git pull --ff-only` e infine ripristina le modifiche locali sopra la
versione nuova (se non ci riesce, ti dice dove recuperarle). Non tocca mai
le cartelle dei progetti. Nella GUI c'è il bottone giallo "⬆ Aggiorna il
tool" che fa la stessa cosa.

Codici di uscita (utili in script/CI): `0` = tutto ok; `1` = errore in
una fase (es. manca la cartella `output/`); `2` = verifiche completate
con avvisi (es. i CV PDF che Mobirise non pubblica: leggi l'output).

Flusso completo con revisione umana:

```bash
python tools/mulan_auto.py --stop-after translate
#  → correggi i .po in po/ con Poedit
python tools/mulan.py import-po po/it.po po/es.po po/fr.po po/de.po
python tools/mulan_auto.py --skip-tag --skip-translate --base-url https://equal-arts.eu
```

---

## 17. I file JSON che puoi correggere a mano

Tutti questi file si editano con qualunque editor di testo (o da riga di
comando); dopo ogni modifica rilancia la build (o `mulan_auto.py
--skip-tag --skip-translate`).

| File | Dove | A cosa serve | Come intervenire |
|---|---|---|---|
| `translations.json` | cartella progetto | il database delle traduzioni (`source` → testo per lingua) | correggi il valore della lingua; le chiavi restano in inglese; mantieni il JSON valido |
| `tools/publish-strings.json` | repo (override: cartella progetto) | testi GDPR/cookie che Mobirise genera al publish | aggiungi una voce con `source` esatto (o `"attr": "textfragment"` per i pezzi tra i link) e le 4 lingue; aggiungi anche `"key": "mobirise_..."` (nome chiave a tua scelta): la build assegnerà quel `data-i18n` all'elemento riconosciuto e lo tradurrà con il meccanismo standard a chiavi, visibile nell'HTML finale; per una frase che cambia tra versioni di Mobirise usa un pattern: `"source": "re:This web\\s*(site|page) does not use any cookies?\\.?"` (espressione regolare, fullmatch sul testo, funziona su TUTTE le pagine non solo il cookie) |

**Come la build riconosce e traduce i testi (tutto unificato via data-i18n):** i testi presenti nel progetto portano la loro chiave `data-i18n` dal tag; i testi generati da Mobirise al publish (popup cookie, GDPR) NON esistono nel progetto, quindi la build li TAGGA a build-time (`tag_publish_strings`): assegna `data-i18n="mobirise_..."` agli elementi e `data-i18n-<attributo>="mobirise_..."` agli attributi (le chiavi sono nel campo `"key"` di publish-strings.json) e poi li traduce con lo stesso meccanismo a chiavi. Nell'HTML finale ogni testo tradotto porta la sua chiave → sempre evidente quale voce l'ha prodotto. L'ordine di riconoscimento per ogni testo è: (1) chiave `data-i18n`, (2) testo esatto, (3) maiuscole/minuscole ignorate, (4) caratteri tipografici normalizzati (apostrofo/virgolette curve, trattini, nbsp, spazi doppi), (5) voci `re:` a pattern. Il popup cookie viene inoltre individuato per STRUTTURA (id/classi/attributi con "cookie") e i suoi testi non tradotti vengono segnalati nel log. Nel log build: `N publish keys` = chiavi assegnate a testi generati da Mobirise, `N publish-strings` = frammenti/attributi tradotti via fallback.
| `no-translate-config.json` | cartella progetto (fallback: repo) | termini mai tradotti (brand) | aggiungi il termine alla lista; la build blocca le traduzioni che lo perdono |
| `seo-config.json` | cartella progetto (fallback: repo) | canonical, Open Graph, sitemap, JSON-LD | `site_name`, `og_image`, `locales`, `jsonld` |
| `mulan-config.json` | cartella progetto (fallback: repo) | lingue, motori, cartelle immagini | `DEFAULT_LANG`, `LANGUAGES`, chiavi API; crealo con `mulan.py init-config` |
| cache globale `~\.mulan\mulan_translation_cache.json` | profilo utente (TUTTI i progetti) | memoria dei motori: stessa frase tradotta una volta sola | di norma non si tocca; correzioni per progetto → `translations.json` (vince sempre); correzione per tutti i siti → `fix-string.py` (par. 9) |

Per sostituire una parola in **tutti** i file (progetto, database, cache)
esiste l'utilità pronta:

```bash
python tools/fix-string.py "Harriett" "Harriet" --work C:\...\equal-arts.eu
```

Sostituzione a livello di byte: non riformatta i JSON, non tocca le
chiavi `data-i18n`, e dopo ogni scrittura riverifica il JSON.

---

## In sintesi: i 4 comandi che farai sempre

Con la GUI: apri `mulan_gui.py` e segui i 6 pulsanti in ordine.

Da riga di comando, aggiornamento completo in un solo comando:

```bash
# (Publish da Mobirise solo se hai cambiato i contenuti nell'app)
python tools/mulan_auto.py --base-url https://equal-arts.eu          # tag+traduci+build+verifiche
python -m http.server 8000 -d output-multilingua                     # anteprima
# carica output-multilingua sul tuo hosting (FTP)                    # deploy
```

Oppure, passo per passo:

```bash
python3 tools/mulan.py init-config                               # 0. config per progetto (una tantum)
python3 tools/mulan.py all                                       # 1. tag + traduci
# ... Publish da Mobirise ...                                    # 2. pubblica
python3 tools/i18n_build.py --site <pubblicato> --out <finale> \
  --translations translations.json --images i18n-images.json \
  --base-url https://equal-arts.eu                               # 3. build
# carica <finale> sul tuo hosting                                # 4. deploy
```

Tutto il resto (selettore, manifest, hreflang, immagini, attributi,
testi GDPR/cookie, protezione dei termini) è automatico.

## Comando unico: `tools/aggiorna.py`

Un solo comando (Python) per l'intero ciclo di aggiornamento, che riconosce
da solo cosa c'è da fare (confronta la data di `project-mulan.mobirise` con
`output\index.html`: se il Publish di Mobirise non serve, salta il passo del
tutto):

```bat
cd C:\Dati\WebProjects\levocidiastarte\equal-arts.eu
python C:\Dati\Workspaces\PythonPyCharm\Mobirise-EQA\tools\aggiorna.py
```

Opzioni: `[cartella-progetto]` come argomento posizionale, `--base-url`,
`--pub-maxwait` (attesa max publish, default 1800 s), `--port`. Esiste anche
`tools\aggiorna.cmd`, un semplice launcher di due righe per il doppio click.

Fasi: 0) `git pull` del tool → 1) tag + translate → 2) se `output\` risulta
più vecchio di `project-mulan.mobirise`, trova Mobirise.exe nei percorsi
standard, apre `project-mulan.mobirise` e resta in ATTESA controllando ogni
3 secondi i file pubblicati: riparte DA SOLO appena il Publish riesce
(attesa max configurabile con `PUB_MAXWAIT`, default 1800 s) → 3) build
multilingua + verifiche → 4) anteprima opzionale su
`http://localhost:8000`. Accetta il percorso del progetto come argomento
opzionale.

Perché il Publish resta manuale (documentato anche nei commenti dello
script): Mobirise è un'app Electron senza interfaccia a riga di comando
per pubblicare (accetta solo flag Chromium); l'automazione del click con
AutoHotkey/UIAutomation è fragile e rischiosa (può finire su FTP invece
che sulla cartella locale). Se fai il Publish PRIMA di lanciare lo script,
il controllo sulla data salta del tutto il passo. Se Mobirise.exe non viene
trovato (installazione non standard), imposta la variabile d'ambiente
`MOBIRISE_EXE_PATH` col percorso completo.

## File di log dei tool

Tutti gli script Python della suite scrivono il proprio log oltre che a
console, tramite il modulo condiviso `tools/ea_log.py`:

- `aggiorna.py` → `logs/aggiorna.log` (contiene anche l'output di tag,
  translate e build che esegue)
- `mulan_auto.py` → `logs/mulan_auto.log` (contiene l'output dei
  sottoprocessi: mulan, i18n_build, asset_check…)
- `mulan.py`, `i18n_build.py`, `i18n_check.py`, `i18n_scan.py`,
  `asset_check.py`, `inject_html.py`, `fix-string.py`, `mulan_gui.py` →
  `logs/<nome-tool>.log`

I log finiscono in `logs/` nella cartella da cui lanci il tool (di solito
la cartella del progetto). La cartella si cambia con la variabile
d'ambiente `EA_LOG_DIR`. A fine esecuzione di `aggiorna.py` e
`mulan_auto.py` viene stampato un **riepilogo** con solo le righe
contenenti errori/avvisi (`ERRORE`, `Traceback`, `FALLITO`, `ROTTI`,
`[warn]`, `[attenzione]`), così non si cercano a mano nell'output lungo.

**Rotazione**: a ogni avvio il log precedente viene spostato su
`<nome-tool>-old.log` (che sovrascrive l'eventuale ancora più vecchio).
Restano quindi **al massimo 2 esecuzioni per tool**: quella corrente
(`<nome>.log`) e quella precedente (`<nome>-old.log`). Il log non cresce
all'infinito.

Le **barre di avanzamento** (es. il progresso di `mulan translate`,
scritte con `\r`) finiscono solo in console: nel file produrrebbero
centinaia di righe accavallate inutili.

### Ignorare riferimenti asset falsi positivi

Se qualche pagina referenzia file legacy che decidi di non sistemare
(es. vecchi script `assets/js/i18n-hndl.js` / `lang-menu.js` rimasti nei
blocchi), puoi escluderli dal controllo creando nella cartella del sito
un file `asset-check-ignore.json`:

```json
[
  "i18n-hndl.js",
  "lang-menu.js"
]
```

I riferimenti che contengono una delle sottostringhe elencate non
vengono più segnalati come ROTTI (appare solo il conteggio
"in lista ignore").

Nota sull'exit code di `mulan_auto.py`: quando il **build** riesce ma le
verifiche segnalano problemi (asset ROTTI, testi senza traduzione) esce
con codice `2`. `aggiorna.py` lo gestisce come **avviso** (`[attenzione]`),
non come errore di flusso: l'eventuale anteprima parte comunque.
