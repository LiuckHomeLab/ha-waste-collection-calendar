# Waste Collection Calendar 1.8.6

- **La card segue il tema Habix attivo**: senza `accent_style` (o con
  `accent_style: auto`) la card riepilogo rileva la variante dal tema
  Home Assistant — prima dalla variabile CSS `--habix-accent-style`
  esposta dal tema, poi dal nome del tema attivo (`Habix Neutra` /
  `Habix Colorata`). Con qualsiasi altro tema resta lo stile classico
  invariato.
- **Habix A neutra**: stessa tile 48×48 px raggio 14 della B, ma
  sempre scura (`#232527`, o lo sfondo secondario del tema) con icona
  chiara in ogni stato; lo stato resta leggibile da chip e pulsanti
  piccoli colorati (da esporre ambra, fuori verde, ritirata blu).
  **Habix B colorata** invariata: tile per stato (neutra `#46545E`,
  da esporre ambra `#A86A08`, fuori verde `#1F6F63`, ritirata blu
  `#2F5F7F`).
- **Override esplicito**: `accent_style: neutra`, `colorata` o
  `classic` vince sempre sul tema; il vecchio `accent_style: habix`
  resta valido e vale colorata. Editor visivo aggiornato:
  *Automatico (tema) / Neutra / Colorata / Classico* — Automatico non
  scrive la chiave, gli stili espliciti (classico incluso) la salvano,
  così una card classica resta classica anche sotto tema Habix.
  Cambiando tema la card si ridisegna subito, anche a stati invariati.
- Solo card riepilogo: modale prossime raccolte, riga pannolini,
  testi, chip, azioni, entità, notifiche e configurazione
  dell'integrazione invariati.
- Versioni allineate a 1.8.6 (manifest, `CARD_VERSION` backend e
  card, risorsa con `?v=1.8.6`).
