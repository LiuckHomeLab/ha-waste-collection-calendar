# Waste Collection Calendar 1.5.5

- Il PDF standard viene letto fino in fondo: gennaio dell'anno successivo, stampato nell'ultima pagina (verificato sul calendario Mozzecane Zona A e B 2026, che include gennaio 2027), viene importato con le sue zone. A cavallo d'anno le raccolte di gennaio sono quindi note anche prima che il nuovo calendario venga pubblicato; quando esce, i suoi dati sostituiscono l'anteprima.
- La modale delle prossime raccolte introdotta in 1.5.4 (pressione lunga sulla card) attraversa così il cambio d'anno senza fermarsi al 31 dicembre.
- Validazione invariata e severa: sequenza reale dei giorni della settimana e zone stampate devono corrispondere, altrimenti il parser segnala l'errore e resta la cache precedente.
- Compatibilità invariata: domain, entity_id, unique_id, servizi, tipo card e configurazioni esistenti non cambiano.
