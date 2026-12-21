# Waste Collection Calendar 1.6.0

- Card: nuovo tipo `custom:waste-collection-calendar-card`, in linea con il nome dell'integrazione. Nel selettore card di Lovelace compare solo **Waste Collection Calendar**, con anteprima dal vivo.
- Il vecchio tipo `custom:serit-rifiuti-card` resta supportato come alias: le dashboard esistenti continuano a funzionare senza modifiche.
- Editor visivo della card: sensore rifiuti e titolo si scelgono dall'interfaccia (sensore vuoto = trovato automaticamente, titolo vuoto = «Raccolta differenziata»). Le altre opzioni YAML esistenti non vengono toccate.
- Aggiungendo la card dal selettore, se il sensore rifiuti è già presente viene scelto automaticamente (con prossima raccolta e bidone della stessa configurazione), così l'anteprima mostra subito i dati reali.
- Nessun cambiamento a domain, entity_id, servizi o comportamento della card.
