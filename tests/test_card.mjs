// Test della card Lovelace Waste Collection Calendar fuori da Home Assistant.
// Esecuzione: node tests/test_card.mjs
import assert from "node:assert";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const cardPath = path.join(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
  "custom_components",
  "serit_rifiuti",
  "frontend",
  "serit-rifiuti-card.js"
);

// --- Stub minimi del DOM / registrazione card ---
class FakeButton {
  constructor(azione, label) {
    this.dataset = { azione };
    this.label = label;
    this.disabled = false;
    this.isConnected = true;
    this._click = null;
  }
  addEventListener(event, fn) {
    if (event === "click") this._click = fn;
  }
  async click() {
    await this._click();
  }
}

class FakeElement {
  constructor() {
    this.classList = { add() {}, remove() {} };
    this._listeners = {};
  }
  addEventListener(event, fn) {
    this._listeners[event] = fn;
  }
}

class FakeShadow {
  set innerHTML(html) {
    this._html = html;
    this._buttons = [
      ...html.matchAll(/data-azione="(\w+)">([^<]+)<\/button>/g),
    ].map((m) => new FakeButton(m[1], m[2]));
    this._closeButtons = [...html.matchAll(/data-close/g)].map(
      () => new FakeButton("", "")
    );
    this._card = new FakeElement();
    this._scrim = html.includes("data-close-scrim") ? new FakeElement() : null;
  }
  get innerHTML() {
    return this._html || "";
  }
  querySelector(selector) {
    if (selector === "ha-card") return this._card;
    if (selector === "[data-close-scrim]") return this._scrim;
    return null;
  }
  querySelectorAll(selector) {
    if (selector === "[data-close]") return this._closeButtons || [];
    return this._buttons || [];
  }
}

let CardClass = null;
globalThis.HTMLElement = class {
  attachShadow() {
    this.shadowRoot = new FakeShadow();
    return this.shadowRoot;
  }
};
globalThis.customElements = {
  get: () => CardClass,
  define: (_name, cls) => {
    CardClass = cls;
  },
};
globalThis.window = {};

eval(fs.readFileSync(cardPath, "utf8"));
assert.ok(CardClass, "card registrata");
assert.equal(window.customCards[0].type, "serit-rifiuti-card");

