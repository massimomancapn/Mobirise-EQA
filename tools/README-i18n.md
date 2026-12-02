# Pipeline i18n per il sito Mobirise (Equal Arts)

Genera **pagine statiche per lingua** a postproduzione, invece di tradurre
al volo con JavaScript: meglio per SEO, nessun flash di contenuto, link
condivisibili per lingua, `hreflang` corretto.

```
project.mobirise ──i18n_scan.py──▶ i18n-sources.json + i18n-images.json
                                        │
                        (il tuo script Python di traduzione riempie)
                                        ▼
                              translations.json
                                        │
Mobirise "Publish" ──▶ cartella pubblicata ──i18n_build.py──▶ sito multilingua
                                        ▲
                              i18n-images.json (varianti immagine per lingua)
```

## 1. Estrarre le stringhe (dopo ogni modifica fatta in Mobirise)

```bash
pip install beautifulsoup4
python tools/i18n_scan.py project.mobirise
```

Produce:

- `i18n-sources.json` — inventario di tutte le stringhe traducibili:
  chiavi `data-i18n` già presenti nel progetto (messe dallo script di
  tagging) + chiavi sintetiche `auto_...` per i testi reali non taggati
  (es. messaggi di feedback dei form). Include `pagetitle_*` e
  `metadescr_*` per `<title>` e meta description.
- `i18n-images.json` — manifesto di tutte le immagini del sito con slot
  `variants` per lingua (vuoto, da riempire).
- `i18n-report.txt` — riepilogo leggibile.

Lo script **non modifica** `project.mobirise`.

## 2. Tradurre

Il tuo script Python (quello che usa i traduttori online) deve produrre
`translations.json` in questo formato:

```json
{
  "default_lang": "it",
  "languages": ["en", "es"],
  "strings": {
    "bold_text_kick-off-meeting-ufficiale_L995_d7a2b1_BsFHr5fwP9J": {
      "source": "Kick-Off Meeting Ufficiale",
      "en": "Official Kick-Off Meeting",
      "es": "Reunión oficial de lanzamiento"
    }
  }
}
```

- le chiavi sono quelle di `i18n-sources.json` (campo `source` = testo di
  partenza, da mandare al traduttore)
- una lingua senza traduzione → resta il testo di default (fallback gratis)
- `tools/translations.example.json` mostra il formato

## 3. Immagini localizzate

In `i18n-images.json`, per ogni immagine che vuoi localizzare, riempi
`variants` con il percorso del file sorgente per lingua:

```json
{
  "key": "img_projectpathassetsimageseqartst_...",
  "src": "assets/images/eqarts-timeline-01-kickoff-1128x633.png",
  "variants": { "en": "timeline-images-en/eqarts-timeline-01-kickoff-1128x633.png" },
  "dest": "assets/images"
}
```

- i percorsi delle varianti sono relativi alla cartella del manifest
- `i18n_build.py` copia la variante nel sito pubblicato come
  `<nome>-<lingua>.<ext>` e riscrive l'`<img src>` solo nelle pagine di
  quella lingua
- le lingue senza variante continuano a usare l'immagine di default
- il campo `alts` (opzionale, `"en": "..."`) localizza anche l'attributo alt

Il flusso "genero le immagini per ogni lingua" resta esterno: lo script di
generazione legge `i18n-images.json` (elenco nomi file + lingue) e scrive i
file dove indicato in `variants`.

## 4. Costruire il sito multilingua (dopo ogni Publish di Mobirise)

```bash
python tools/i18n_build.py \
  --site <cartella-pubblicata-da-Mobirise> \
  --out  <cartella-finale> \
  --translations translations.json \
  --images i18n-images.json \
  --sources i18n-sources.json \
  --base-url https://equal-arts.eu
```

Risultato:

```
<cartella-finale>/
  index.html            ← lingua default (IT), invariata tranne hreflang
  en/index.html         ← inglese, testi + immagini sostituiti, lang="en"
  es/index.html
  assets/               ← condivisa fra tutte le lingue (niente duplicati)
```

Cosa fa la build:

1. sostituisce i testi per chiave `data-i18n`; se Mobirise avesse rimosso
   gli attributi dall'HTML pubblicato, sostituisce per **corrispondenza
   esatta del testo sorgente** (i18n-sources.json) — menu e bottoni
   coperti in entrambi i casi
2. traduce `<title>` e meta description (`pagetitle_*` / `metadescr_*`)
3. riscrive le immagini secondo il manifest
4. imposta `lang` su `<html>` di ogni pagina
5. riscrive i link interni verso `../` (assets e pagine condivise)
6. inietta i `<link rel="alternate" hreflang>` in tutte le pagine

Pubblichi il contenuto di `<cartella-finale>` al posto della cartella
pubblicata: stessa struttura, più le sottocartelle di lingua.

## 5. JavaScript residuo

Con le pagine statiche lo script runtime perde quasi tutti i compiti:

- **selettore lingua nel menù**: resta utile; ora sono semplici link
  (`/en/`, `/es/`)
- **redirect prima visita**: opzionale, una tantum, con scelta salvata in
  cookie/localStorage; non deve più riscrivere testi né immagini
- rimuovere la parte di sostituzione runtime (ora è nel HTML)

## Note

- le chiavi `data-i18n` esistenti (del tuo script di tagging) restano
  **invariate**: la pipeline non le tocca e il tuo JSON di traduzioni resta
  compatibile
- se rinomini un'immagine o cambi un testo in Mobirise, le chiavi derivate
  cambiano: ri-esegui lo scan e verifica il report
- dipendenza unica: `pip install beautifulsoup4`
