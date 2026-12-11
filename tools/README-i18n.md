# Pipeline i18n per il sito Mobirise (Equal Arts) — PACCHETTO DEFINITIVO

> **Guida passo passo completa** (flusso, opzioni, configurazione, immagini,
> cache, template JavaScript alternativo, verifica e troubleshooting):
> vedi **[GUIDA-COMPLETA.md](../GUIDA-COMPLETA.md)** nella root del repo.

Genera **pagine statiche per lingua** a postproduzione (meglio di tradurre al
volo con JavaScript: SEO, nessun flash, link condivisibili, hreflang) usando
la tua infrastruttura Mulan: stesso formato cache, stesse chiavi `data-i18n`,
stessi motori di traduzione con failover.

```
project.mobirise ── mulan.py tag ──▶ project-mulan.mobirise
                  │                 + assets/i18n/en.json (key -> testo)
                  │                 + i18n-images.json (manifesto immagini)
                  ▼
     mulan.py translate ──▶ assets/i18n/<lang>.json  (per il JS, se serve)
                  │         + translations.json     (per la build statica)
                  │         + mulan_translation_cache.json (riusata/aggiornata)
                  ▼
Mobirise "Publish" ──▶ tools/i18n_build.py ──▶ sito multilingua statico
                                       (en/, es/, ... + hreflang)
```

## Installazione

```bash
pip install beautifulsoup4
```

File del pacchetto:

| File | Ruolo |
|---|---|
| `tools/mulan.py` | processore unico: tag + traduzione (v10, unifica le versioni 7-9.5) + `init-config` per la config per progetto |
| `mulan-config.json` | configurazione **del progetto** (lingue, motori, percorsi); fallback su `tools/mulan-config.json` — creala con `mulan.py init-config` |
| `no-translate-config.json` | termini da NON tradurre (brand, partner) — per progetto, fallback in `tools/`; la build blocca le traduzioni che li perdono |
| `~/.mulan/mulan_translation_cache.json` | cache GLOBALE delle traduzioni (formato invariato): condivisa tra tutti i progetti; migrazione automatica dalla vecchia posizione; cache privata per sito: `"CACHE_GLOBAL": false` nel mulan-config.json del progetto |
| `tools/i18n_build.py` | post-produzione: HTML pubblicato → cartelle per lingua |
| `tools/i18n_check.py` | verifica post-build: blocchi tradotti applicati/saltati/mancanti (guardia termini protetti inclusa) |
| `tools/asset_check.py` | verifica post-build: CSS/JS/immagini risolti, `data-href` promossi, riferimenti esterni |
| `tools/i18n_scan.py` | (opzionale) inventario read-only del project file |
| `tools/i18n-images.json` | manifesto immagini con slot per lingua |
| `tools/publish-strings.json` | testi GDPR/cookie generati da Mobirise al publish (banner, ACCEPT/REJECT, Terms/Privacy) — caricato in automatico da build e check |
| `tools/mulan_auto.py` | automazione completa in un comando: tag → translate → build → verifiche (unico passo manuale: Publish da Mobirise); snapshot git locali di sicurezza; avviso aggiornamenti tool + `--self-update` (pull sicuro) |
| `tools/mulan_gui.py` | interfaccia grafica a 6 passi numerati, guida contestuale, Aiuto integrato, impostazioni salvate, anteprima nel browser |
| `tools/fix-string.py` | sostituzione sicura di una parola in tutti i file (.mobirise, translations.json, cache GLOBALE, assets/i18n) a livello di byte |
| `tools/web/lang-select.js` | selettore lingua + redirect prima visita + spunta sulla lingua corrente con colore adattivo (sostituisce i18n-hndl.js e lang-menu.js) |
| `seo-config.json` | opzioni SEO della build (canonical, open graph, sitemap multilingua, robots.txt, JSON-LD) — per progetto, fallback in `tools/` |

## Uso rapido

**Tutto in un comando** (aggiornamento di un sito esistente):

```bash
cd <cartella-progetto>   # dove sta project.mobirise e la cartella output/
python C:\...\Mobirise-EQA\tools\mulan_auto.py --base-url https://equal-arts.eu
```

Esegue tag → translate → build → verifiche. L'unico passo manuale è il
Publish di Mobirise, e serve solo se hai cambiato i contenuti nell'app
(dettagli: `GUIDA-COMPLETA.md`, par. 16). In più, da solo:

- **snapshot git locali** di sicurezza prima delle fasi che modificano
  dati (verifica con `git diff`, rollback con `git checkout -- <file>`;
  disattiva con `--no-snapshots`);
- **controllo aggiornamenti del tool**: avviso se ci sono versioni nuove
  (pull sicuro con `mulan_auto.py --self-update`, mai automatico).

**Oppure con la GUI** (senza manuale: 6 passi numerati, guida contestuale,
Aiuto integrato):

```bash
python C:\...\Mobirise-EQA\tools\mulan_gui.py
```

## 1. Tagga il progetto ed estrae gli inventari

