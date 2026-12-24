# Waste Collection Calendar 1.8.5

- **Stile accenti Habix B, tile per stato** (render approvato il
  24/12/2026): con `accent_style: habix` la card riepilogo usa una
  tile 48×48 px, raggio 14, icona bianca 28 px e testi allineati
  alla stessa colonna delle altre card Home B.
- Colore tile dagli stati reali esistenti del sensore bidone:
  nessun ritiro (`nessuna_raccolta`) neutra `#46545E`; da
  esporre/da confermare (`da_confermare`) ambra `#A86A08` con chip
  avviso e pulsante **Segna fuori**; fuori (`fuori`) verde
  `#1F6F63` con chip con ora e pulsanti **Segna ritirato** /
  **Annulla** quando il ritiro è richiesto (solo **Annulla** per i
  tipi solo-fuori, come prima); ritirata/completata (`rientrato`)
  blu `#2F5F7F`.
- Senza sensore bidone classificabile (assente, non disponibile o
  `show_bidone: false`) nessuna conferma viene inventata: tile
  ambra se domani c'è una raccolta da esporre, neutra altrimenti
  (anche con sensore rifiuti assente).
- Solo card riepilogo in stile Habix B: stile classico, modale
  prossime raccolte, riga pannolini, testi, chip e azioni restano
  invariati. Nessuna modifica a entità, notifiche o configurazione
  dell'integrazione.
- Versioni allineate a 1.8.5 (manifest, `CARD_VERSION` backend e
  card, risorsa con `?v=1.8.5`).
