# Waste Collection Calendar 1.8.2

- **Backend `phone_api` per il widget raccolta Habix Home**:
  oggetto in `hass.data["serit_rifiuti"]["phone_api"]` con
  `async_summary(user_id)`, `async_mark_out(user_id)` e
  `async_mark_returned(user_id)`, solo in processo (nessun nuovo
  servizio o websocket). Con più configurazioni vale l'ultima
  entry; allo scarico ripunta all'ultima rimasta o sparisce con
  l'ultima entry.
- Riassunto JSON-serializzabile: `available`, `configured`,
  `next` con `date`, `label` italiana, `types`
  (`id`/`name`/`color`/`icon`, icone esistenti e colori per tipo),
  `diapers`, `state`
  (`da_mettere_fuori`/`fuori`/`ritirato`/`nessuna`),
  `can_mark_out`, `can_mark_returned`, più `updated_at`
  dell'ultimo aggiornamento calendario riuscito.
- Azioni idempotenti e verificate sull'esito persistito, con la
  stessa logica di card/sensore/notifiche: Segna fuori solo alla
  vigilia o il giorno della raccolta, Segna ritirato solo dopo il
  ritiro ed entro i giorni di grazia e solo per tipi da ritirare.
  Azione non coerente: `ValueError` in italiano, stato invariato.
  Niente ecocentri nel widget; conferma pannolini separata dai
  bidoni come in card.
- Nessuna modifica a card (solo `CARD_VERSION` allineata),
  entità, notifiche o configurazione. Versioni allineate a 1.8.2
  (manifest, `CARD_VERSION` backend e card).
