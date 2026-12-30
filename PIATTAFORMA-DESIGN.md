# Equal-Arts Platform — documento di progetto (atto fondativo)

> **Stato**: bozza di progetto, frutto del ragionamento del 2026-01-12 con
> Massimo. Questo documento è la "costituzione" del progetto ad-hoc: ogni
> decisione futura si misura contro i principi qui scritti.
>
> **In una frase**: stiamo costruendo qualcosa che assomiglia a Mobirise ma
> più versatile — editing online di default, blocchi approvati, zero database,
> e il sistema di traduzione esistente intoccabile.

---

## 1. Cos'è e cosa non è

**È** una piattaforma web dove:
- l'**admin** compone e modifica pagine online (drag & drop, stile Mobirise/WP)
  direttamente dal browser;
- gli **utenti registrati** scrivono post per il blog;
- ogni sito vive in un **repository git** (una semplice cartella, niente
  GitHub): il repository È il file di progetto;
- l'HTML pubblicato è un **artefatto rigenerabile**: si può cancellare tutto e
  ricostruire da zero dai sorgenti in qualsiasi momento;
- i pagamenti, quando serviranno, arrivano da Stripe/PayPal in modalità
  hosted-checkout, attivati dal proprietario del sito nel pannello admin.

**Non è**:
- un nuovo sistema di traduzione (quello esiste già: pipeline mulan, NON si tocca);
- un CMS generale tipo WordPress (no plugin esterni, no database);
- un editor di codice (l'utente non vede HTML: vede blocchi).

## 2. Principi fondanti (le regole che non si discutono)

1. **Sorgente vs artefatto.** L'HTML in produzione non si edita MAI a mano:
   si rigenera. La fonte di verità sono i file di progetto nel repository git
   (JSON per le pagine, Markdown per i post). Identico al rapporto che oggi
   c'è tra `project.mobirise` e `output/`.
2. **Il sistema di traduzione non si tocca.** La piattaforma non scrive tag
   `data-i18n`, non tocca `translations.json`, non modifica `mulan.py`,
   `i18n_build.py`, `project.mobirise`, `project-mulan.mobirise` né
   `output-multilingua/`. Le due fabbriche si parlano solo attraverso
   **una cartella di file HTML in lingua sorgente** (vedi §6).
3. **Blocchi approvati, e solo quelli.** La palette dell'editor contiene solo
   blocchi condivisi dall'asset comune (`blocks-ea/` in Mobirise-EQA). Un
   blocco nuovo entra in palette solo dopo approvazione e testing nel sito
   reale.
4. **Zero database.** Utenti, pagine, post, configurazione, ordini: tutto
   file. Il versioning lo fa git; il rollback è un checkout + rigenerazione.
5. **Repository git semplici, uno per sito.** Il server committa da solo a
   ogni salvataggio. Cronologia completa, rollback a qualsiasi versione,
   nessun servizio esterno richiesto.
6. **Sicurezza per default.** Segreti solo server-side, chiavi mai nei
   sorgenti, ruoli rigidi, webhook firmati, HTTPS.

## 3. Stack

| Livello | Tecnologia | Note |
|---|---|---|
| Editor (browser) | **React + Vite, Bootstrap 5, GrapesJS** | compilato una volta, pubblicato statico; l'hosting non sa nemmeno che è React |
| Backend | **Python (Flask)** | il piano iFastNet Ultimate supporta Python via cPanel "Setup Python App" |
| Storage | **file + repository git** (uno per sito) | JSON, Markdown, assets |
| Pubblicazione | build → HTML statico nella root del sito | niente FTP: il server scrive sul posto |
| Traduzione | pipeline esistente (mulan & c.) | via contratto cartella HTML, §6 |
| Hosting | iFastNet Ultimate (SSH, git, Python, cron, email, PHP 8) | provider-simili ok: lo stack gira su qualunque host con Python o, in variante PHP, ovunque |

**Prestazioni**: i visitatori ricevono HTML statico (massimo ottenibile). Il
backend lavora solo per admin/azioni: carico di poche richieste al secondo,
Python è sovradimensionato di 1000 volte. "Massime prestazioni" qui è una
scelta di architettura, non di linguaggio.

## 4. Il formato di progetto ("il nostro project.mobirise")

Il concetto di `project.mobirise` — un file che contiene tutto e rigenera il
sito — si realizza così, scegliendo il formato più comodo invece di copiarne
la struttura:

| Contenuto | Formato | Perché |
|---|---|---|
| Pagina composta | **1 file JSON per pagina** (formato progetto GrapesJS) | è il formato nativo dell'editor: riapribile, modificabile, rigenerabile all'infinito; un file per pagina rende la cronologia git leggibile |
| Post del blog | **Markdown con front-matter** (autore, data, stato bozza/pubblicato) | scrivere un post = testo, non layout; il blocco di presentazione lo fa la piattaforma |
| Utenti e ruoli | `users.json` (password con `password_hash`, mai in chiaro) | niente DB; FUORI dal web-root e MAI committato nel repo del sito |
| Configurazione sito | `config.json` (lingue, menu, tema) | |
| Segreti (chiavi pagamenti) | `config/pagamenti.json` fuori web-root, mai nel repository | §8 |
| Immagini/media | `assets/` nel repository | everything-in-repo: il sito si rigenera da zero anche con i media |

```
repo-del-sito/
├── pagine/chi-siamo.json        ← progetto GrapesJS (sorgente pagina)
├── post/2026-01-lancio.md       ← sorgente post
├── assets/                      ← media caricati dagli utenti
├── config.json
└── pubblico/                    ← HTML generato (artefatto: cancellabile)
```

**Regenerazione da zero**: cancellare `pubblico/` → eseguire la build → il
sito torna identico. Modificare un blocco approvato → rigenerare → tutte le
pagine che lo usano sono corrette, contenuti intatti.

## 5. Modello di editing: cosa è modificabile e cosa no

Filosofia inversa a Mobirise: **l'editing online è di default**; si
specificano (e si tengono poche) le parti NON modificabili. La lista dei
"non modificabili" è chiara, corta e dichiarata:

**Non modificabile (dichiarato per ogni blocco):**
- la **struttura** del blocco approvato (numero di card, colonne, componenti
  interni, CSS del blocco);
- le parti marcate "di sistema" (script del blocco, attributi tecnici).

**Modificabile (il resto, che è la maggioranza):**
- testi, immagini, link, colori-wrapper, icone: esposti come **tratti**
  (traits) del blocco — il modello già verificato nel PoC;
- **l'admin** può: creare/riordinare/eliminare pagine, comporre con tutti i
  blocchi, modificare testi ovunque, gestire utenti, pubblicare;
- **l'utente registrato** può: scrivere/proporre post del blog (editor di
  testo, non drag & drop). I post passano dallo stato `bozza` a `pubblicato`
  (approvazione admin o regola configurabile).

