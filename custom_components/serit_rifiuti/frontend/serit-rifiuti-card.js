// Waste Collection Calendar Card — card Lovelace inclusa nell'integrazione Waste Collection Calendar.
// Mostra cosa portare fuori stasera per la raccolta di domani e, se il
// sensore bidone è presente, lo stato di conferma fuori/ritirato con i
// pulsanti per segnarlo (render approvato il 19/12/2026; chip senza
// duplicazione dei tipi, render approvato il 20/12/2026).
// Pressione lunga sulla card: modale con le prossime raccolte
// (render approvato il 20/12/2026).
// Riga pannolini opzionale (render approvato il 21/12/2026): visibile
// solo se l'opzione e' attiva e domani passa una raccolta ammessa,
// con conferma separata dai bidoni; 👶 anche nella modale.
// Ecocentro (render approvato il 21/12/2026): mai nella card
// quotidiana; sezione collassabile chiusa di default in fondo alla
// modale, orari automatici dal PDF o manuali dagli attributi.
//
// Configurazione:
//   type: custom:waste-collection-calendar-card
//   (il vecchio type custom:serit-rifiuti-card resta supportato come
//   alias per le dashboard esistenti; nel selettore card compare solo
//   il nuovo nome)
//   entity: sensor.rifiuti_domani            # opzionale
//   entity_next: sensor.prossima_raccolta_rifiuti  # opzionale
//   entity_bidone: sensor.bidone_raccolta    # opzionale
//   button_fuori: button.bidone_segna_fuori          # opzionale
//   button_ritirato: button.bidone_segna_rientrato  # opzionale (button_rientrato legacy)
//   button_annulla: button.bidone_annulla_conferma   # opzionale
//   show_bidone: true                        # opzionale, false nasconde
//                                            # chip e pulsanti bidone
//   title: Raccolta differenziata            # opzionale
//   accent_style: auto                       # opzionale: auto (o assente)
//                                            # segue il tema Habix attivo
//                                            # (Neutra A / Colorata B);
//                                            # neutra/colorata/classic
//                                            # forzano lo stile; habix e'
//                                            # l'alias legacy di colorata
//                                            # (tile 48x48, render B
//                                            # approvato il 24/12/2026)
//
// Senza entity/entity_next/entity_bidone la card usa i nomi predefiniti
// e, se non esistono, cerca automaticamente le entità dell'integrazione
// anche con prefisso dispositivo (es. sensor.raccolta_rifiuti_..._rifiuti_domani),
// come accade nelle nuove installazioni. Se il sensore bidone manca (o è
// unavailable/unknown) la card degrada alla sola vista raccolta, senza
// chip né pulsanti; se mancano i pulsanti bidone usa i servizi
// serit_rifiuti.segna_bidone_fuori / segna_bidone_ritirato /
// annulla_conferma_bidone.

const CARD_VERSION = "1.8.7";

const ICONE = {
  plastica: "🧴",
  carta: "📄",
  vetro: "🍾",
  umido: "🍌",
  verde: "🌿",
  secco: "🗑️",
  lattine: "🥫",
};

// Azione bidone -> pulsante predefinito, suffisso ricerca, servizio.
const AZIONI_BIDONE = {
  fuori: {
    label: "Segna fuori",
    classe: "primary",
    configKey: "button_fuori",
    defaultId: "button.bidone_segna_fuori",
    suffix: "_bidone_segna_fuori",
    service: "segna_bidone_fuori",
  },
  ritirato: {
    label: "Segna ritirato",
    classe: "primary",
    configKey: "button_ritirato",
    legacyConfigKey: "button_rientrato",
    defaultId: "button.bidone_segna_rientrato",
    suffix: "_bidone_segna_rientrato",
    service: "segna_bidone_ritirato",
  },
  pannolini_fuori: {
    label: "Segna fuori",
    classe: "pannolini",
    configKey: "button_pannolini_fuori",
    defaultId: "button.pannolini_segna_fuori",
    suffix: "_pannolini_segna_fuori",
    service: "segna_pannolini_fuori",
  },
  pannolini_annulla: {
    label: "✓ Fuori",
    classe: "pannolini done",
    configKey: "button_pannolini_annulla",
    defaultId: "button.pannolini_annulla_conferma",
    suffix: "_pannolini_annulla_conferma",
    service: "annulla_conferma_pannolini",
  },
  annulla: {
    label: "Annulla",
    classe: "ghost",
    configKey: "button_annulla",
    defaultId: "button.bidone_annulla_conferma",
    suffix: "_bidone_annulla_conferma",
    service: "annulla_conferma_bidone",
  },
};

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function elencoTipi(tipi) {
  return tipi
    .map((t) => `${ICONE[t] || "🗑️"} ${t.charAt(0).toUpperCase() + t.slice(1)}`)
    .join("  ");
}

// Data locale in formato ISO (YYYY-MM-DD), senza scostamenti UTC.
function isoLocale(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

function dataBreve(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("it-IT", {
    weekday: "short",
    day: "numeric",
    month: "short",
  });
}

function dataLunga(iso) {
  return new Date(`${iso}T00:00:00`).toLocaleDateString("it-IT", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });
}

function maiuscola(value) {
  return value ? value.charAt(0).toUpperCase() + value.slice(1) : value;
}

