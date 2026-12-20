# Waste Collection Calendar 1.5.6

- La notifica serale «Stasera porta fuori» porta ora il pulsante **Segna fuori** sui telefoni con app Home Assistant, quando la raccolta richiede conferma e non è già confermata. Il pulsante conferma solo la raccolta indicata nella notifica: una notifica vecchia non conferma la raccolta successiva.
- Notifica serale e promemoria bidone condividono un tag stabile per raccolta: il promemoria sostituisce la notifica serale invece di accumularsi, e dopo la conferma — da pulsante notifica, card, pulsante entità o servizio — la notifica viene cancellata da tutti i telefoni destinatari.
- Anche il promemoria di rientro porta il pulsante **Segna rientrato**, con la stessa cancellazione sugli altri telefoni.
- Le entità `notify.*` scelte nelle opzioni vengono inviate tramite il servizio Companion dello stesso telefono quando è riconoscibile (azioni e tag non passano da `notify.send_message`); se non lo è, resta l'invio semplice senza pulsante.
- Compatibilità invariata: domain, entity_id, unique_id, servizi, tipo card e configurazioni esistenti non cambiano.