Ogni blocco dichiara nel suo manifest: struttura bloccata + elenco tratti
editabili. L'editor mostra i tratti come pannelli semplici (titolo, testo,
link, colore) — mai codice.

## 6. Il contratto con il sistema di traduzione (mulan & c. — INTATTO)

Le due fabbriche non condividono codice né stato. Il contratto è una
**cartella di file HTML in lingua sorgente**:

```
piattaforma (fabbrica di contenuti)                    pipeline mulan (INTATTA)
build → pagine HTML en-GB  ──▶  cartella d'ingresso  ──▶  tag → translate → build
 (stessa cartella dove oggi finisce il publish Mobirise)      ↓
                                                        output-multilingua
```

Convenzioni che la piattaforma rispetta (il "protocollo", 4 righe):
1. HTML in **lingua sorgente** (en-GB, come il sito);
2. **percorsi asset** nello stile del publish Mobirise (root-relative);
3. **classi CSS univoche** per blocco (`.ea-*`, standard già in uso);
4. la piattaforma **non scrive mai** `data-i18n`: i tag li aggiunge il tagger.

Con queste regole, le pagine della piattaforma attraversano la pipeline
esattamente come le pagine Mobirise, senza cambiare **nulla** in mulan & c.
L'aggancio è **opzionale e posteriore**: la piattaforma nasce monolingua
(pubblica in `/blog/`), e il giorno in cui serve la multilingua si "accende"
il contratto scrivendo le pagine nella cartella d'ingresso. Due fonti di
verità restano coesistenti: `project.mobirise` (design, tuo PC) e il
repository git del sito (contenuti, piattaforma).

