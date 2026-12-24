<p align="center">
  <img src="custom_components/serit_rifiuti/brand/logo.png" alt="Waste Collection Calendar" width="520">
</p>

# Waste Collection Calendar — integrazione Home Assistant

Calendario della raccolta rifiuti porta a porta per i comuni serviti da
**Gespa S.p.A.** (ex Serit), letto automaticamente dal **PDF ufficiale**
pubblicato su [gespaspa.it/it/page/calendari](https://gespaspa.it/it/page/calendari)
(con fallback alla vecchia pagina [serit.info/calendari](https://www.serit.info/calendari/)).
Niente eventi inseriti a mano: l'integrazione scarica il PDF dell'anno
corrente, lo interpreta e crea sensori, calendario e card con le raccolte
della tua zona — **inclusi spostamenti festivi e potenziamenti stagionali**,
perché legge le date reali stampate sul calendario, non uno schema
settimanale approssimato.

> Tutti i comuni serviti da Gespa (ex Serit) sono supportati: l'elenco dei
> calendari viene letto dai siti Gespa/Serit in configurazione, incluso
> Valeggio sul Mincio, il cui PDF ha un layout diverso gestito da un parser
> dedicato. Domain (`serit_rifiuti`), entity_id e configurazioni esistenti
> non cambiano con il nome visualizzato.

| Card | Prossime raccolte (pressione lunga) |
|---|---|
| ![Card raccolta differenziata](docs/images/card-raccolta.png) | ![Modale prossime raccolte](docs/images/card-prossime-raccolte.png) |

*Screenshot con dati di esempio.*

## Funzioni principali

- **Sensori e calendario**: raccolte di oggi/domani, prossima raccolta con
  le prossime 8, calendario con un evento giornaliero per giorno di raccolta.
- **Notifica serale integrata** (orario e destinatari `notify.*`
  configurabili) del tipo *"Stasera porta fuori: 🗑️ Secco 🍌 Umido"*,
  con pulsante **Segna fuori** sui telefoni con app Home Assistant.
- **Conferma bidone fuori / ritirato**, persistente ai riavvii, con tipi da
  confermare e da ritirare scelti separatamente, reset automatico e
  promemoria opzionali (sera prima / giorno del ritiro).
- **👶 Pannolini (opzionale, spento di default)**: promemoria e conferma
  «fuori» separata dai bidoni, con le raccolte ammesse scelte da te e nota
  sul sacco facoltativa.
- **🏭 Ecocentro**: orari automatici dall'ultima pagina del PDF o manuali,
  mostrati solo nella sezione collassabile in fondo alla modale delle
  prossime raccolte, mai nella card quotidiana.
- **Avviso cambiamenti del PDF ufficiale**: se una raccolta futura cambia,
  arriva una notifica con le differenze (data, prima → ora) e una notifica
  persistente in Home Assistant con link al PDF.
- **Export calendario ICS** autenticato e servizio
  `serit_rifiuti.esporta_calendario_ics` (vedi sotto).
- **Card Lovelace inclusa** con editor visivo: cosa portare fuori stasera,
  conferma bidone e, tenendola premuta, modale con le prossime raccolte.

## Installazione

### Marketplace (repository personalizzato)

Su Home Assistant 2026.11 o successivo (HACS è diventato Marketplace):

1. Impostazioni → **Marketplace** → **Aggiungi da link** → inserisci
   `LiuckHomeLab/ha-waste-collection-calendar` e conferma (serve collegare GitHub).
2. Installa **Waste Collection Calendar** e riavvia Home Assistant.

Su versioni precedenti, con HACS: menu ⋮ → **Repository personalizzati** →
aggiungi l'URL di questo repository, categoria **Integrazione**.

### Manuale

1. Copia la cartella `custom_components/serit_rifiuti` nella cartella
   `custom_components` della tua configurazione Home Assistant.
2. Riavvia Home Assistant.

## Configurazione

Impostazioni → Dispositivi e servizi → **Aggiungi integrazione** →
**Waste Collection Calendar**:

- **Calendario**: scegli il tuo comune (e la zona, se il comune ha calendari
  separati per zona) dall'elenco letto dai siti Gespa/Serit.
- **Zona**: se il calendario scelto contiene due zone in un unico PDF,
  l'integrazione ti chiede quale è la tua.
- **URL PDF calendario** (opzionale): lascia vuoto per la ricerca automatica
  del PDF dell'anno corrente; compilalo solo per forzare un PDF specifico.

Al salvataggio l'integrazione scarica e verifica subito il PDF: se non è
leggibile, la configurazione viene rifiutata con un errore chiaro. Notifica
serale, conferma bidone, pannolini ed ecocentro si regolano poi da
**Configura** sull'integrazione, senza riselezionare calendario e zona.

### Card

La card si registra da sola e trova sensori e pulsanti dell'integrazione,
anche con prefisso dispositivo:

```yaml
type: custom:waste-collection-calendar-card
# il vecchio type custom:serit-rifiuti-card resta supportato come alias
# entity: sensor.rifiuti_domani                 # opzionale
# entity_next: sensor.prossima_raccolta_rifiuti # opzionale
# entity_bidone: sensor.bidone_raccolta         # opzionale
# title: Raccolta differenziata                 # opzionale
# show_bidone: true                             # opzionale
# accent_style: auto                            # opzionale, vedi sotto
```

**Stile accenti e tema Habix**: senza `accent_style` (o con
`accent_style: auto`) la card segue il tema Home Assistant attivo: con
il tema **Habix Neutra** usa la tile scura neutra (A), con **Habix
Colorata** la tile colorata per stato (B) — rileva la variante dalla
variabile CSS `--habix-accent-style` del tema o, in sua assenza, dal
nome del tema. Con qualsiasi altro tema resta lo stile classico. Per
forzare uno stile a prescindere dal tema: `accent_style: neutra`,
`accent_style: colorata` oppure `accent_style: classic` (il vecchio
`accent_style: habix` resta valido e vale colorata). La scelta è anche
nell'editor visivo della card: *Automatico (tema) / Neutra / Colorata /
Classico*.

## Entità create

| Entità | Descrizione |
|---|---|
| `sensor.rifiuti_oggi` / `sensor.rifiuti_domani` | Numero di tipi raccolti; attributo `rifiuti` con la lista (es. `["secco", "umido"]`) |
| `sensor.prossima_raccolta_rifiuti` | Data della prossima raccolta, con attributi `rifiuti`, `giorni`, `prossime_raccolte` (le prossime 8) e `calendario_fino_a` |
| `calendar.raccolta_rifiuti` | Un evento giornaliero per ogni giorno di raccolta |
| `sensor.bidone_raccolta` | Conferma bidone: `da_confermare` / `fuori` / `rientrato` / `nessuna_raccolta`, con attributi data, tipi, azione richiesta e orari |
| `binary_sensor.bidone_fuori` | Acceso quando il bidone della raccolta corrente è confermato fuori |
| `button.bidone_segna_fuori` / `button.bidone_segna_rientrato` / `button.bidone_annulla_conferma` | Segnano il bidone fuori, ritirato, o annullano la conferma |
| `button.pannolini_segna_fuori` / `button.pannolini_annulla_conferma` | Solo con opzione pannolini attiva |
| `button.rifiuti_invia_notifica` | Invia subito la notifica per domani (prova) |

I tipi di rifiuto sono esposti in minuscolo: `secco`, `umido`, `carta`,
`plastica` (plastica e lattine sono un'unica raccolta), `verde`, `vetro`.

## Dettagli utili

- **Conferma bidone**: la sera prima (o la mattina del ritiro) lo stato è
  `da_confermare`; con `button.bidone_segna_fuori` diventa `fuori`, dopo il
  ritiro `button.bidone_segna_rientrato` lo chiude. In interfaccia si legge
  **ritirato/da ritirare**; entity_id e stato interno `rientrato` restano
  invariati per compatibilità con le automazioni esistenti. Default: fuori
  tutti i tipi, ritiro solo secco/umido/vetro; entrambe le selezioni si
  possono ridurre o svuotare. Un tipo solo-fuori (es. sacchetto di plastica)
  non genera stato né promemoria di ritiro. Una raccolta mai confermata si
  azzera il giorno dopo; un bidone fuori mai ritirato resta da ritirare per
  i giorni di grazia configurati (predefinito 2).
- **Promemoria bidone** (opzionali, senza destinatari di default): avviso la
  sera prima se non risulta fuori entro l'orario scelto (proposto 21:30, con
  recupero la mattina del ritiro se Home Assistant era spento) e avviso il
  giorno del ritiro se non risulta ritirato entro l'orario scelto (proposto
  19:00, ripetuto una volta al giorno). Portano il pulsante di conferma e
  riusano il tag della notifica serale, sostituendola.
- **Pannolini**: le regole cambiano da comune a comune, verifica sul
  calendario ufficiale con quali raccolte puoi metterli fuori. Nessun
  promemoria di ritiro: è un sacco. Servizi
  `serit_rifiuti.segna_pannolini_fuori` / `annulla_conferma_pannolini`.
- **Ecocentro**: gli orari manuali (es. `Mar, Gio 14:00-17:00; Sab 09:00-12:00, 14:00-17:00`)
  vincono sempre su quelli automatici. Se il formato del PDF non è
  riconosciuto con certezza restano gli ultimi orari validi e compare un
  avviso in Repairs; senza orari validi la sezione non compare.
- **Cambiamenti PDF**: controllo ogni 12 ore, confronto sulla sola zona
  configurata e sulle date da oggi in poi. Niente falsi positivi: il primo
  download non avvisa, un PDF rigenerato con stesse raccolte non avvisa, i
  mesi nuovi del calendario successivo non sono «cambiamenti». Si disattiva
  da **Configura → Notifica serale**.
- **Export ICS**: download autenticato da
  `/api/serit_rifiuti/<entry_id>/calendario.ics` (percorso esatto
  nell'attributo `url_export_ics` di `calendar.raccolta_rifiuti`; con una
  sola configurazione anche `/api/serit_rifiuti/calendario.ics`), parametri
  opzionali `?giorni_passati=30&giorni_futuri=400`. UID stabili, eventi
  giornalieri che non si spostano con fuso orario e ora legale.
- **Come funziona**: ogni 12 ore controlla le pagine calendari Gespa/Serit,
  scarica il PDF più recente del comune/zona configurati e lo interpreta in
  base alla posizione del testo, rilevando le colonne zona stampate (zona
  unica, PDF separati per zona, oppure due zone nello stesso PDF). L'anno
  valido è quello stampato nei titoli dei mesi, non quello nel nome file:
  quando il nuovo calendario esce a dicembre (anche con nomi tipo
  `...-27.pdf`) viene unito al precedente per i giorni restanti dell'anno in
  corso. Il risultato è validato confrontando nome del giorno, anno completo
  e raccolte plausibili in ogni zona; se un layout non viene riconosciuto o
  il calendario resta fermo all'anno passato, crea una segnalazione in
  **Repairs** e continua con l'ultimo calendario valido in cache. I dati in
  cache restano disponibili a cavallo d'anno e senza connessione.

## Widget telefono Habix Home (`phone_api`)

Per il widget raccolta dell'app Habix Home, l'integrazione espone in
processo `hass.data["serit_rifiuti"]["phone_api"]` (nessun servizio o
websocket nuovo; con più configurazioni vale l'ultima). Metodi:
`async_summary(user_id)`, `async_mark_out(user_id)` e
`async_mark_returned(user_id)`. Il riassunto è JSON-serializzabile:
`available`, `configured`, `next` (`date`, `label`, `types` con
`id`/`name`/`color`/`icon`, `diapers`, `state` tra
`da_mettere_fuori`/`fuori`/`ritirato`/`nessuna`, `can_mark_out`,
`can_mark_returned`) e `updated_at`. Stato e azioni riusano la stessa
logica di card, sensore bidone e notifiche: **Segna fuori** solo alla
vigilia o il giorno della raccolta, **Segna ritirato** solo dopo il
ritiro ed entro i giorni di grazia; azioni idempotenti, un'azione non
coerente solleva `ValueError` senza cambiare lo stato. Niente
ecocentri nel widget; la conferma pannolini resta separata dai bidoni.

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

- Il parser è tarato sui layout Serit/Gespa (2 pagine per mese, una o due
  colonne zona; Valeggio sul Mincio: 1 pagina per mese). Se il layout
  cambia, serve un aggiornamento dell'integrazione: la validazione interna
  lo rileva e lo segnala.
- La raccolta ingombranti su prenotazione non è inclusa.
- L'export ICS richiede l'autenticazione Home Assistant: niente abbonamento
  diretto da calendari esterni con soli URL pubblici. Gli eventi ICS non
  hanno un promemoria incorporato.
- Le chiusure straordinarie dell'ecocentro non presenti nel PDF restano da
  verificare alla fonte.
- Progetto non ufficiale, non affiliato a Gespa, Serit o ai comuni serviti.
  In caso di dubbio fa fede il calendario cartaceo/PDF ufficiale.
