# Waste Collection Calendar 1.8.3

- **Nuovi calendari Gespa per tutti i comuni**: corretto il parsing
  del template Gespa a due zone nello stesso PDF (verificato sul
  calendario ufficiale Mozzecane Zona A/B 2027). Le intestazioni
  `ZONA A/B` stanno sotto il titolo del mese e le raccolte usano un
  corpo carattere più piccolo nelle colonne strette: ora intestazioni
  e corpo dominante vengono rilevati dalla struttura, con coerenza
  richiesta in tutti i mesi e raccolte plausibili in ogni zona.
  Nessuna scelta indovinata tra zone: se l'assegnazione è ambigua
  restano cache valida e segnalazione Repairs.
- **Anno dal contenuto, non dal nome file**: l'anno stampato nei
  titoli dei mesi vince su nome file e anno corrente. I nuovi PDF
  pubblicati a dicembre con nomi brevi tipo `mozzecane-a-b-27.pdf`
  vengono riconosciuti come 2027 e preferiti al vecchio PDF 2026
  dello stesso comune/etichetta, senza l'errore
  «il PDF dice 'venerdì', il calendario 'giovedì'».
- **Passaggio d'anno senza buchi**: quando il calendario del nuovo
  anno esce a dicembre, viene unito al precedente per i giorni
  restanti dell'anno in corso (il nuovo vince sulle sovrapposizioni);
  la cache resta comunque la base di fallback.
- **Calendario fermo all'anno passato**: se nel catalogo Gespa/Serit
  per il comune/zona configurati non c'è ancora il calendario
  dell'anno corrente, viene creata la segnalazione Repairs e restano
  in uso i dati in cache, invece di accettare in silenzio un PDF
  scaduto.
- Copertura verificata: catalogo Gespa 2027 (comuni a zona unica,
  zone in PDF separati, due zone nello stesso PDF anche con nomi
  colore, utenze domestiche/commerciali separate), PDF reale
  Mozzecane Zona A/B 2027 completo (2027-01-01–2027-12-31, Zone A e
  B validate separatamente), regressione PDF reale Serit Mozzecane
  2026 con anteprima gennaio 2027, fixture sintetica del layout a
  due zone e test di matching che non indovinano mai un'altra zona.
- Nessuna modifica a card (solo `CARD_VERSION` allineata), entità,
  notifiche o configurazione. Versioni allineate a 1.8.3
  (manifest, `CARD_VERSION` backend e card).