## 7. Architettura della piattaforma (ad-hoc, progetto separato)

```
[Browser]  React app (dashboard, login) + GrapesJS (canvas editor)
     │ HTTPS, API JSON
     ▼
[Backend Flask su cPanel "Setup Python App"]
     ├── auth: sessioni, users.json (password_hash), ruoli user/admin
     ├── pagine: GET/POST JSON nel repo git + commit a ogni salvataggio
     ├── pubblica: scrive HTML statico → root del sito (o /blog/)
     ├── build: rigenera public/ dai sorgenti (comando o cron)
     └── (fase blog) post: Markdown, stati, email di conferma
     ▼
[repo git del sito — cartella, niente GitHub]
```

Il codice della piattaforma vivrà in un **progetto ad-hoc separato** (cicli di
vita diversi da Mobirise-EQA). Restano in Mobirise-EQA: i **blocchi approvati**
(`blocks-ea/`, asset condiviso) e il **PoC** (`poc/grapesjs-poc.html`).

## 8. Sicurezza

- **Segreti solo server-side**: chiavi segrete Stripe/PayPal mai nel browser,
  mai nei sorgenti, mai nel repository; mostrate mascherate nel pannello.
- **Pagamenti hosted-checkout** (fase 2): il cliente paga su Stripe/PayPal;
  il server riceve solo webhook **firmati**. Nessun dato carta tocca la
  piattaforma (niente PCI).
- **Attivazione pagamenti dal proprietario**: pagina admin "Pagamenti" con
  chiave pubblica (ok nel front-end), chiave segreta (solo server), webhook
  secret, valuta/paese; pulsante "prova connessione" in modalità test prima
  del live.
- **Admin**: HTTPS (SSL incluso nel piano), sessioni sicure, rate-limit login,
  ruoli rigidi (solo `admin` tocca pagamenti/utenti/impostazioni).
- **users.json e segreti fuori dal web-root** (o `.htaccess` deny), mai
  committati.

## 9. Roadmap

| Fase | Contenuto | Note |
|---|---|---|
| **F0 — PoC** ✅ | editor GrapesJS con palette blocchi EA, persistenza locale | fatto: `poc/grapesjs-poc.html` |
| **F1 — MVP** | login/ruoli, pagine JSON su repo git, editor con blocchi EA, pubblicazione HTML statico | lo scheletro backend esiste come commit orfano (`94f1b3cf`), da riprendere nel progetto ad-hoc |
| **F2 — Blog** | post Markdown, bozza→pubblicato, email conferma, notifiche | |
| **F3 — Aggancio i18n** | la build della piattaforma scrive nella cartella d'ingresso del flusso | zero modifiche a mulan & c. |
| **F4 — E-commerce** | catalogo (`prodotti.json`), carrello (localStorage), Stripe Checkout, webhook, email ordine | coppia blocco+API, §8 |
| **F5 — Extra** | chat (Tawk/Crisp), feed social, embed | chat fatta in casa NO (no websocket su shared hosting) |

## 10. Limiti e rischi noti (onesti)

- Hosting condiviso: niente websocket/long-running → chat di terze parti;
  Python via Passenger/WSGI: app piccole e robuste, niente processi lunghi.
- Cronologia "infinita" del blog: dimensioni repo sotto controllo (media
  comprimibili, storico git efficiente).
- Dipendenza da cPanel "Setup Python App": se cPanel Python desse grattacapi,
  l'API JSON permette di cambiare motore backend (variante PHP) senza toccare
  il frontend né il contratto con la pipeline.
- Il proprietario deve aprire e gestire LUI l'account Stripe/PayPal (KYC,
  IBAN): la piattaforma offre solo il pannello di attivazione.
