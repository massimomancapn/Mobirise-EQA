# PoC: designer drag & drop (GrapesJS)

Proof of concept della piattaforma "stile WordPress senza database" discussa in chat.

**Come provarlo**: scaricare `grapesjs-poc.html` e aprirlo con doppio click nel
browser (serve solo Internet per i CDN, nessun server).

## Cosa dimostra

- Palette con **soli blocchi approvati Equal-Arts** (Card 4 WP, Titolo+sottotitolo, Due colonne).
- Canvas renderizzato con **Bootstrap 5** (stesso CSS del sito).
- Salvataggio automatico in **localStorage**: persistenza senza alcun database.
- **Esporta HTML** / **Scarica pagina**: l'HTML prodotto è compatibile con la
  pipeline `mulan` (tag → translate → build).
- **Salva/Carica progetto (JSON)**: nel prodotto finale questo JSON vivrà come
  file in un repo git (una pagina = un file), con cronologia e rollback via git.

## Prossimi passi (se il PoC convince)

1. Web app Python (Flask) con login/ruoli (`users.json`, password cifrate).
2. Salvataggio su repo git via GitHub API invece che localStorage.
3. Palette estesa a tutti i blocchi `blocks-ea/` + blocco "post del blog" (Markdown).
4. Blocco modifiche per l'utente finale: solo testi collegati a "traits", struttura bloccata.
5. Integrazione con la pipeline: le pagine esportate finiscono nell'output multilingua.
