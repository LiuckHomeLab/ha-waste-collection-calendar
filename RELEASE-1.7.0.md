# Waste Collection Calendar 1.7.0

## 👶 Opzione pannolini (opzionale, spenta di default)

- Nuova sezione **Configura → Pannolini**: interruttore, scelta libera
  delle raccolte con cui conferire il sacco (nessuna preselezionata:
  le regole cambiano da comune a comune), nota facoltativa sul sacco e
  conferma «fuori» separata dai bidoni (disattivabile).
- Da spenta: nessuna traccia in card, modale e notifiche, nessuna
  entità in più.
- Nei giorni ammessi: riga 👶 nella notifica serale e nel promemoria
  «non confermato» (solo se non confermati, anche se i bidoni sono
  già fuori), pulsante dedicato **👶 Pannolini fuori** in notifica,
  riga pannolini in card con pulsante separato e 👶 nella modale
  delle prossime raccolte.
- Conferma da card, notifica, pulsanti
  `button.pannolini_segna_fuori` / `button.pannolini_annulla_conferma`
  o servizi `serit_rifiuti.segna_pannolini_fuori` /
  `annulla_conferma_pannolini`; stato negli attributi `pannolini_*`
  di `sensor.bidone_raccolta` e flag `pannolini` nelle
  `prossime_raccolte`. Nessun promemoria di ritiro.
- Configurabile anche dalla pagina Rifiuti di Habix Home Suite 0.3.8.
