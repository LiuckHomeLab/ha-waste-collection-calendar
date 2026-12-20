# Waste Collection Calendar 1.5.3

- Card senza duplicazione: i tipi di rifiuto compaiono una sola volta, nella riga principale («Stasera porta fuori: 🍌 Umido 📄 Carta»).
- La chip dice solo lo stato: «Da confermare fuori», «✓ Fuori confermato dalle 21:42», «Bidone rientrato».
- Un tipo viene nominato nella chip solo quando è un sottoinsieme da distinguere, es. «✓ Fuori · da rientrare solo 🍌 Umido» quando la carta (sacchetto) non rientra.
- Pulsanti Segna fuori / Segna rientrato / Annulla, prossima raccolta e ora di conferma invariati.
- Compatibilità invariata: domain, entity_id, unique_id, servizi, tipo card e configurazioni esistenti non cambiano.
