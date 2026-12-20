// Waste Collection Calendar Card — card Lovelace inclusa nell'integrazione Waste Collection Calendar.
// Mostra cosa portare fuori stasera per la raccolta di domani e, se il
// sensore bidone è presente, lo stato di conferma fuori/rientrato con i
// pulsanti per segnarlo (render approvato il 19/12/2026; chip senza
// duplicazione dei tipi, render approvato il 20/12/2026).
//
// Configurazione:
//   type: custom:serit-rifiuti-card
//   entity: sensor.rifiuti_domani            # opzionale
//   entity_next: sensor.prossima_raccolta_rifiuti  # opzionale
//   entity_bidone: sensor.bidone_raccolta    # opzionale
//   button_fuori: button.bidone_segna_fuori          # opzionale
//   button_rientrato: button.bidone_segna_rientrato  # opzionale
//   button_annulla: button.bidone_annulla_conferma   # opzionale
//   show_bidone: true                        # opzionale, false nasconde
//                                            # chip e pulsanti bidone
//   title: Raccolta differenziata            # opzionale
//
// Senza entity/entity_next/entity_bidone la card usa i nomi predefiniti
// e, se non esistono, cerca automaticamente le entità dell'integrazione
// anche con prefisso dispositivo (es. sensor.raccolta_rifiuti_..._rifiuti_domani),
// come accade nelle nuove installazioni. Se il sensore bidone manca (o è
// unavailable/unknown) la card degrada alla sola vista raccolta, senza
// chip né pulsanti; se mancano i pulsanti bidone usa i servizi
// serit_rifiuti.segna_bidone_fuori / segna_bidone_rientrato /
// annulla_conferma_bidone.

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
  rientrato: {
    label: "Segna rientrato",
    classe: "primary",
    configKey: "button_rientrato",
    defaultId: "button.bidone_segna_rientrato",
    suffix: "_bidone_segna_rientrato",
    service: "segna_bidone_rientrato",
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

class SeritRifiutiCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._lastRender = "";
    this._hasActions = false;
  }

  static getStubConfig() {
    return {};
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
        this._config[spec.configKey],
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
    if (!stateObj) {
      main = `Sensore rifiuti non trovato${
        this._config.entity ? `: ${this._config.entity}` : ""
      }`;
    } else {
      const tipi = stateObj.attributes.rifiuti || [];
      if (Number(stateObj.state) > 0 && tipi.length) {
        active = true;
        main = `Stasera porta fuori: ${elencoTipi(tipi)}`;
      } else {
        main = "Domani non è previsto alcun ritiro 🎉";
      }
    }

    // Chip e pulsanti conferma bidone, allineati al render approvato:
    // da confermare -> chip avviso + "Segna fuori"; fuori -> chip ok
    // con ora + "Segna rientrato"/"Annulla"; rientrato -> chip neutra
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
      const tipiRientro = attrs.rifiuti_rientro || [];
      const azione = attrs.azione_richiesta || "";
      // I tipi compaiono una sola volta, nella riga principale: la chip
      // dice solo lo stato e nomina dei tipi soltanto quando sono un
      // sottoinsieme da distinguere (es. rientra solo l'umido).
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
        // Solo-fuori (sacchetto/fascio): nessun rientro da chiedere.
        const daRientrare = azione === "riporta_dentro" && tipiRientro.length;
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
        if (daRientrare) {
          testo = sottoinsieme(tipiRientro)
            ? `✓ Fuori${suffissoOra} · da rientrare solo ${elencoTipi(tipiRientro)}`
            : `✓ Fuori${suffissoOra} · da rientrare`;
        } else {
          testo = sottoinsieme(tipiFuori)
            ? `✓ Fuori confermato: ${elencoTipi(tipiFuori)}${suffissoOra}`
            : `✓ Fuori confermato${suffissoOra}`;
        }
        chip = `<span class="chip ok">${escapeHtml(testo)}</span>`;
        azioni = daRientrare ? ["rientrato", "annulla"] : ["annulla"];
      }
    } else if (statoBidone === "rientrato") {
      const attrs = bidoneObj.attributes || {};
      chip = `<span class="chip done">${
        (attrs.rifiuti_rientro || []).length
          ? "Bidone rientrato"
          : "Fuori confermato"
      }</span>`;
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
    const azioniHtml = azioni.length
      ? `<div class="actions">${azioni
          .map(
            (a) =>
              `<button type="button" class="${AZIONI_BIDONE[a].classe}" data-azione="${a}">${AZIONI_BIDONE[a].label}</button>`
          )
          .join("")}</div>`
      : "";

    const html = `
      <style>
        ha-card { padding: 12px 16px; border-radius: 24px; overflow: hidden; box-sizing: border-box; }
        .row { display: flex; align-items: center; gap: 14px; }
        .icon {
          --mdc-icon-size: 40px;
          color: ${active ? "var(--success-color, #4caf50)" : "var(--disabled-text-color, #9e9e9e)"};
          flex: 0 0 auto;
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
          background: rgba(255, 152, 0, 0.22);
          background: color-mix(in srgb, var(--warning-color, #ff9800) 22%, transparent);
          color: var(--warning-color, #ffb74d);
        }
        .chip.ok {
          background: rgba(76, 175, 80, 0.22);
          background: color-mix(in srgb, var(--success-color, #4caf50) 22%, transparent);
          color: var(--success-color, #81c784);
        }
        .chip.done {
          background: rgba(144, 164, 174, 0.22);
          background: color-mix(in srgb, var(--secondary-text-color, #90a4ae) 22%, transparent);
          color: var(--secondary-text-color, #90a4ae);
        }
        .actions { display: flex; gap: 8px; margin-top: 10px; }
        .actions button {
          flex: 1; border: 0; border-radius: 14px; padding: 10px;
          font-size: 14px; font-weight: 600; cursor: pointer;
          font-family: inherit;
        }
        .actions button.primary {
          background: var(--success-color, #4caf50); color: #fff;
        }
        .actions button.ghost {
          background: var(--secondary-background-color, #2c2c2e);
          color: var(--primary-text-color);
        }
        .actions button:disabled { opacity: 0.55; cursor: default; }
      </style>
      <ha-card>
        <div class="row">
          <ha-icon class="icon" icon="mdi:recycle"></ha-icon>
          <div class="texts">
            <div class="title">${escapeHtml(this._config.title)}</div>
            <div class="main">${escapeHtml(main)}</div>
            ${subHtml}
          </div>
        </div>
        ${azioniHtml}
      </ha-card>
    `;
    if (html !== this._lastRender) {
      this._lastRender = html;
      this.shadowRoot.innerHTML = html;
      const pulsanti = [
        ...this.shadowRoot.querySelectorAll(".actions button"),
      ];
      pulsanti.forEach((b) =>
        b.addEventListener("click", () =>
          this._azioneBidone(b.dataset.azione, pulsanti)
        )
      );
    }
  }
}

customElements.define("serit-rifiuti-card", SeritRifiutiCard);

window.customCards = window.customCards || [];
window.customCards.push({
  type: "serit-rifiuti-card",
  name: "Waste Collection Calendar",
  description:
    "Cosa portare fuori stasera, prossima raccolta e conferma bidone fuori/rientrato (integrazione Waste Collection Calendar).",
  preview: false,
});