Flusso con revisione umana dei testi: `mulan.py all --stop-after translate
--po-dir po` → revisiona `po/<lang>.po` (Poedit) → `mulan.py import-po
po/it.po` → build. Dettagli in `GUIDA-COMPLETA.md`, sezioni 14 e 15.

```bash
cd <tua-cartella-lavoro>        # dove sta project.mobirise
python tools/mulan.py tag
```

- legge `project.mobirise`, **preserva tutte le chiavi `data-i18n` esistenti**,
  aggiunge chiavi solo dove mancano (con lo stesso `KeyGenerator` delle
  versioni precedenti)
- **non estrae più nulla da dentro `<mbr-parameters>`** (niente più "Size",
  "Show/Hide", option numbers nella cache)
- **le immagini non finiscono più nel traduttore**: finiscono in
  `i18n-images.json` con uno slot `variants` per lingua
- include `title` e `meta_descr` delle pagine (`pagetitle_*`, `metadescr_*`)
- output: `project-mulan.mobirise` (da importare in Mobirise),
  `assets/i18n/en.json`, `i18n-images.json`

## 2. Traduci

```bash
python tools/mulan.py translate          # oppure: python tools/mulan.py all
```

- **riusa la cache GLOBALE `~/.mulan/mulan_translation_cache.json`** (formato invariato:
  `{lingua: {testo_sorgente: traduzione}}`) → non si paga due volte lo
  stesso testo
- output conservativo: le traduzioni già presenti in
  `assets/i18n/<lang>.json` non vengono sovrascritte
- coda failover (default): `gemini → llama3 (Ollama) → deepl → google → mock`
  con 2 tentativi per motore e backoff; un motore senza credenziali/servizio
  viene scartato e si subentra automaticamente
- `source_lang` automatico (google `auto`, DeepL senza source, LLM senza nota)
- chiavi API: in `mulan-config.json` oppure (consigliato) nelle variabili
  d'ambiente `MULAN_GEMINI_API_KEY` / `MULAN_DEEPL_API_KEY`

