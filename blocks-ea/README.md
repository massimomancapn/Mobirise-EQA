# Blocchi custom Equal-Arts (iniezione a build-time)

Blocchi HTML da iniettare nelle pagine pubblicate **senza passare dall'editor
di Mobirise** (utile quando l'HTML block non e' disponibile o le estensioni
non applicano le modifiche).

## Come funziona

1. Il blocco e' un file HTML puro (es. `ea-cards4.html`) in questa cartella
   (o in `blocks-ea/` nella cartella progetto).
2. Un file `inject-config.json` nella **cartella progetto** elenca le iniezioni:

```json
{
  "blocks": [
    { "page": "index.html", "block": "blocks-ea/ea-cards4.html",
      "position": "before-footer" }
  ]
}
```

`position` ammette: `before-footer` (default), `after-section:N`,
`before-section:N`, `end` (fine del body; N parte da 1).

3. `mulan.py tag` tagga anche i file-blocco (chiavi data-i18n + stringhe JS)
   e li include nell'inventario: le loro traduzioni seguono il flusso normale.
4. `mulan_auto.py` esegue l'iniezione (fase `2.5 inject`) tra translate e
   build; e' anche eseguibile a mano:

```bash
python tools/inject_html.py --site output
```

L'iniezione e' idempotente: un marker commento `<!-- ea-inject:... -->`
impedisce i duplicati. Per aggiornare un blocco basta rieditare il file e
rilanciare il flusso (il vecchio marker e' rimosso prima di re-iniettare).

NOTA: il blocco non appare nell'anteprima di Mobirise (non fa parte del
progetto): si valuta nell'anteprima del sito costruito (`output-multilingua`).
