# Waste Collection Calendar 1.5.4

- Pressione lunga sulla card: si apre una modale con le prossime raccolte (fino a 8), raggruppate per settimana, con sera in cui portare fuori, tipi e stato di conferma.
- La modale si chiude con ×, pulsante Chiudi o tocco fuori; il pulsante Segna fuori resta un tocco normale.
- Se il calendario dell'anno successivo non è ancora pubblicato, la modale indica fino a quando è disponibile e le raccolte seguenti compariranno automaticamente.
- `sensor.prossima_raccolta_rifiuti` espone anche `prossime_raccolte`, `calendario_fino_a`, `comune` e `zona`.
- Compatibilità invariata: domain, entity_id, unique_id, servizi, tipo card e configurazioni esistenti non cambiano.