// Stile accenti risolto: "neutra" (Habix A), "colorata" (Habix B) o
// "classic". Normalizza i valori accettati in configurazione, nella
// variabile CSS del tema e nell'editor; "habix" e' l'alias legacy di
// colorata. Ritorna null per valori assenti/sconosciuti.
function normalizzaAccentStyle(value) {
  if (typeof value !== "string") return null;
  const v = value
    .trim()
    .toLowerCase()
    .replace(/^["']|["']$/g, "")
    .trim();
  if (!v) return null;
  if (v === "auto" || v === "automatico") return "auto";
  if (
    ["neutra", "neutro", "neutral", "a", "habix-neutra", "habix neutra"].includes(v)
  )
    return "neutra";
  if (
    ["colorata", "colorato", "colored", "b", "habix", "habix-colorata", "habix colorata"].includes(v)
  )
    return "colorata";
  if (["originale", "original", "habix-originale", "habix originale"].includes(v))
    return "originale";
  if (v === "classic" || v === "classico" || v === "classica")
    return "classic";
  return null;
}

// Variante dal nome del tema attivo (hass.themes.theme), fallback
// quando il tema non espone --habix-accent-style. Solo temi Habix:
// qualsiasi altro tema non cambia lo stile classico.
function accentStyleDaNomeTema(nomeTema) {
  if (typeof nomeTema !== "string") return null;
  const v = nomeTema.trim().toLowerCase();
  if (!v.includes("habix")) return null;
  if (v.includes("neutr")) return "neutra";
  if (v.includes("original")) return "originale";
  // "Habix Colorata" e, per compatibilita' con l'accent_style: habix
  // storico, un tema Habix senza variante esplicita = colorata (B).
  return "colorata";
}

class WasteCollectionCalendarCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._lastRender = "";
    this._hasActions = false;
    this._modalOpen = false;
    this._ecoOpen = new Set();
    this._pressTimer = null;
    this._pressStart = null;
  }

  static getConfigElement() {
    return document.createElement("waste-collection-calendar-card-editor");
  }

  // Configurazione proposta dal selettore card: se in Home Assistant
  // c'è già un sensore rifiuti reale lo sceglie (con prossima raccolta
  // e bidone della stessa configurazione, se presenti), così
  // l'anteprima mostra subito i dati veri. Senza sensore la card
  // resta vuota e lo cerca da sola appena l'integrazione è pronta.
  static getStubConfig(hass) {
    const states = (hass && hass.states) || {};
    const candidati = Object.keys(states)
      .filter(
        (id) =>
          id === "sensor.rifiuti_domani" || id.endsWith("_rifiuti_domani")
      )
      .sort((a, b) => {
        // Nome predefinito prima, poi sensori disponibili, poi alfabetico.
        const peso = (id) =>
          (id === "sensor.rifiuti_domani" ? 0 : 2) +
          (["unavailable", "unknown"].includes(states[id].state) ? 1 : 0);
        return peso(a) - peso(b) || a.localeCompare(b);
      });
    if (!candidati.length) return {};
    const entity = candidati[0];
    const prefix = entity
      .slice("sensor.".length, -"rifiuti_domani".length)
      .replace(/_$/, "");
    const config = { entity };
    const next = prefix
      ? `sensor.${prefix}_prossima_raccolta_rifiuti`
      : "sensor.prossima_raccolta_rifiuti";
    if (states[next]) config.entity_next = next;
    const bidone = prefix
      ? `sensor.${prefix}_bidone_raccolta`
      : "sensor.bidone_raccolta";
    if (states[bidone]) config.entity_bidone = bidone;
    return config;
  }

  setConfig(config) {
    this._config = {
      title: "Raccolta differenziata",
      show_bidone: true,
      ...config,
    };
    this._lastRender = "";
    this._render();
  }

  // Risolve un'entità: prima quella configurata, poi il nome
  // predefinito, infine qualsiasi entità dello stesso dominio con lo
  // stesso suffisso (nuove installazioni con prefisso dispositivo).
  // Con prefix (dal sensore bidone) preferisce l'entità della stessa
  // configurazione, es. button.<prefisso>_bidone_segna_fuori.
  _resolve(domain, configured, defaultId, suffix, prefix) {
    const states = this._hass.states;
    if (configured && states[configured]) return states[configured];
    if (prefix) {
      const sameEntry = `${domain}.${prefix}${suffix}`;
      if (states[sameEntry]) return states[sameEntry];
    }
    if (states[defaultId]) return states[defaultId];
    const found = Object.keys(states)
      .filter((id) => id.startsWith(`${domain}.`) && id.endsWith(suffix))
      .sort();
    return found.length ? states[found[0]] : null;
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  // Risoluzione stile accenti: un accent_style esplicito vince sempre
  // (neutra/colorata/habix/classic); assente o "auto" segue il tema:
  // prima la variabile CSS --habix-accent-style esposta dal tema
  // (letta sull'host, eredita dal tema), poi il nome del tema attivo
  // hass.themes.theme ("Habix Neutra"/"Habix Colorata"). Senza tema
  // Habix resta il classico invariato; un valore sconosciuto resta
  // classico come prima. Lo stile risolto entra nelle classi della
  // card, quindi nella firma HTML (_lastRender): cambiando tema la
  // card si ridisegna anche a stati invariati.
  _resolvedAccentStyle() {
    const raw = this._config.accent_style;
    const esplicito = normalizzaAccentStyle(raw);
    if (esplicito && esplicito !== "auto") return esplicito;
    const assente =
      raw === undefined ||
      raw === null ||
      (typeof raw === "string" && !raw.trim());
    if (!assente && esplicito !== "auto") return "classic";
    try {
      if (typeof getComputedStyle === "function") {
        const daVariabile = normalizzaAccentStyle(
          getComputedStyle(this).getPropertyValue("--habix-accent-style")
        );
        if (daVariabile && daVariabile !== "auto") return daVariabile;
      }
    } catch (err) {
      // Host non ancora nel DOM o ambiente senza CSS: si passa al
      // fallback sul nome del tema.
    }
    const nomeTema =
      this._hass && this._hass.themes && this._hass.themes.theme;
    return accentStyleDaNomeTema(nomeTema) || "classic";
  }

  getCardSize() {
    return this._hasActions ? 3 : 2;
  }

  async _azioneBidone(azione, pulsanti) {
    const spec = AZIONI_BIDONE[azione];
    if (!spec || !this._hass) return;
    pulsanti.forEach((b) => {
      b.disabled = true;
    });
    const riabilita = () =>
      pulsanti.forEach((b) => {
        if (b.isConnected) b.disabled = false;
      });
    try {
      const prefix = this._bidonePrefix || "";
      const button = this._resolve(
        "button",
        this._config[spec.configKey] ||
          (spec.legacyConfigKey && this._config[spec.legacyConfigKey]),
        spec.defaultId,
        spec.suffix,
        prefix
      );
      // Lo stato di un pulsante HA è l'ultimo tocco (unknown se mai
      // premuto): solo unavailable degrada al servizio.
      if (button && button.state !== "unavailable") {
        await this._hass.callService("button", "press", {
          entity_id: button.entity_id,
        });
      } else {
        await this._hass.callService("serit_rifiuti", spec.service, {});
      }
      // Lo stato aggiornato ridisegna la card con pulsanti nuovi; se
      // non cambia nulla, riabilita comunque dopo qualche secondo.
      setTimeout(riabilita, 4000);
    } catch (err) {
      riabilita();
    }
  }

  _openModal() {
    if (!this._modalOpen) {
      this._modalOpen = true;
      this._lastRender = "";
      this._render();
    }
  }

  _closeModal() {
    if (this._modalOpen) {
      this._modalOpen = false;
      this._ecoOpen.clear();
    this._ecoOpen = new Set();
      this._lastRender = "";
      this._render();
    }
  }

  _cancelPress() {
    if (this._pressTimer) clearTimeout(this._pressTimer);
    this._pressTimer = null;
    this._pressStart = null;
    const card = this.shadowRoot.querySelector("ha-card");
    if (card) card.classList.remove("pressing");
  }

  _bindLongPress(card) {
    if (!card) return;
    card.addEventListener("pointerdown", (event) => {
      if (event.target.closest("button") || this._modalOpen) return;
      this._pressStart = { x: event.clientX, y: event.clientY };
      card.classList.add("pressing");
      this._pressTimer = setTimeout(() => {
        this._pressTimer = null;
        card.classList.remove("pressing");
        this._openModal();
      }, 550);
    });
    card.addEventListener("pointermove", (event) => {
      if (!this._pressStart) return;
      if (
        Math.abs(event.clientX - this._pressStart.x) > 10 ||
        Math.abs(event.clientY - this._pressStart.y) > 10
      ) {
        this._cancelPress();
      }
    });
    ["pointerup", "pointercancel", "pointerleave"].forEach((name) =>
      card.addEventListener(name, () => this._cancelPress())
    );
    card.addEventListener("contextmenu", (event) => event.preventDefault());
  }


  _ecoSeason(center, date) {
    const seasons = Array.isArray(center.seasons) ? center.seasons : [];
    return seasons.find((season) =>
      (season.months || []).includes(date.getMonth() + 1)
    ) || seasons[0] || null;
  }

  _ecoSlots(center, date) {
    const season = this._ecoSeason(center, date);
    const days = ["lunedi", "martedi", "mercoledi", "giovedi", "venerdi", "sabato", "domenica"];
    return (season && season.days && season.days[days[(date.getDay() + 6) % 7]]) || [];
  }

  _ecoStatus(center, oggi) {
    const pad = (n) => String(n).padStart(2, "0");
    const now = `${pad(oggi.getHours())}:${pad(oggi.getMinutes())}`;
    const todaySlots = this._ecoSlots(center, oggi);
    for (const [start, end] of todaySlots) {
      if (now >= start && now < end) return { open: true, text: `Aperto ora · chiude ${end}` };
      if (now < start) return { open: false, text: `Chiuso ora · apre oggi ${start}` };
    }
    for (let offset = 1; offset <= 14; offset++) {
      const date = new Date(oggi);
      date.setDate(oggi.getDate() + offset);
      const slots = this._ecoSlots(center, date);
      if (slots.length) {
        const when = offset === 1 ? "domani" : maiuscola(date.toLocaleDateString("it-IT", { weekday: "long" }));
        return { open: false, text: `Chiuso oggi · riapre ${when} ${slots[0][0]}–${slots[0][1]}` };
      }
    }
    return { open: false, text: "Chiuso oggi" };
  }

  _ecoHtml(attrs, oggi) {
    const eco = attrs.ecocentri || {};
    const centers = Array.isArray(eco.centers) ? eco.centers : [];
    if (!eco.show || !centers.length) return "";
    const dayKeys = ["lunedi", "martedi", "mercoledi", "giovedi", "venerdi", "sabato", "domenica"];
    const dayLabels = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"];
    const todayIdx = (oggi.getDay() + 6) % 7;
    const sourceUrl = typeof eco.source_url === "string" && /^https?:\/\//.test(eco.source_url)
      ? eco.source_url : "";
    const updated = eco.updated_at
      ? new Date(eco.updated_at).toLocaleDateString("it-IT") : "";
    const source = eco.mode === "manual"
      ? "Orari inseriti a mano"
      : `Fonte: calendario ufficiale${eco.year ? ` ${eco.year}` : ""}${updated ? ` · aggiornato il ${updated}` : ""}${sourceUrl ? ` · <a href="${escapeHtml(sourceUrl)}" target="_blank" rel="noopener">Apri PDF</a>` : ""}`;
    return centers.map((center, index) => {
      const status = this._ecoStatus(center, oggi);
      const open = this._ecoOpen.has(index);
      const seasons = (center.seasons || []).map((season) => {
        const current = (season.months || []).includes(oggi.getMonth() + 1);
        const rows = dayKeys.map((day, dayIdx) => {
          const slots = (season.days && season.days[day]) || [];
          const value = slots.length
            ? slots.map(([a, b]) => `${a}–${b}`).join(" · ")
            : "Chiuso";
          return `<div class="ecoday${current && dayIdx === todayIdx ? " today" : ""}">
            <span>${dayLabels[dayIdx]}${current && dayIdx === todayIdx ? " · oggi" : ""}</span>
            <span class="${slots.length ? "" : "off"}">${escapeHtml(value)}</span></div>`;
        }).join("");
        return `<div class="ecoseason">${escapeHtml(season.label || "Orari")}${current ? " · in vigore ora" : ""}</div>${rows}`;
      }).join("");
      const notes = [...(center.notes || [])];
      const subtitle = [center.address, ...notes].filter(Boolean).join(" · ");
      return `<div class="eco${open ? " open" : ""}">
        <button type="button" class="ecohead" data-eco-toggle="${index}"
          aria-expanded="${open}" aria-controls="waste-eco-${index}">
          <span aria-hidden="true">🏭</span>
          <span class="ecogrow"><span class="econame">${escapeHtml(center.name || "Ecocentro")}</span>
          <span class="ecohint">${escapeHtml(status.text)} · tocca per gli orari</span></span>
          <span class="ecochev" aria-hidden="true">▸</span>
        </button>
        <div class="ecobody" id="waste-eco-${index}" ${open ? "" : "hidden"}>
          ${subtitle ? `<p class="ecosub">${escapeHtml(subtitle)}</p>` : ""}
          <span class="state ${status.open ? "ok" : "pending"}">${escapeHtml(status.text)}</span>
          <span class="state future">${eco.mode === "manual" ? "Manuale" : "Automatico da PDF"}</span>
          ${seasons}
          <div class="notice">Chiuso nelle festività infrasettimanali. Le chiusure straordinarie (lavori, Ferragosto) non sono nel PDF: verifica la fonte ufficiale.</div>
          <p class="ecosource">${source}</p>
        </div>
      </div>`;
    }).join("");
  }

  _modalHtml(nextObj, bidoneObj, statoBidone, oggi, oggiIso) {
    if (!this._modalOpen) return "";
    const attrs = (nextObj && nextObj.attributes) || {};
    let raccolte = Array.isArray(attrs.prossime_raccolte)
      ? attrs.prossime_raccolte.filter((r) => r && r.data)
      : [];
    if (!raccolte.length && nextObj && nextObj.state && attrs.rifiuti) {
      raccolte = [{ data: nextObj.state, rifiuti: attrs.rifiuti }];
    }
    const bidoneAttrs = (bidoneObj && bidoneObj.attributes) || {};
    const luogo = [bidoneAttrs.comune || attrs.comune, bidoneAttrs.zona || attrs.zona]
      .filter(Boolean)
      .join(" · ");
    const domenica = new Date(oggi);
    domenica.setDate(oggi.getDate() + ((7 - oggi.getDay()) % 7));
    const domenicaProssima = new Date(domenica);
    domenicaProssima.setDate(domenica.getDate() + 7);

    let gruppoCorrente = "";
    const eventi = raccolte.map((raccolta, index) => {
      const dataRaccolta = new Date(`${raccolta.data}T00:00:00`);
      const sera = new Date(dataRaccolta);
      sera.setDate(sera.getDate() - 1);
      const seraIso = isoLocale(sera);
      const gruppo =
        sera <= domenica
          ? "Questa settimana"
          : sera <= domenicaProssima
            ? "Settimana prossima"
            : maiuscola(
                sera.toLocaleDateString("it-IT", { month: "long", year: "numeric" })
              );
      const intestazione =
        gruppo !== gruppoCorrente
          ? `<div class="week">${escapeHtml(gruppo)}</div>`
          : "";
      gruppoCorrente = gruppo;
      const domani = new Date(oggi);
      domani.setDate(domani.getDate() + 1);
      const quandoSera =
        seraIso === oggiIso
          ? "Stasera"
          : seraIso === isoLocale(domani)
            ? "Domani sera"
            : `${maiuscola(sera.toLocaleDateString("it-IT", { weekday: "long" }))} sera`;
      let stato = "Programmata";
      let classeStato = "future";
      if (raccolta.data === bidoneAttrs.data_raccolta) {
        if (statoBidone === "da_confermare") {
          stato = "Da confermare fuori";
          classeStato = "pending";
        } else if (statoBidone === "fuori") {
          stato = "✓ Fuori confermato";
          classeStato = "ok";
        } else if (statoBidone === "rientrato") {
          stato = "Bidone ritirato";
          classeStato = "future";
        }
      }
      return `${intestazione}<div class="event${index === 0 ? " next" : ""}">
        <div class="date"><b>${sera.getDate()}</b><span>${escapeHtml(
          sera.toLocaleDateString("it-IT", { weekday: "short", month: "short" })
        )}</span></div>
        <div class="info">
          <div class="when">${escapeHtml(quandoSera)} · raccolta ${escapeHtml(dataLunga(raccolta.data))}</div>
          <div class="types">${escapeHtml(elencoTipi(raccolta.rifiuti || []))}${raccolta.pannolini ? "  👶 Pannolini" : ""}</div>
          <span class="state ${classeStato}">${escapeHtml(stato)}</span>
        </div>
      </div>`;
    }).join("");
    const finoA = attrs.calendario_fino_a;
    const avviso =
      raccolte.length < 8 && finoA
        ? `<div class="notice">Calendario disponibile fino al ${escapeHtml(
            dataLunga(finoA)
          )}: appena pubblicato quello successivo, qui compariranno automaticamente anche le raccolte seguenti.</div>`
        : "";
    const contenuto = eventi || `<div class="empty">Nessuna prossima raccolta disponibile.</div>`;
    return `<div class="scrim" data-close-scrim>
      <section class="modal" role="dialog" aria-modal="true" aria-labelledby="waste-modal-title">
        <div class="handle"></div>
        <div class="mhead">
          <div class="micon"><svg viewBox="0 0 100 100" aria-hidden="true"><defs><linearGradient id="wcc-grad" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#1f4e5f"/><stop offset="1" stop-color="#4b3f6e"/></linearGradient></defs><path d="M40 35 Q50 24 60 35" fill="none" stroke="url(#wcc-grad)" stroke-width="9.5" stroke-linecap="round"/><path d="M19 37 H81" fill="none" stroke="#f5b301" stroke-width="9" stroke-linecap="round"/><path d="M28 47 L33 84 H67 L72 47" fill="none" stroke="url(#wcc-grad)" stroke-width="9.5" stroke-linecap="round" stroke-linejoin="round"/><path d="M42 58 V72" fill="none" stroke="url(#wcc-grad)" stroke-width="8" opacity=".55" stroke-linecap="round"/><path d="M58 58 V72" fill="none" stroke="url(#wcc-grad)" stroke-width="8" opacity=".55" stroke-linecap="round"/></svg></div>
          <div><h2 id="waste-modal-title">Prossime raccolte</h2>
          <p>${escapeHtml(luogo ? `${luogo} · da portare fuori la sera prima` : "Da portare fuori la sera prima")}</p></div>
          <button type="button" class="x" data-close aria-label="Chiudi">×</button>
        </div>
        ${contenuto}${avviso}${this._ecoHtml(attrs, oggi)}
        <button type="button" class="close" data-close>Chiudi</button>
      </section>
    </div>`;
  }

  _render() {
    if (!this._hass) return;
    const stateObj = this._resolve(
      "sensor",
      this._config.entity,
      "sensor.rifiuti_domani",
      "_rifiuti_domani"
    );
    const nextObj = this._resolve(
      "sensor",
      this._config.entity_next,
      "sensor.prossima_raccolta_rifiuti",
      "_prossima_raccolta_rifiuti"
    );
    const bidoneObj =
      this._config.show_bidone === false
        ? null
        : this._resolve(
            "sensor",
            this._config.entity_bidone,
            "sensor.bidone_raccolta",
            "_bidone_raccolta"
          );
    const statoBidone =
      bidoneObj &&
      ["da_confermare", "fuori", "rientrato", "nessuna_raccolta"].includes(
        bidoneObj.state
      )
        ? bidoneObj.state
        : null;
    // Prefisso dispositivo del sensore bidone, per premere i pulsanti
    // della stessa configurazione quando ce ne sono più d'una.
    this._bidonePrefix =
      bidoneObj && bidoneObj.entity_id.endsWith("_bidone_raccolta")
        ? bidoneObj.entity_id
            .slice("sensor.".length, -"_bidone_raccolta".length)
        : "";

    const oggi = new Date();
    const oggiIso = isoLocale(oggi);
    const domani = new Date(oggi);
    domani.setDate(domani.getDate() + 1);
    const domaniIso = isoLocale(domani);

    let main;
    let active = false;
    let raccoltaDomani = false;
    if (!stateObj) {
      main = `Sensore rifiuti non trovato${
        this._config.entity ? `: ${this._config.entity}` : ""
      }`;
    } else {
      const tipi = stateObj.attributes.rifiuti || [];
      if (Number(stateObj.state) > 0 && tipi.length) {
        active = true;
        raccoltaDomani = true;
        main = `Stasera porta fuori: ${elencoTipi(tipi)}`;
      } else {
        main = "Domani non è previsto alcun ritiro 🎉";
      }
    }

    // Chip e pulsanti conferma bidone, allineati al render approvato:
    // da confermare -> chip avviso + "Segna fuori"; fuori -> chip ok
    // con ora + "Segna ritirato"/"Annulla"; ritirato -> chip neutra
    // senza pulsanti; nessuna raccolta o sensore assente -> niente.
    let chip = "";
    let azioni = [];
    if (statoBidone === "da_confermare" || statoBidone === "fuori") {
      active = true;
      const attrs = bidoneObj.attributes || {};
      const tipi = attrs.rifiuti || [];
      const dataRaccolta = attrs.data_raccolta;
      if (tipi.length && dataRaccolta) {
        if (dataRaccolta === domaniIso) {
          main =
            statoBidone === "fuori"
              ? `Domani raccolta: ${elencoTipi(tipi)}`
              : `Stasera porta fuori: ${elencoTipi(tipi)}`;
        } else if (dataRaccolta === oggiIso) {
          main = `Oggi raccolta: ${elencoTipi(tipi)}`;
        } else {
          main = `Raccolta di ${dataBreve(dataRaccolta)}: ${elencoTipi(tipi)}`;
        }
      }
      const tipiFuori = attrs.rifiuti_fuori || attrs.rifiuti_bidone || tipi;
      const tipiRitiro = (attrs.rifiuti_ritiro || attrs.rifiuti_rientro) || [];
      const azione = attrs.azione_richiesta || "";
      // I tipi compaiono una sola volta, nella riga principale: la chip
      // dice solo lo stato e nomina dei tipi soltanto quando sono un
      // sottoinsieme da distinguere (es. si ritira solo l'umido).
      const sottoinsieme = (parte) =>
        parte.length > 0 &&
        parte.length < tipi.length &&
        parte.every((t) => tipi.includes(t));
      if (statoBidone === "da_confermare") {
        const testo = sottoinsieme(tipiFuori)
          ? `Da confermare fuori: ${elencoTipi(tipiFuori)}`
          : "Da confermare fuori";
        chip = `<span class="chip warn">${escapeHtml(testo)}</span>`;
        azioni = ["fuori"];
      } else {
        // Solo-fuori (sacchetto/fascio): nessun ritiro da chiedere.
        const daRitirare = azione === "riporta_dentro" && tipiRitiro.length;
        let suffissoOra = "";
        const fuoriIl = attrs.fuori_il ? new Date(attrs.fuori_il) : null;
        if (fuoriIl && !Number.isNaN(fuoriIl.getTime())) {
          const ora = fuoriIl.toLocaleTimeString("it-IT", {
            hour: "2-digit",
            minute: "2-digit",
          });
          const ieri = new Date(oggi);
          ieri.setDate(ieri.getDate() - 1);
          suffissoOra =
            isoLocale(fuoriIl) === oggiIso || isoLocale(fuoriIl) === isoLocale(ieri)
              ? ` dalle ${ora}`
              : ` da ${dataBreve(isoLocale(fuoriIl))} ${ora}`;
        }
        let testo;
        if (daRitirare) {
          testo = sottoinsieme(tipiRitiro)
            ? `✓ Fuori${suffissoOra} · da ritirare solo ${elencoTipi(tipiRitiro)}`
            : `✓ Fuori${suffissoOra} · da ritirare`;
        } else {
          testo = sottoinsieme(tipiFuori)
            ? `✓ Fuori confermato: ${elencoTipi(tipiFuori)}${suffissoOra}`
            : `✓ Fuori confermato${suffissoOra}`;
        }
        chip = `<span class="chip ok">${escapeHtml(testo)}</span>`;
        azioni = daRitirare ? ["ritirato", "annulla"] : ["annulla"];
      }
    } else if (statoBidone === "rientrato") {
      const attrs = bidoneObj.attributes || {};
      chip = `<span class="chip done">${
        ((attrs.rifiuti_ritiro || attrs.rifiuti_rientro) || []).length
          ? "Bidone ritirato"
          : "Fuori confermato"
      }</span>`;
    }
    // Riga pannolini: solo domani con raccolta ammessa (attributi del
    // sensore bidone). Conferma separata; senza conferma solo la riga.
    let pannoliniHtml = "";
    const bAttrs = (bidoneObj && bidoneObj.attributes) || {};
    if (bAttrs.pannolini_attivi && bAttrs.pannolini_domani) {
      const raccolte = bAttrs.pannolini_raccolte || [];
      const con = raccolte.length
        ? `Con ${raccolte.map((t) => t).join(" o ")}`
        : "Domani";
      const nota = bAttrs.pannolini_nota
        ? ` · ${bAttrs.pannolini_nota.charAt(0).toLowerCase() + bAttrs.pannolini_nota.slice(1)}`
        : "";
      const fuori = bAttrs.pannolini_stato === "fuori";
      const pulsante = bAttrs.pannolini_conferma
        ? `<button type="button" class="pbtn${fuori ? " done" : ""}" data-azione="${fuori ? "pannolini_annulla" : "pannolini_fuori"}">${fuori ? "✓ Fuori" : "Segna fuori"}</button>`
        : "";
      pannoliniHtml = `<div class="pan${fuori ? " done" : ""}"><div class="prow">
        <div class="picon">👶</div>
        <div class="ptexts"><div class="ptitle">Pannolini</div>
        <div class="psub">${escapeHtml(con + nota)}</div></div>
        ${pulsante}</div></div>`;
      if (pulsante) azioni = [...azioni, fuori ? "pannolini_annulla" : "pannolini_fuori"];
    }
    this._hasActions = azioni.length > 0;

    let sub = "";
    if (nextObj && nextObj.attributes.rifiuti && nextObj.state) {
      if (nextObj.state !== domaniIso) {
        sub = `Prossima raccolta: ${dataBreve(nextObj.state)} · ${elencoTipi(
          nextObj.attributes.rifiuti
        )}`;
      }
    }
    const subHtml =
      chip || sub
        ? `<div class="sub">${chip}${
            sub ? `<span>${escapeHtml(sub)}</span>` : ""
          }</div>`
        : "";
    const azioniBidone = azioni.filter((a) => !a.startsWith("pannolini_"));
    const azioniHtml = azioniBidone.length
      ? `<div class="actions">${azioniBidone
          .map(
            (a) =>
              `<button type="button" class="${AZIONI_BIDONE[a].classe}" data-azione="${a}">${AZIONI_BIDONE[a].label}</button>`
          )
          .join("")}</div>`
      : "";

    // Tile Habix per stato reale del bidone (render B approvato il
    // 24/12/2026): in colorata da_confermare ambra, fuori verde,
    // rientrato (ritirata/completata) blu, nessuna_raccolta neutra;
    // in neutra la tile resta scura in ogni stato e lo stato si legge
    // da chip/pulsanti piccoli colorati. Senza sensore bidone
    // classificabile (assente, unavailable, show_bidone: false) o con
    // nessuna_raccolta ma raccolta domani di tipi senza conferma
    // bidone, la raccolta domani da esporre resta "da confermare"
    // senza chip/pulsanti (degrado esistente); senza raccolta domani,
    // o sensore rifiuti assente, stato neutro.
    const accentStyle = this._resolvedAccentStyle();
    const habix = accentStyle === "neutra" || accentStyle === "colorata";
    let statoVisivo = "neutra";
    if (statoBidone === "da_confermare") statoVisivo = "da-confermare";
    else if (statoBidone === "fuori") statoVisivo = "fuori";
    else if (statoBidone === "rientrato" && !raccoltaDomani)
      statoVisivo = "ritirata";
    else if (raccoltaDomani) statoVisivo = "da-confermare";

    const html = `
      <style>
        ha-card {
          padding: 12px 16px; border-radius: 18px; overflow: hidden;
          border: 1px solid var(--divider-color, rgba(255,255,255,.09));
          box-sizing: border-box; user-select: none; -webkit-user-select: none;
          touch-action: manipulation; transition: transform .15s, border-color .15s;
        }
        ha-card.pressing { transform: scale(.985); border-color: var(--success-color, #34d399); }
        .row { display: flex; align-items: center; gap: 14px; }
        .icon {
          --mdc-icon-size: 40px;
          color: ${active ? "var(--success-color, #34d399)" : "var(--disabled-text-color, #7d838a)"};
          flex: 0 0 auto;
        }
        /* Habix A/B (render B approvato il 24/12/2026): tile
           48x48 raggio 14, icona bianca 28, testi allineati alla
           stessa colonna; colore tile per stato reale. Solo card
           riepilogo: modale e pannolini invariati, classico invariato. */
        ha-card.habix { min-height: 92px; }
        ha-card.habix .row { gap: 14px; }
        ha-card.habix .texts { flex: 1; }
        ha-card.habix .title { font-weight: 750; line-height: 1.25; }
        ha-card.habix .main {
          line-height: 1.35; margin-top: 1px; overflow-wrap: anywhere;
        }
        ha-card.habix .sub {
          font-size: 12.5px; line-height: 1.35; margin-top: 5px;
          overflow-wrap: anywhere;
        }
        .icon.habix {
          width: 48px; height: 48px; flex: 0 0 48px; border-radius: 14px;
          background: #46545e; color: #fff;
          display: grid; place-items: center; box-sizing: border-box;
        }
        .icon.habix.stato-da-confermare { background: #a86a08; }
        .icon.habix.stato-fuori { background: #1f6f63; }
        .icon.habix.stato-ritirata { background: #2f5f7f; }
        .icon.habix.stato-neutra { background: #46545e; }
        /* Habix A neutra: stessa tile 48x48, sempre scura (#232527 o
           sfondo secondario del tema), icona chiara; lo stato resta
           leggibile da chip e pulsanti piccoli colorati qui sotto. */
        .icon.habix.accent-neutra,
        .icon.habix.accent-neutra.stato-da-confermare,
        .icon.habix.accent-neutra.stato-fuori,
        .icon.habix.accent-neutra.stato-ritirata,
        .icon.habix.accent-neutra.stato-neutra {
          background: var(--secondary-background-color, #232527);
          border: 1px solid var(--divider-color, rgba(255,255,255,.09));
          color: #fff;
        }
        ha-card.habix.accent-neutra.stato-ritirata .chip.done {
          background: rgba(96, 165, 250, 0.16); color: #93c5fd;
        }
        .icon.habix ha-icon {
          --mdc-icon-size: 28px; width: 28px; height: 28px;
          color: #fff; display: block;
        }
        ha-card.habix .chip.warn {
          background: rgba(251, 191, 36, 0.16); color: #fbbf24;
        }
        ha-card.habix .chip.ok {
          background: rgba(52, 211, 153, 0.16); color: #34d399;
        }
        ha-card.habix .chip.done {
          background: rgba(168, 173, 179, 0.16); color: #a8adb3;
        }
        ha-card.habix .actions button { font-weight: 650; }
        ha-card.habix .actions button.primary {
          background: #34d399; color: #fff;
        }
        @media (max-width: 480px) {
          ha-card.habix { padding: 12px; }
          ha-card.habix .row { gap: 12px; }
        }
        .texts { min-width: 0; }
        .title {
          font-size: 14px; font-weight: 700;
          color: var(--primary-text-color);
        }
        .main {
          font-size: 14px; color: var(--primary-text-color);
          white-space: normal; text-align: left;
        }
        .sub {
          font-size: 12px; color: var(--secondary-text-color);
          margin-top: 4px; white-space: normal;
          display: flex; align-items: center; flex-wrap: wrap; gap: 6px;
        }
        .chip {
          display: inline-block; border-radius: 999px;
          padding: 2px 10px; font-size: 12px; font-weight: 700;
        }
        .chip.warn {
          background: rgba(251, 191, 36, 0.16);
          background: color-mix(in srgb, var(--warning-color, #fbbf24) 16%, transparent);
          color: var(--warning-color, #fbbf24);
        }
        .chip.ok {
          background: rgba(52, 211, 153, 0.16);
          background: color-mix(in srgb, var(--success-color, #34d399) 16%, transparent);
          color: var(--success-color, #34d399);
        }
        .chip.done {
          background: rgba(168, 173, 179, 0.16);
          background: color-mix(in srgb, var(--secondary-text-color, #a8adb3) 16%, transparent);
          color: var(--secondary-text-color, #a8adb3);
        }
        .actions { display: flex; gap: 8px; margin-top: 10px; }
        .actions button {
          flex: 1; border: 0; border-radius: 14px; padding: 10px;
          font-size: 14px; font-weight: 600; cursor: pointer;
          font-family: inherit;
        }
        .actions button.primary {
          background: var(--success-color, #34d399); color: #fff;
        }
        .actions button.ghost {
          background: var(--secondary-background-color, #232527);
          color: var(--primary-text-color);
        }
        .actions button:disabled { opacity: 0.55; cursor: default; }
        .pan {
          margin-top: 12px; background: var(--secondary-background-color, #232527);
          border: 1px solid var(--divider-color, rgba(255,255,255,.09));
          border-radius: 18px; padding: 12px 14px;
        }
        .prow { display: flex; align-items: center; gap: 12px; }
        .picon {
          width: 40px; height: 40px; border-radius: 12px; flex: 0 0 auto;
          background: rgba(245, 179, 1, 0.18); display: grid;
          place-items: center; font-size: 22px;
        }
        .ptexts { min-width: 0; flex: 1; }
        .ptitle { font-weight: 700; font-size: 15px; color: var(--primary-text-color); }
        .psub { color: var(--secondary-text-color); font-size: 13px; margin-top: 2px; overflow-wrap: anywhere; }
        .pbtn {
          margin-left: auto; border: 0; border-radius: 14px; padding: 10px 14px;
          background: #f5b301; color: #111; font: inherit; font-weight: 700;
          cursor: pointer; flex: 0 0 auto;
        }
        .pbtn.done { background: rgba(52,211,153,.16); color: var(--success-color, #34d399); }
        .pbtn:disabled { opacity: 0.55; cursor: default; }
        .scrim {
          position: fixed; inset: 0; z-index: 999; background: rgba(0,0,0,.68);
          display: flex; align-items: flex-end; justify-content: center;
        }
        .modal {
          width: min(560px, 100%); max-height: 88dvh; overflow: auto;
          background: var(--card-background-color, #1b1c1e);
          color: var(--primary-text-color); border-top: 1px solid var(--divider-color, rgba(255,255,255,.09));
          border-radius: 18px 18px 0 0; padding: 10px 16px 18px;
          box-shadow: 0 -18px 44px rgba(0,0,0,.55); box-sizing: border-box;
        }
        .handle { width: 44px; height: 5px; border-radius: 99px; background: var(--disabled-text-color, #7d838a); margin: 2px auto 14px; }
        .mhead { display: flex; align-items: flex-start; gap: 12px; }
        .micon {
          width: 42px; height: 42px; border-radius: 14px; flex: 0 0 auto;
          background: #f4f6f8;
          display: grid; place-items: center; font-size: 28px;
        }
        .micon svg { width: 34px; height: 34px; display: block; }
        .mhead h2 { font-size: 20px; margin: 0; }
        .mhead p { color: var(--secondary-text-color); font-size: 13px; margin: 3px 0 0; }
        .x {
          margin-left: auto; width: 38px; height: 38px; border: 0; border-radius: 50%;
          background: var(--secondary-background-color, #232527);
          color: var(--primary-text-color); font-size: 22px; cursor: pointer; flex: 0 0 auto;
        }
        .week {
          color: var(--secondary-text-color); font-size: 12px; font-weight: 800;
          letter-spacing: .08em; text-transform: uppercase; margin: 20px 2px 8px;
        }
        .event {
          display: flex; gap: 13px; align-items: center;
          background: var(--secondary-background-color, #232527);
          border: 1px solid var(--divider-color, rgba(255,255,255,.09));
          border-radius: 18px; padding: 13px; margin-top: 9px;
        }
        .event.next { border-color: var(--warning-color, #fbbf24); }
        .date {
          width: 58px; flex: 0 0 auto; text-align: center;
          background: var(--card-background-color, #1b1c1e);
          border-radius: 14px; padding: 8px 4px;
        }
        .date b { display: block; font-size: 20px; line-height: 1; }
        .date span { display: block; color: var(--secondary-text-color); font-size: 11.5px; margin-top: 4px; text-transform: capitalize; }
        .info { min-width: 0; flex: 1; }
        .when { font-size: 13px; color: var(--secondary-text-color); }
        .types { font-size: 16px; font-weight: 740; margin-top: 2px; line-height: 1.3; }
        .state { display: inline-block; margin-top: 7px; border-radius: 999px; padding: 3px 9px; font-size: 12px; font-weight: 750; }
        .state.pending { background: rgba(251,191,36,.16); color: var(--warning-color, #fbbf24); }
        .state.future { background: rgba(168,173,179,.16); color: var(--secondary-text-color, #a8adb3); }
        .state.ok { background: rgba(52,211,153,.16); color: var(--success-color, #34d399); }
        .notice {
          margin-top: 16px; background: rgba(52,211,153,.10);
          border: 1px solid rgba(52,211,153,.35); color: var(--primary-text-color);
          border-radius: 14px; padding: 12px 13px; font-size: 13px; line-height: 1.4;
        }
        .empty { color: var(--secondary-text-color); padding: 22px 4px 8px; }
        .eco { margin-top: 22px; border: 1px solid var(--divider-color, rgba(255,255,255,.09)); border-radius: 18px; background: var(--secondary-background-color, #232527); overflow: hidden; }
        .ecohead { width: 100%; display: flex; align-items: center; gap: 10px; text-align: left; background: none; border: 0; color: var(--primary-text-color); font: inherit; padding: 14px; cursor: pointer; box-sizing: border-box; }
        .ecogrow { flex: 1; min-width: 0; }
        .econame { display: block; font-weight: 760; font-size: 15px; overflow-wrap: anywhere; }
        .ecohint { display: block; color: var(--secondary-text-color); font-size: 12.5px; margin-top: 2px; overflow-wrap: anywhere; }
        .ecochev { color: var(--secondary-text-color); font-size: 18px; transition: transform .2s; flex: 0 0 auto; }
        .eco.open .ecochev { transform: rotate(90deg); }
        .ecobody { padding: 0 14px 14px; border-top: 1px solid var(--divider-color, rgba(255,255,255,.09)); }
        .ecosub { color: var(--secondary-text-color); font-size: 13px; line-height: 1.45; overflow-wrap: anywhere; }
        .ecoseason { color: var(--secondary-text-color); font-size: 12px; font-weight: 800; letter-spacing: .07em; text-transform: uppercase; margin: 18px 2px 4px; }
        .ecoday { display: flex; justify-content: space-between; gap: 12px; padding: 10px 12px; border-radius: 14px; background: var(--card-background-color, #1b1c1e); border: 1px solid var(--divider-color, rgba(255,255,255,.09)); margin-top: 8px; font-size: 14px; }
        .ecoday.today { border-color: var(--warning-color, #fbbf24); }
        .ecoday span:last-child { color: var(--secondary-text-color); text-align: right; }
        .ecoday .off { opacity: .75; }
        .ecosource { color: var(--secondary-text-color); font-size: 12.5px; line-height: 1.45; overflow-wrap: anywhere; }
        .ecosource a { color: var(--primary-color, #6fa8bb); }
        .close {
          width: 100%; border: 1px solid var(--divider-color, rgba(255,255,255,.09)); border-radius: 14px;
          padding: 13px; margin-top: 16px; background: var(--secondary-background-color, #232527);
          color: var(--primary-text-color); font: inherit; font-weight: 760; cursor: pointer;
        }
      </style>
      <ha-card${habix ? ` class="habix accent-${accentStyle} stato-${statoVisivo}"` : ""} aria-label="${escapeHtml(this._config.title)}. Tieni premuto per le prossime raccolte">
        <div class="row">
          ${habix
            ? `<span class="icon habix accent-${accentStyle} stato-${statoVisivo}"><ha-icon icon="mdi:recycle"></ha-icon></span>`
            : `<ha-icon class="icon" icon="mdi:recycle"></ha-icon>`}
          <div class="texts">
            <div class="title">${escapeHtml(this._config.title)}</div>
            <div class="main">${escapeHtml(main)}</div>
            ${subHtml}
          </div>
        </div>
        ${azioniHtml}
        ${pannoliniHtml}
      </ha-card>
      ${this._modalHtml(nextObj, bidoneObj, statoBidone, oggi, oggiIso)}
    `;
    if (html !== this._lastRender) {
      this._lastRender = html;
      this.shadowRoot.innerHTML = html;
      const pulsanti = [
        ...this.shadowRoot.querySelectorAll(".actions button, .pbtn"),
      ];
      pulsanti.forEach((b) =>
        b.addEventListener("click", () =>
          this._azioneBidone(b.dataset.azione, pulsanti)
        )
      );
      this._bindLongPress(this.shadowRoot.querySelector("ha-card"));
      this.shadowRoot.querySelectorAll("[data-close]").forEach((b) =>
        b.addEventListener("click", () => this._closeModal())
      );
      this.shadowRoot.querySelectorAll("[data-eco-toggle]").forEach((b) =>
        b.addEventListener("click", () => {
          const index = Number(b.dataset.ecoToggle);
          if (this._ecoOpen.has(index)) this._ecoOpen.delete(index);
          else this._ecoOpen.add(index);
          this._lastRender = "";
          this._render();
        })
      );
      const scrim = this.shadowRoot.querySelector("[data-close-scrim]");
      if (scrim) {
        scrim.addEventListener("click", (event) => {
          if (event.target === scrim) this._closeModal();
        });
      }
    }
  }
}

// Editor visivo semplice: sensore rifiuti, titolo e stile accenti,
// le opzioni che servono davvero. Le altre opzioni YAML (entity_next,
// entity_bidone, pulsanti, show_bidone) restano nella configurazione
// senza essere toccate. Sensore o titolo vuoti = scelta automatica /
// titolo predefinito, quindi la chiave viene tolta.
class WasteCollectionCalendarCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
  }

  setConfig(config) {
    this._config = { ...(config || {}) };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    const form = this.shadowRoot.querySelector("ha-form");
    if (form) form.hass = hass;
  }

  _emit(value) {
    const config = { ...this._config };
    for (const key of ["entity", "title", "accent_style"]) {
      const v = typeof value[key] === "string" ? value[key].trim() : value[key];
      if (key === "accent_style") {
        // Automatico = chiave assente (segue il tema). Neutra,
        // Colorata, Originale e Classico sono espliciti: senza
        // chiave la card seguirebbe il tema, quindi anche "classic"
        // deve restare scritto. L'alias legacy habix si normalizza
        // in colorata, stesso stile.
        const stile = normalizzaAccentStyle(v);
        if (stile && stile !== "auto") config[key] = stile;
        else delete config[key];
      } else if (v) config[key] = v;
      else delete config[key];
    }
    this._config = config;
    this.dispatchEvent(
      new CustomEvent("config-changed", {
        detail: { config },
        bubbles: true,
        composed: true,
      })
    );
  }

  _render() {
    const rawStile = this._config.accent_style;
    const stileNorm = normalizzaAccentStyle(rawStile);
    const data = {
      entity: this._config.entity || "",
      title: this._config.title || "",
      // Assente/auto = Automatico (tema); habix legacy = Colorata;
      // valore sconosciuto = Classico, come lo rende la card.
      accent_style:
        stileNorm ||
        (rawStile === undefined ||
        rawStile === null ||
        (typeof rawStile === "string" && !rawStile.trim())
          ? "auto"
          : "classic"),
    };
    this.shadowRoot.innerHTML = `
      <style>
        .field { display: grid; gap: 4px; margin-bottom: 12px; }
        label { font-size: 14px; color: var(--primary-text-color); }
        input, select {
          width: 100%; box-sizing: border-box; padding: 10px;
          border: 1px solid var(--divider-color, rgba(255,255,255,.09)); border-radius: 12px; outline: none;
          background: var(--card-background-color, #141516);
          color: var(--primary-text-color); font: inherit;
        }
        input:focus, select:focus { border-color: #4a7d8f; }
        .note { font-size: 13px; color: var(--secondary-text-color); margin: 0; }
      </style>
      <div id="form"></div>
      <p class="note">Lascia il sensore vuoto per trovarlo automaticamente.
      Lascia il titolo vuoto per usare «Raccolta differenziata».</p>`;
    const host = this.shadowRoot.querySelector("#form");
    if (customElements.get("ha-form")) {
      const form = document.createElement("ha-form");
      form.hass = this._hass;
      form.data = data;
      form.schema = [
        {
          name: "entity",
          label: "Sensore rifiuti (opzionale)",
          selector: { entity: { domain: "sensor" } },
        },
        { name: "title", label: "Titolo", selector: { text: {} } },
        {
          name: "accent_style",
          label: "Stile accenti",
          selector: {
            select: {
              mode: "dropdown",
              options: [
                { value: "auto", label: "Automatico (tema)" },
                { value: "neutra", label: "Neutra" },
                { value: "colorata", label: "Colorata" },
                { value: "originale", label: "Originale" },
                { value: "classic", label: "Classico" },
              ],
            },
          },
        },
      ];
      form.computeLabel = (field) => field.label || field.name;
      form.addEventListener("value-changed", (event) =>
        this._emit(event.detail.value || {})
      );
      host.appendChild(form);
      return;
    }
    // Senza ha-form (anteprime fuori da Home Assistant): campi semplici.
    host.innerHTML = `
      <div class="field">
        <label for="entity">Sensore rifiuti (opzionale)</label>
        <input id="entity" value="${escapeHtml(data.entity)}"
          placeholder="sensor.rifiuti_domani">
      </div>
      <div class="field">
        <label for="title">Titolo</label>
        <input id="title" value="${escapeHtml(data.title)}"
          placeholder="Raccolta differenziata">
      </div>
      <div class="field">
        <label for="accent_style">Stile accenti</label>
        <select id="accent_style">
          <option value="auto"${data.accent_style === "auto" ? " selected" : ""}>Automatico (tema)</option>
          <option value="neutra"${data.accent_style === "neutra" ? " selected" : ""}>Neutra</option>
          <option value="colorata"${data.accent_style === "colorata" ? " selected" : ""}>Colorata</option>
          <option value="originale"${data.accent_style === "originale" ? " selected" : ""}>Originale</option>
          <option value="classic"${data.accent_style === "classic" ? " selected" : ""}>Classico</option>
        </select>
      </div>`;
    host.querySelectorAll("input, select").forEach((input) =>
      input.addEventListener("change", () =>
        this._emit({
          entity: host.querySelector("#entity").value,
          title: host.querySelector("#title").value,
          accent_style:
            (host.querySelector("#accent_style") || {}).value || "auto",
        })
      )
    );
    if (customElements.whenDefined) {
      customElements
        .whenDefined("ha-form")
        .then(() => {
          if (this.isConnected) this._render();
        })
        .catch(() => {});
    }
  }
}

