# Waste Collection Calendar 1.8.1

- Card allineata al design system Habix: raggio card/modale 18 px,
  superfici e bordi di fallback nella palette neutra Home
  (`#1B1C1E` / `#232527`, bordo bianco 9%), stati ok/attenzione
  nei colori Habix (`#34D399` / `#FBBF24`) come tinte pill.
- Via il gradiente saturo `#0091C9 → #673AB7` dall'icona bidone
  nella modale: stessi tratti e coperchio giallo, gradiente sobrio
  petrolio → viola spento. Colori di tipi rifiuto, pannolini ed
  ecocentro invariati.
- Le superfici restano governate dal tema Home Assistant
  (`--card-background-color` ecc.): nessun fondo scuro forzato,
  tema chiaro non rotto. Input editor raggio 12 px con focus
  `#4A7D8F`.
- Nessuna modifica a layout, testi, logica, notifiche o
  configurazione. Versioni allineate a 1.8.1 (manifest,
  `CARD_VERSION` backend e card).
