<p align="center">
  <img src="custom_components/serit_rifiuti/brand/logo.png" alt="Waste Collection Calendar" width="520">
</p>

# Waste Collection Calendar — integrazione Home Assistant

Calendario della raccolta rifiuti porta a porta per i comuni serviti da
**Gespa S.p.A.** — dal 1° giugno 2026 Serit è diventata Gespa — letto
automaticamente dal **PDF ufficiale** pubblicato su
[gespaspa.it/it/page/calendari](https://gespaspa.it/it/page/calendari)
(con fallback alla vecchia pagina
[serit.info/calendari](https://www.serit.info/calendari/)).

> **Aggiornamento dai nomi precedenti Serit/Gespa Rifiuti:** domain (`serit_rifiuti`), entity_id,
> unique_id, servizi, endpoint ICS e configurazioni esistenti **non
> cambiano**: cambia solo il nome visualizzato. Non serve riconfigurare
> nulla.

Niente più eventi inseriti a mano in un calendario: l'integrazione scarica
il PDF dell'anno corrente, lo interpreta e crea sensori e calendario con
le raccolte della tua zona — **inclusi spostamenti festivi e potenziamenti
stagionali**, perché legge le date reali stampate sul calendario, non uno
schema settimanale approssimato.

> **Tutti i comuni serviti da Gespa (ex Serit)** sono supportati: l'elenco
> dei calendari viene letto dai siti Gespa/Serit in configurazione, incluso
> **Valeggio sul Mincio**, il cui PDF ha un layout diverso (13 pagine,
> una per mese) gestito da un parser dedicato.

## Entità create

| Entità | Descrizione |
|---|---|
| `sensor.rifiuti_oggi` | Numero di tipi raccolti oggi; attributo `rifiuti` con la lista (es. `["secco", "umido"]`) |
| `sensor.rifiuti_domani` | Come sopra, per domani — pensato per la notifica serale "porta fuori" |
| `sensor.prossima_raccolta_rifiuti` | Data della prossima raccolta (da domani in poi), con attributi `rifiuti`, `giorni`, `prossime_raccolte` (le prossime 8) e `calendario_fino_a` |
| `calendar.raccolta_rifiuti` | Un evento giornaliero per ogni giorno di raccolta: titolo con i tipi (es. *Plastica + Carta*), descrizione con tipi da portare fuori e comune/zona |
| `button.rifiuti_invia_notifica` | Invia subito la notifica per domani (prova) |
| `sensor.bidone_raccolta` | Conferma bidone: `da_confermare` / `fuori` / `rientrato` / `nessuna_raccolta`, con attributi data, tipi, azione richiesta e orari di conferma |
| `binary_sensor.bidone_fuori` | Acceso quando il bidone della raccolta corrente è confermato fuori |
| `button.bidone_segna_fuori` / `button.bidone_segna_rientrato` / `button.bidone_annulla_conferma` | Segnano il bidone fuori, ritirato, o annullano la conferma |
| `button.pannolini_segna_fuori` / `button.pannolini_annulla_conferma` | Solo con opzione pannolini attiva: conferma separata del sacco pannolini (attributi `pannolini_*` su `sensor.bidone_raccolta`) |

I tipi di rifiuto sono esposti in minuscolo: `secco`, `umido`, `carta`,
`plastica` (plastica e lattine sono un'unica raccolta), `verde`, `vetro`.

## Installazione

### Marketplace (repository personalizzato)

Su Home Assistant 2026.11 o successivo (HACS e' diventato Marketplace):

1. Impostazioni → **Marketplace** → **Aggiungi da link** → inserisci
   `LiuckHomeLab/ha-waste-collection-calendar` e conferma (serve collegare GitHub).
2. Installa **Waste Collection Calendar** e riavvia Home Assistant.

Su versioni precedenti, con HACS: menu ⋮ → **Repository personalizzati**
→ aggiungi l'URL di questo repository, categoria **Integrazione**.

### Manuale

1. Copia la cartella `custom_components/serit_rifiuti` nella cartella
   `custom_components` della tua configurazione Home Assistant.
2. Riavvia Home Assistant.

## Configurazione

Impostazioni → Dispositivi e servizi → **Aggiungi integrazione** →
**Waste Collection Calendar**:

- **Calendario**: scegli il tuo comune (e la zona, se il comune ha
  calendari separati per zona) dall'elenco letto dai siti Gespa/Serit.
- **Zona**: se il calendario scelto contiene due zone in un unico PDF
  (es. Mozzecane Zona A/B, San Bonifacio Zona Blu/Rossa), l'integrazione
  ti chiede quale e' la tua.
- **URL PDF calendario** (opzionale): lascia vuoto per la ricerca
  automatica del PDF dell'anno corrente sul sito Gespa. Compilalo solo
  se vuoi forzare un PDF specifico.

Al salvataggio l'integrazione scarica e verifica subito il PDF: se non è
leggibile, la configurazione viene rifiutata con un errore chiaro.

### Notifica serale integrata

Nel secondo passo della configurazione (e poi in qualsiasi momento da
**Configura → Notifica serale** sull'integrazione, senza dover
riselezionare calendario e zona) puoi attivare la notifica serale:

- **Orario di invio** configurabile (predefinito 20:00, invariato per
  chi già usa l'integrazione);
- **Destinatari**: una o più entità `notify.*` (es. i telefoni con
  l'app Home Assistant);
- **Avvisa anche se domani non c'è ritiro**: se disattivato, la
  notifica parte solo le sere prima di una raccolta.
- **Avvisa se cambia il PDF ufficiale**: vedi sotto.

Il messaggio è del tipo *"Stasera porta fuori: 🗑️ Secco 🍌 Umido"*.
Con il pulsante `button.rifiuti_invia_notifica` puoi provarla subito.
Se la raccolta richiede conferma fuori e non è già confermata, sui
telefoni con app Home Assistant la notifica porta il pulsante
**Segna fuori**: toccandolo si conferma quella raccolta e la stessa
notifica viene cancellata anche dagli altri telefoni destinatari.

### Conferma bidone fuori / ritirato

Lo stato del bidone è tenuto per raccolta e sopravvive ai riavvii:
la sera prima (o la mattina del ritiro) è `da_confermare`, con
`button.bidone_segna_fuori` (o il servizio
`serit_rifiuti.segna_bidone_fuori`) diventa `fuori`, dopo il ritiro
`button.bidone_segna_rientrato` lo chiude come `rientrato`.
`button.bidone_annulla_conferma` annulla una conferma sbagliata.
In interfaccia si legge **ritirato/da ritirare**; per compatibilità
con le automazioni esistenti restano invariati entity_id, stato
interno `rientrato` e servizio legacy
`serit_rifiuti.segna_bidone_rientrato` (nuovo alias:
`serit_rifiuti.segna_bidone_ritirato`; nuovi attributi
`rifiuti_ritiro`/`tipi_ritiro`/`ritirato_il` accanto ai legacy
`*_rientro`).

Da **Configura → Conferma bidone** si scelgono separatamente i
**tipi da confermare fuori** e i **tipi da ritirare il giorno
dopo**. Default fuori: **tutti i tipi** (anche sacchetti e
fasci); default ritiro: **secco, umido e vetro**. Un tipo solo-fuori,
per esempio un sacchetto di plastica, non genera stato, pulsante o
promemoria di ritiro: il giorno dopo non c'è nulla da ritirare.
Entrambe le selezioni si possono ridurre o svuotare del tutto.
Esempio: fuori tutti, ritiro solo umido. La notifica serale generale
resta per tutti i tipi raccolti. Le configurazioni precedenti con una
sola lista la usano per entrambe le direzioni finché non vengono
salvate le nuove opzioni.

- **Reset automatico**: una raccolta mai confermata si azzera il
  giorno dopo; un bidone fuori mai ritirato resta da ritirare per
  i giorni di grazia configurati (predefinito 2), poi si azzera da
  solo senza bloccare i cicli successivi.
- **Promemoria opzionali** da **Configura → Conferma bidone**:
  avviso la sera prima se la raccolta non risulta fuori entro l'orario
  scelto (proposto 21:30, con recupero una volta la mattina del
  ritiro se Home Assistant era spento) e avviso il giorno del ritiro
  se il bidone da ritirare non risulta ritirato entro l'orario scelto (proposto 19:00,
  ripetuto una volta al giorno finché resta fuori). Disattivati e
  **senza destinatari di default**: vanno attivati e i destinatari
  `notify.*` scelti esplicitamente. Anche questi promemoria portano
  il pulsante di conferma (**Segna fuori** / **Segna ritirato**) e
  riusano il tag della notifica serale, sostituendola.
- In plancia la conferma è integrata nella card Waste Collection Calendar inclusa
  (chip di stato e pulsanti *Segna fuori* / *Segna ritirato* /
  *Annulla*); i tre pulsanti restano comunque utilizzabili in una card
  entità standard o nelle automazioni.

### 👶 Pannolini (opzionale)

Da **Configura → Pannolini** (o dalla pagina Rifiuti di Habix Home
Suite) si attiva un promemoria extra per il sacco dei pannolini.
**Spento di default** e senza raccolte preselezionate: chi non ne ha
bisogno non vede nulla, né in card né in notifica. Chi lo accende
sceglie **con quali raccolte** può metterli fuori — le regole
cambiano da comune a comune (a Mozzecane, per esempio, con secco
oppure umido; altrove può servire un sacco dedicato in giorni
diversi), quindi verifica sul calendario ufficiale. Si può aggiungere
una **nota sul sacco** facoltativa, mostrata in card e notifica.

Nei giorni ammessi i pannolini compaiono nella notifica serale, nel
promemoria «non confermato» (solo se non confermati), come riga
dedicata nella card e con 👶 nella modale delle prossime raccolte.
La **conferma «fuori» è separata dai bidoni** (disattivabile): puoi
segnare fuori i bidoni e non i pannolini, o viceversa, da card,
notifica, pulsanti o servizi `serit_rifiuti.segna_pannolini_fuori` /
`annulla_conferma_pannolini`. Nessun promemoria di ritiro: è un sacco.

### 🏭 Ecocentro (orari)

Da **Configura → Ecocentro** (o dalla pagina Rifiuti di Habix Home
Suite) gli orari possono essere **automatici**, letti dall'ultima
pagina del PDF già scaricato per le raccolte, oppure **manuali**
(esempio: `Mar, Gio 14:00-17:00; Sab 09:00-12:00, 14:00-17:00`).
Il manuale vince sempre e non viene sovrascritto dai refresh.

Gli orari non compaiono nella card quotidiana: stanno solo in fondo
alla modale delle prossime raccolte (pressione lunga), in una sezione
collassabile chiusa di default, con stato aperto/chiuso, stagioni,
note e fonte PDF. Se il PDF contiene più centri, il principale
configurato sta in testa. Se il formato non è riconosciuto con
certezza restano gli ultimi orari validi e compare un avviso in
Repairs; senza orari validi la sezione non compare. Le chiusure
straordinarie non presenti nel PDF restano da verificare alla fonte.

### Avviso cambiamenti del PDF ufficiale

A ogni controllo (ogni 12 ore) il nuovo PDF viene confrontato con
l'ultimo calendario in cache, per la sola zona configurata e solo
sulle date da oggi in poi presenti in entrambi. Se qualche raccolta
futura è cambiata — ritiro spostato, aggiunto o tolto — arriva un
avviso **♻️ Calendario rifiuti aggiornato** con l'elenco delle
differenze (data, prima → ora): sul telefono ai destinatari già
configurati per notifica serale e/o promemoria bidone, e in Home
Assistant come notifica persistente con l'elenco completo e il link
al PDF ufficiale.

Niente falsi positivi: il primo download non avvisa (nessuna base di
confronto); un PDF rigenerato con logo, contatti o metadati diversi
ma stesse raccolte non avvisa; a cavallo d'anno i mesi nuovi del
calendario successivo non sono "cambiamenti" — conta solo se gennaio
differisce dall'anteprima già pubblicata nel PDF dell'anno prima.
L'avviso resta pendente finché non viene consegnato, così un riavvio
o un invio fallito non lo perdono e non si ripete a ogni controllo.
Si può disattivare da **Configura → Notifica serale → Avvisa se
cambia il PDF ufficiale** (attivo di default, anche per le
configurazioni esistenti).

### Export calendario ICS

Il calendario delle raccolte si può esportare in formato ICS
(eventi giornalieri con tipi di rifiuto, comune e zona; UID stabili,
quindi riesportando non si creano duplicati):

- **Download autenticato**: apri da browser con login Home Assistant
  `/api/serit_rifiuti/<entry_id>/calendario.ics` — il percorso esatto
  è nell'attributo `url_export_ics` di `calendar.raccolta_rifiuti`.
  Con una sola configurazione funziona anche
  `/api/serit_rifiuti/calendario.ics`. Parametri opzionali:
  `?giorni_passati=30&giorni_futuri=400`.
- **Servizio** `serit_rifiuti.esporta_calendario_ics`: restituisce
  nome file, numero eventi, URL e testo ICS come risposta, per
  automazioni e script.

Il file è generato al volo dai dati correnti e **non** viene scritto
in `www/` (sarebbe pubblico senza login): per questo i calendari
esterni che accettano solo URL pubblici senza credenziali non
possono abbonarsi direttamente — si scarica l'ICS e lo si importa,
oppure lo si rigenera con il servizio. Gli eventi sono giornalieri
(`VALUE=DATE`, fine il giorno dopo esclusa), quindi non si spostano
con fuso orario e ora legale; il fuso di Home Assistant è dichiarato
nel file (`X-WR-TIMEZONE`) con suggerimento di aggiornamento ogni
12 ore per i client in abbonamento.

## Come funziona

- Ogni 12 ore l'integrazione controlla la pagina calendari di Gespa
  (fallback: vecchia pagina Serit),
  scarica il PDF più recente del calendario scelto e lo interpreta in
  base alla posizione del testo, rilevando automaticamente le colonne
  zona stampate sul PDF (Zona A/B, Blu/Rossa, o zona unica).
- Il risultato viene **validato** confrontando il nome del giorno
  stampato con il calendario reale, l'anno completo e la zona
  configurata. Sono supportati il vecchio template Serit, il formato
  Valeggio e il **nuovo template Gespa 2027** (titolo "MESE ANNO",
  righe numero+giorno): logo, nome e contatti cambiati non rompono il
  parser. Se un futuro layout non viene riconosciuto, l'integrazione
  crea una segnalazione in **Repairs** e continua a usare l'ultimo
  calendario valido in cache, invece di mostrare date sbagliate o
  perdere il calendario.
- I dati parsati sono salvati in cache: a cavallo d'anno, quando esce
  il nuovo calendario, i giorni residui dell'anno vecchio restano
  disponibili, e senza connessione le entità continuano a funzionare
  con gli ultimi dati noti.

## Card Lovelace inclusa

L'integrazione registra automaticamente la card **Waste Collection Calendar**,
disponibile nel selettore card di Lovelace. Mostra cosa portare fuori
stasera, quando diversa da domani la prossima raccolta e la conferma
bidone fuori/ritirato. **Tenendo premuta la card** si apre una modale
con le prossime raccolte, raggruppate per settimana e con lo stato di
conferma della prima:

- **Bidone <tipo> da confermare fuori** (chip di avviso, solo per i
  tipi configurati con bidone) con pulsante
  *Segna fuori* la sera prima o la mattina del ritiro;
- **Bidone <tipo> fuori dalle HH:MM** (chip verde) con pulsanti
  *Segna ritirato* e *Annulla* dopo la conferma;
- **Bidone ritirato** (chip neutra, nessun pulsante) a ciclo chiuso.

La card trova da sola sensori e pulsanti dell'integrazione, anche con
prefisso dispositivo; se il sensore bidone manca mostra solo la
raccolta, senza chip né pulsanti, e se mancano i pulsanti usa i
servizi `serit_rifiuti.segna_bidone_fuori` / `segna_bidone_rientrato`
/ `annulla_conferma_bidone`.

Dall'editor visivo della card si scelgono sensore rifiuti e titolo
(lasciandoli vuoti valgono la ricerca automatica e il titolo
«Raccolta differenziata»); in YAML restano disponibili anche le
altre opzioni:

```yaml
type: custom:waste-collection-calendar-card
# il vecchio type custom:serit-rifiuti-card resta supportato come alias
# entity: sensor.rifiuti_domani                 # opzionale
# entity_next: sensor.prossima_raccolta_rifiuti # opzionale
# entity_bidone: sensor.bidone_raccolta         # opzionale
# button_fuori: button.bidone_segna_fuori          # opzionale
# button_ritirato: button.bidone_segna_rientrato  # opzionale (button_rientrato legacy)
# button_annulla: button.bidone_annulla_conferma   # opzionale
# show_bidone: true   # opzionale, false nasconde chip e pulsanti bidone
# title: Raccolta differenziata                 # opzionale
```

## Esempio: notifica con automazione (alternativa)

```yaml
automation:
  - alias: "Promemoria rifiuti domani"
    trigger:
      - trigger: time
        at: "20:00:00"
    condition:
      - condition: numeric_state
        entity_id: sensor.rifiuti_domani
        above: 0
    action:
      - action: notify.mobile_app_telefono
        data:
          title: "♻️ Raccolta differenziata"
          message: >
            {% set icone = {"plastica":"🧴","carta":"📄","vetro":"🍾",
                            "umido":"🍌","verde":"🌿","secco":"🗑️"} %}
            Stasera porta fuori:
            {% for r in state_attr('sensor.rifiuti_domani','rifiuti') %}
            {{ icone.get(r, '🗑️') }} {{ r | capitalize }}
            {% endfor %}
```

## Limitazioni

- Il parser è tarato sui layout Serit/Gespa (2 pagine per mese,
  una o due colonne zona; Valeggio sul Mincio: 1 pagina per mese). Se il
  layout cambia, serve un aggiornamento dell'integrazione: la
  validazione interna lo rileva e lo segnala.
- La raccolta ingombranti su prenotazione non è inclusa.
- L'export ICS richiede l'autenticazione Home Assistant: niente
  abbonamento diretto da calendari esterni con soli URL pubblici
  (vedi sopra). Gli eventi ICS non hanno un promemoria incorporato:
  per gli avvisi usa la notifica serale e i promemoria bidone.
- Progetto non ufficiale, non affiliato a Gespa, Serit o ai comuni serviti.
  In caso di dubbio fa fede il calendario cartaceo/PDF ufficiale.