if (!customElements.get("waste-collection-calendar-card-editor")) {
  customElements.define(
    "waste-collection-calendar-card-editor",
    WasteCollectionCalendarCardEditor
  );
}

if (!customElements.get("waste-collection-calendar-card")) {
  customElements.define(
    "waste-collection-calendar-card",
    WasteCollectionCalendarCard
  );
}

// Alias legacy: le dashboard esistenti con
// type: custom:serit-rifiuti-card continuano a funzionare identiche.
// Serve una sottoclasse: lo stesso costruttore non può essere
// registrato con due nomi diversi.
class SeritRifiutiCard extends WasteCollectionCalendarCard {}
if (!customElements.get("serit-rifiuti-card")) {
  customElements.define("serit-rifiuti-card", SeritRifiutiCard);
}

// Nel selettore card compare solo il nuovo nome (l'alias legacy resta
// utilizzabile da YAML ma non viene proposto). Se una versione
// precedente dello script ha già registrato la voce vecchia nella
// stessa sessione, viene rimossa.
window.customCards = (window.customCards || []).filter(
  (card) => card.type !== "serit-rifiuti-card"
);
if (
  !window.customCards.some(
    (card) => card.type === "waste-collection-calendar-card"
  )
) {
  window.customCards.push({
    type: "waste-collection-calendar-card",
    name: "Waste Collection Calendar",
    description:
      "Cosa portare fuori stasera, conferma bidone e prossime raccolte con pressione lunga (integrazione Waste Collection Calendar).",
    preview: true,
  });
}