// --- Helper stati ---
const pad = (n) => String(n).padStart(2, "0");
const iso = (d) =>
  `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const oggi = new Date();
const domani = new Date(oggi);
domani.setDate(domani.getDate() + 1);
const tra3 = new Date(oggi);
tra3.setDate(tra3.getDate() + 3);
const ieri = new Date(oggi);
ieri.setDate(ieri.getDate() - 1);
const fuoriIeriSera = new Date(ieri);
fuoriIeriSera.setHours(20, 14, 0, 0);

const ent = (entity_id, state, attributes = {}) => ({
  entity_id,
  state,
  attributes,
});

function makeCard(states, config = {}) {
  const calls = [];
  const card = new CardClass();
  card.setConfig(config);
  card.hass = {
    states,
    callService: async (domain, service, data) => {
      calls.push([domain, service, data]);
    },
  };
  return { card, calls, html: card.shadowRoot.innerHTML, buttons: card.shadowRoot._buttons };
}

const base = {
  "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "2", {
    rifiuti: ["plastica", "carta"],
  }),
  "sensor.prossima_raccolta_rifiuti": ent(
    "sensor.prossima_raccolta_rifiuti",
    iso(domani),
    { rifiuti: ["plastica", "carta"] }
  ),
  "button.bidone_segna_fuori": ent("button.bidone_segna_fuori", "unknown"),
  "button.bidone_segna_rientrato": ent(
    "button.bidone_segna_rientrato",
    "unknown"
  ),
  "button.bidone_annulla_conferma": ent(
    "button.bidone_annulla_conferma",
    "unknown"
  ),
};
// I pulsanti HA hanno stato timestamp/unknown: unknown non deve
// bloccare la pressione (solo unavailable degrada al servizio).
base["button.bidone_segna_fuori"].state = "2026-12-19T20:00:00+01:00";

// 1) Da confermare (sera prima): chip avviso + "Segna fuori".
{
  const { html, buttons, calls } = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "da_confermare", {
      data_raccolta: iso(domani),
      rifiuti: ["plastica", "carta", "umido"],
      rifiuti_fuori: ["plastica", "carta", "umido"],
      rifiuti_rientro: ["umido"],
      rifiuti_bidone: ["plastica", "carta", "umido"],
      azione_richiesta: "porta_fuori",
    }),
  });
  assert.match(html, /Stasera porta fuori: 🧴 Plastica {2}📄 Carta {2}🍌 Umido/);
  assert.match(html, /chip warn">Da confermare fuori</);
  assert.equal(html.match(/Plastica/g).length, 1, "tipi una sola volta");
  assert.match(html, /border-radius: 24px/);
  assert.deepEqual(buttons.map((b) => b.label), ["Segna fuori"]);
  await buttons[0].click();
  assert.deepEqual(calls, [
    ["button", "press", { entity_id: "button.bidone_segna_fuori" }],
  ]);
  assert.equal(buttons[0].disabled, true, "doppio tocco bloccato");
}

// 2) Fuori (giorno del ritiro): chip ok con ora + rientrato/annulla.
{
  const { html, buttons, calls } = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    "sensor.prossima_raccolta_rifiuti": ent(
      "sensor.prossima_raccolta_rifiuti",
      iso(tra3),
      { rifiuti: ["umido"] }
    ),
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "fuori", {
      data_raccolta: iso(oggi),
      rifiuti: ["plastica", "carta", "umido"],
      rifiuti_fuori: ["plastica", "carta", "umido"],
      rifiuti_rientro: ["umido"],
      rifiuti_bidone: ["umido"],
      azione_richiesta: "riporta_dentro",
      fuori_il: fuoriIeriSera.toISOString(),
    }),
  });
  assert.match(html, /Oggi raccolta: 🧴 Plastica {2}📄 Carta {2}🍌 Umido/);
  assert.match(html, /chip ok">✓ Fuori dalle 20:14 · da rientrare solo 🍌 Umido</);
  assert.equal(html.match(/Plastica/g).length, 1, "tipi una sola volta");
  assert.match(html, /Prossima raccolta:/);
  assert.deepEqual(buttons.map((b) => b.label), ["Segna rientrato", "Annulla"]);
  await buttons[1].click();
  assert.deepEqual(calls, [
    ["button", "press", { entity_id: "button.bidone_annulla_conferma" }],
  ]);
}

// 3) Rientrato: chip neutra, nessun pulsante, prossima raccolta.
{
  const { html, buttons } = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    "sensor.prossima_raccolta_rifiuti": ent(
      "sensor.prossima_raccolta_rifiuti",
      iso(tra3),
      { rifiuti: ["umido"] }
    ),
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "rientrato", {
      data_raccolta: iso(oggi),
      rifiuti: ["plastica", "carta"],
      rifiuti_rientro: ["umido"],
      azione_richiesta: "nessuna",
    }),
  });
  assert.match(html, /Domani non è previsto alcun ritiro 🎉/);
  assert.match(html, /chip done">Bidone rientrato</);
  assert.match(html, /Prossima raccolta: .* · 🍌 Umido/);
  assert.equal(buttons.length, 0);
}

// 4) Nessuna raccolta / sensore assente / unavailable: degrado pulito
//    alla card raccolta senza chip né pulsanti.
for (const extra of [
  {
    "sensor.bidone_raccolta": ent(
      "sensor.bidone_raccolta",
      "nessuna_raccolta",
      {}
    ),
  },
  {},
  {
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "unavailable", {}),
  },
]) {
  const { html, buttons } = makeCard({ ...base, ...extra });
  assert.match(html, /Stasera porta fuori:/);
  assert.doesNotMatch(html, /class="chip/);
  assert.equal(buttons.length, 0);
}

// 5) Pulsanti assenti: fallback ai servizi serit_rifiuti.
{
  const states = { ...base };
  delete states["button.bidone_segna_fuori"];
  states["sensor.bidone_raccolta"] = ent(
    "sensor.bidone_raccolta",
    "da_confermare",
    { data_raccolta: iso(domani), rifiuti: ["plastica", "carta"] }
  );
  const { buttons, calls } = makeCard(states);
  await buttons[0].click();
  assert.deepEqual(calls, [["serit_rifiuti", "segna_bidone_fuori", {}]]);
}

// 6) Prefisso dispositivo: preme il pulsante della stessa configurazione.
{
  const { buttons, calls } = makeCard({
    ...base,
    "sensor.casa_bidone_raccolta": ent(
      "sensor.casa_bidone_raccolta",
      "da_confermare",
      { data_raccolta: iso(domani), rifiuti: ["plastica", "carta"] }
    ),
    "button.casa_bidone_segna_fuori": ent(
      "button.casa_bidone_segna_fuori",
      "2026-12-19T20:00:00+01:00"
    ),
  });
  await buttons[0].click();
  assert.deepEqual(calls, [
    ["button", "press", { entity_id: "button.casa_bidone_segna_fuori" }],
  ]);
}

// 7) show_bidone: false nasconde chip e pulsanti.
{
  const { html, buttons } = makeCard(
    {
      ...base,
      "sensor.bidone_raccolta": ent(
        "sensor.bidone_raccolta",
        "da_confermare",
        { data_raccolta: iso(domani), rifiuti: ["plastica", "carta"] }
      ),
    },
    { show_bidone: false }
  );
  assert.doesNotMatch(html, /class="chip/);
  assert.equal(buttons.length, 0);
}

console.log("test_card.mjs: tutti i casi OK");

// Solo-fuori (sacchetto): fuori confermato, nessun pulsante rientro.
{
  const { html, buttons } = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "fuori", {
      data_raccolta: iso(oggi),
      rifiuti: ["plastica"],
      rifiuti_fuori: ["plastica"],
      rifiuti_rientro: [],
      azione_richiesta: "nessuna",
      fuori_il: fuoriIeriSera.toISOString(),
    }),
  });
  assert.match(html, /chip ok">✓ Fuori confermato dalle 20:14</);
  assert.equal(html.match(/Plastica/g).length, 1, "tipi una sola volta");
  assert.deepEqual(buttons.map((b) => b.label), ["Annulla"]);
}

// Fuori confermato sera prima (render 20/12): chip solo stato con ora.
{
  const { html, buttons } = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "fuori", {
      data_raccolta: iso(domani),
      rifiuti: ["umido", "carta"],
      rifiuti_fuori: ["umido", "carta"],
      rifiuti_rientro: ["umido"],
      azione_richiesta: "nessuna",
      fuori_il: fuoriIeriSera.toISOString(),
    }),
  });
  assert.match(html, /Domani raccolta: 🍌 Umido {2}📄 Carta/);
  assert.match(html, /chip ok">✓ Fuori confermato dalle 20:14</);
  assert.equal(html.match(/Umido/g).length, 1, "tipi una sola volta");
  assert.deepEqual(buttons.map((b) => b.label), ["Annulla"]);
}

// Rientro di tutti i tipi: nessun sottoinsieme, chip senza tipi.
{
  const { html, buttons } = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "fuori", {
      data_raccolta: iso(oggi),
      rifiuti: ["umido", "vetro"],
      rifiuti_fuori: ["umido", "vetro"],
      rifiuti_rientro: ["umido", "vetro"],
      azione_richiesta: "riporta_dentro",
      fuori_il: fuoriIeriSera.toISOString(),
    }),
  });
  assert.match(html, /chip ok">✓ Fuori dalle 20:14 · da rientrare</);
  assert.equal(html.match(/Umido/g).length, 1, "tipi una sola volta");
  assert.deepEqual(buttons.map((b) => b.label), ["Segna rientrato", "Annulla"]);
}

// Da confermare solo un sottoinsieme: la chip lo nomina.
{
  const { html } = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "da_confermare", {
      data_raccolta: iso(domani),
      rifiuti: ["umido", "carta"],
      rifiuti_fuori: ["umido"],
      rifiuti_rientro: ["umido"],
      azione_richiesta: "porta_fuori",
    }),
  });
  assert.match(html, /chip warn">Da confermare fuori: 🍌 Umido</);
}

console.log("test_card.mjs: stati senza duplicazione OK");

// Modale prossime raccolte: chiusa di default, aperta da pressione lunga.
{
  const tra6 = new Date(oggi);
  tra6.setDate(tra6.getDate() + 6);
  const { card, html } = makeCard({
    ...base,
    "sensor.prossima_raccolta_rifiuti": ent(
      "sensor.prossima_raccolta_rifiuti",
      iso(domani),
      {
        rifiuti: ["umido", "carta"],
        comune: "Mozzecane",
        zona: "Zona A",
        calendario_fino_a: iso(tra6),
        prossime_raccolte: [
          { data: iso(domani), rifiuti: ["umido", "carta"] },
          { data: iso(tra6), rifiuti: ["secco", "umido"] },
        ],
      }
    ),
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "da_confermare", {
      data_raccolta: iso(domani),
      rifiuti: ["umido", "carta"],
      rifiuti_fuori: ["umido", "carta"],
      comune: "Mozzecane",
      zona: "Zona A",
    }),
  });
  assert.doesNotMatch(html, /Prossime raccolte/);
  card._openModal();
  assert.match(card.shadowRoot.innerHTML, /Prossime raccolte/);
  assert.match(card.shadowRoot.innerHTML, /Mozzecane · Zona A/);
  assert.match(card.shadowRoot.innerHTML, /Stasera · raccolta/);
  assert.match(card.shadowRoot.innerHTML, /Da confermare fuori/);
  assert.match(card.shadowRoot.innerHTML, /Programmata/);
  assert.match(card.shadowRoot.innerHTML, /Calendario disponibile fino al/);
  card._closeModal();
  assert.doesNotMatch(card.shadowRoot.innerHTML, /role="dialog"/);
}

console.log("test_card.mjs: modale prossime raccolte OK");