Output: `assets/i18n/<lang>.json` (compatibile con l'eventuale JS runtime) e
`translations.json` (per la build statica). Verifica rapida dei motori:

```bash
python tools/mulan.py test-engines
```

## 3. Immagini localizzate

Nel `mulan-config.json` della cartella del progetto (fallback: `tools/`) —
solo le lingue tradotte, NON la lingua di partenza:

```json
"IMAGE_VARIANTS_DIRS": { "it": "timeline-images-it", "es": "timeline-images-es" }
```

Se in quella cartella esiste un file con lo **stesso nome** dell'immagine
default, la variante viene precompilata automaticamente in
`i18n-images.json`: aggiungere una traduzione = salvare il file nella
cartella della lingua e rilanciare il flusso, **senza editing manuale**.
L'editing manuale di `variants` nel manifest è solo per casi particolari
e viene perso al prossimo `tag`. Dettagli: `GUIDA-COMPLETA.md`, par. 7.

## 4. Build statica multilingua (dopo ogni Publish di Mobirise)

```bash
python tools/i18n_build.py \
  --site <cartella-pubblicata-da-Mobirise> \
  --out  <cartella-finale> \
  --translations translations.json \
  --images i18n-images.json \
  --sources assets/i18n/en.json \
  --base-url https://equal-arts.eu
```

Risultato:

```
<cartella-finale>/
  index.html            ← lingua default (EN), invariata tranne hreflang
  it/index.html         ← testi + immagini sostituiti, lang="it"
  es/index.html
  assets/               ← condivisa fra tutte le lingue (niente duplicati)
```

Con `--base-url` la build esegue anche il pacchetto **SEO automatico**:
hreflang su ogni pagina, canonical, Open Graph/Twitter localizzati,
`sitemap.xml` multilingua con alternates, `robots.txt` e JSON-LD da
`tools/seo-config.json`. Dettagli nella guida (`GUIDA-COMPLETA.md`, par. 8).

La build sostituisce i testi per chiave `data-i18n` e, in fallback, per
corrispondenza esatta del testo sorgente (menu e bottoni coperti anche se
Mobirise spoglia gli attributi), traduce `<title>`/meta description e gli
attributi (`placeholder`, `alt`, `title`, `aria-label`), riscrive
le immagini secondo il manifest, imposta `lang` su `<html>`, corregge i link
interni a `../` e inietta i `hreflang`. Pubblichi il contenuto di
`<cartella-finale>`.

Nessuna modifica manuale al sito: la build si occupa anche del JavaScript —
copia `tools/web/lang-select.js` in `assets/js/`, copia
`assets/i18n/manifest.json` (dal `--i18n-dir`, default `assets/i18n`) e
inietta `<script src="assets/js/lang-select.js" defer></script>` prima di
`</body>` in **ogni** pagina generata, default e per lingua. Disattivabile con
`--no-lang-select`.

## 5. JavaScript residuo: `tools/web/lang-select.js`

Con le pagine statiche la traduzione runtime (`i18n-hndl.js`) va **ritirata**:
sostituire testi al volo con `innerHTML` non serve più ed è la causa di SEO
scarso e flash di contenuto.

Lo script unico `tools/web/lang-select.js` fa solo due cose:

- **selettore lingua nel menù**: legge `assets/i18n/manifest.json` (con
  etichette da `LANG_LABELS` in config) e collega ogni voce alla stessa pagina
  nell'altra lingua (`it/index.html`, `../index.html`, ...). Funziona con il
  menù Mobirise (`ul.navbar-nav.nav-dropdown`, classi `display-4`/`text-black`
  e dropdown Bootstrap) e degrada su HTML generico (fallback su
  `nav`/`header`, voci inline se Bootstrap non è presente). La scelta esplicita
  dell'utente viene ricordata in `localStorage`.
- **redirect alla prima visita** (opzionale, `AUTO_REDIRECT` in config): solo
  dalla pagina di default, solo se l'utente non ha già scelto una lingua, una
  volta per sessione (`sessionStorage`): nessun loop.

Inclusione: **automatica** — `i18n_build.py` copia lo script in
`assets/js/lang-select.js` e inietta il tag `<script ... defer>` in ogni
pagina (default e per lingua). Non serve toccare Mobirise né l'HTML
pubblicato. Per escluderlo: `--no-lang-select`.

Manifest `assets/i18n/manifest.json` (generato da `mulan.py translate`):

```json
{
  "default_language": "en",
  "available_languages": ["en", "it"],
  "languages": [{"code": "en", "label": "English"},
                {"code": "it", "label": "Italiano"}],
  "options": {"auto_redirect": true}
}
```

## 6. Testi nel JavaScript (inline e file .js)

Dalla versione attuale mulan traduce anche i testi **embedded nel JavaScript**:

- `<script>` inline nelle pagine (blocchi custom HTML di Mobirise compresi);
- file `assets/js/*.js` standalone, **solo** in modalita' `--no-shared-assets`
  (con gli asset condivisi il `.js` e' unico per tutte le lingue, quindi resta
  nella lingua sorgente: se ti serve tradotto, duplica i file con
  `--no-shared-assets` o usa varianti per lingua con `mulan.py project`).

Come funziona:

1. `mulan.py tag` raccoglie le stringhe traducibili dagli `<script>` inline
   del progetto (chiavi `js_<hash>` in `translations_db`) con un piccolo
   lexer JavaScript: commenti, regex literal e identificatori NON vengono
   toccati; i template literal vengono spezzati nei soli chunk di testo puro
   e le espressioni `${...}` restano intatte;
2. `mulan.py translate` le traduce con gli stessi motori e la stessa cache
   delle altre stringhe;
3. `i18n_build.py` riscrive gli script inline di ogni pagina per lingua
   (contatore `N js strings` nel log) e, in `--no-shared-assets`, anche i
   file `.js` per-lingua.

Sicurezza: le stringhe con escape non supportati non vengono mai modificate;
le sostituzioni sono per testo esatto (dopo normalizzazione degli spazi alle
estremita'); se una stringa non e' nel database resta com'e'.

Disattivazione: `'JS_I18N': false` in mulan-config.json (niente harvest) o
`--no-js` su i18n_build (niente sostituzione a build time).

## 7. Blocchi custom esterni (inject-config.json)

Per aggiungere contenuto alle pagine **senza passare dall'editor di Mobirise**
(HTML block non disponibile, estensioni di terze parti che non applicano le
modifiche): il blocco e' un file HTML (es. `blocks-ea/ea-cards4.html`) e un
file `inject-config.json` nella cartella progetto elenca dove iniettarlo:

```json
{ "blocks": [
    { "page": "index.html", "block": "blocks-ea/ea-cards4.html",
      "position": "before-footer" }
] }
```

Posizioni: `before-footer` (default), `after-section:N`, `before-section:N`,
`end`. Il flusso completo gestisce tutto:

1. `mulan.py tag` tagga anche i file-blocco (data-i18n sui testi, attributi,
   immagini + harvest del JS inline): le stringhe entrano nel DB traduzioni;
2. `mulan_auto.py` esegue la fase `2.5 inject` tra translate e build
   (eseguibile a mano: `python tools/inject_html.py --site output`);
3. `i18n_build.py` traduce il blocco iniettato come il resto della pagina.

L'iniezione e' idempotente (marker `<!-- ea-inject:... -->`): ripetere il
flusso non duplica nulla; modificare il file del blocco e rilanciare aggiorna
la copia nella pagina. Il blocco NON appare nell'anteprima di Mobirise:
si valuta nell'anteprima del sito costruito. Per escluderlo: `--skip-inject`.

## Note e compatibilità

- le chiavi `data-i18n` esistenti sono **invariate**: il tuo JS e le tue
  traduzioni restano compatibili
- cache e `assets/i18n/*.json` usano gli stessi formati delle versioni 7-9.5
- se cambi un testo o rinomini un'immagine in Mobirise, la chiave derivata
  cambia: ri-esegui `mulan.py tag` (e poi `translate`) e verifica il report
- dipendenza unica: `pip install beautifulsoup4`
