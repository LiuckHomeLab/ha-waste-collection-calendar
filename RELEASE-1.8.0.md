# Waste Collection Calendar 1.8.0

## 🏭 Orari ecocentro automatici o manuali

- Nuova sezione **Configura → Ecocentro**: origine **Automatico dal
  PDF** (default) o **Manuale**, mostra/nascondi nella modale, centro
  principale facoltativo e avviso se gli orari cambiano.
- Automatico: parsing separato della tabella orari sulla pagina
  informativa finale dello stesso PDF già scaricato, senza richieste
  extra. Riconosce tabelle complete lunedì–domenica a una colonna o
  due colonne stagionali intestate da mesi (verificato su Mozzecane
  2026: ottobre–maggio e giugno–settembre). Se la struttura è ambigua
  non inventa orari: restano gli ultimi validi in cache e compare un
  avviso non bloccante in Repairs.
- Manuale: nome, indirizzo, orari e nota; vince sempre
  sull'automatico. Formato esempio:
  `Mar, Gio 14:00-17:00; Sab 09:00-12:00, 14:00-17:00`.
- Card quotidiana invariata. Gli orari stanno solo in fondo alla
  modale delle prossime raccolte, in una sezione collassabile chiusa
  di default con stato aperto/chiuso, prossima apertura, stagioni,
  note, avviso chiusure straordinarie e fonte PDF.
- Cambio orari nel PDF notificato con vecchio → nuovo insieme
  all'avviso cambiamenti calendario, se attivo.
- Dati esposti nell'attributo `ecocentri` di
  `sensor.prossima_raccolta_rifiuti`. Configurabile anche dalla
  pagina Rifiuti di Habix Home Suite 0.3.9.
