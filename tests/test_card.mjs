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

class FakeInput {
  constructor(id, value) {
    this.id = id;
    this.value = value;
    this._listeners = {};
  }
  addEventListener(event, fn) {
    this._listeners[event] = fn;
  }
  change() {
    this._listeners.change();
  }
}

// Contenitore #form dell'editor (fallback senza ha-form).
class FakeHost {
  set innerHTML(html) {
    this._html = html;
    this._inputs = [
      ...html.matchAll(/<input id="(\w+)" value="([^"]*)"/g),
    ].map((m) => new FakeInput(m[1], m[2]));
    const select = html.match(
      /<select id="(\w+)">([\s\S]*?)<\/select>/
    );
    if (select) {
      const selected = select[2].match(/<option value="(\w+)" selected>/);
      this._inputs.push(
        new FakeInput(select[1], selected ? selected[1] : "classic")
      );
    }
  }
  get innerHTML() {
    return this._html || "";
  }
  querySelector(selector) {
    return (this._inputs || []).find((i) => `#${i.id}` === selector) || null;
  }
  querySelectorAll(selector) {
    if (selector.includes("input")) return this._inputs || [];
    return [];
  }
  appendChild() {}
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
    this._ecoButtons = [...html.matchAll(/data-eco-toggle="(\d+)"/g)].map(
      (m) => {
        const button = new FakeButton("", "");
        button.dataset = { ecoToggle: m[1] };
        return button;
      }
    );
    this._card = new FakeElement();
    this._scrim = html.includes("data-close-scrim") ? new FakeElement() : null;
    this._host = html.includes('id="form"') ? new FakeHost() : null;
  }
  get innerHTML() {
    return this._html || "";
  }
  querySelector(selector) {
    if (selector === "ha-card") return this._card;
    if (selector === "[data-close-scrim]") return this._scrim;
    if (selector === "#form") return this._host;
    return null;
  }
  querySelectorAll(selector) {
    if (selector === "[data-close]") return this._closeButtons || [];
    if (selector === "[data-eco-toggle]") return this._ecoButtons || [];
    return this._buttons || [];
  }
}

const registry = new Map();
globalThis.HTMLElement = class {
  attachShadow() {
    this.shadowRoot = new FakeShadow();
    return this.shadowRoot;
  }
  dispatchEvent(event) {
    this._dispatched = event;
    return true;
  }
};
globalThis.customElements = {
  get: (name) => registry.get(name),
  define: (name, cls) => {
    assert.ok(!registry.has(name), `${name} registrato due volte`);
    registry.set(name, cls);
  },
};
globalThis.document = {
  createElement: (name) => new (registry.get(name))(),
};
// Voce legacy già presente da una versione precedente dello script:
// deve sparire dal selettore, resta solo il nuovo nome.
globalThis.window = {
  customCards: [{ type: "serit-rifiuti-card", name: "Vecchia" }],
};

eval(fs.readFileSync(cardPath, "utf8"));
const CardClass = registry.get("waste-collection-calendar-card");
const LegacyCardClass = registry.get("serit-rifiuti-card");
assert.ok(CardClass, "nuova card registrata");
assert.ok(LegacyCardClass, "alias legacy registrato");
assert.ok(registry.get("waste-collection-calendar-card-editor"), "editor registrato");
assert.notEqual(CardClass, LegacyCardClass, "alias con costruttore distinto");
assert.ok(
  Object.getPrototypeOf(LegacyCardClass) === CardClass,
  "alias legacy è la stessa card"
);
assert.equal(window.customCards.length, 1, "solo una voce nel selettore");
assert.equal(window.customCards[0].type, "waste-collection-calendar-card");
assert.equal(window.customCards[0].name, "Waste Collection Calendar");
assert.equal(window.customCards[0].preview, true);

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

// Variabile CSS del tema simulata: la card la legge con
// getComputedStyle(host).getPropertyValue("--habix-accent-style").
globalThis.__habixCssAccentStyle = "";
globalThis.getComputedStyle = () => ({
  getPropertyValue: (name) =>
    name === "--habix-accent-style" ? globalThis.__habixCssAccentStyle : "",
});

function makeCard(states, config = {}, hassExtra = {}) {
  const calls = [];
  const card = new CardClass();
  card.setConfig(config);
  card.hass = {
    states,
    callService: async (domain, service, data) => {
      calls.push([domain, service, data]);
    },
    ...hassExtra,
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
  assert.match(html, /border-radius: 18px/);
  assert.deepEqual(buttons.map((b) => b.label), ["Segna fuori"]);
  await buttons[0].click();
  assert.deepEqual(calls, [
    ["button", "press", { entity_id: "button.bidone_segna_fuori" }],
  ]);
  assert.equal(buttons[0].disabled, true, "doppio tocco bloccato");
}

// 2) Fuori (giorno del ritiro): chip ok con ora + ritirato/annulla.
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
  assert.match(html, /chip ok">✓ Fuori dalle 20:14 · da ritirare solo 🍌 Umido</);
  assert.equal(html.match(/Plastica/g).length, 1, "tipi una sola volta");
  assert.match(html, /Prossima raccolta:/);
  assert.deepEqual(buttons.map((b) => b.label), ["Segna ritirato", "Annulla"]);
  await buttons[1].click();
  assert.deepEqual(calls, [
    ["button", "press", { entity_id: "button.bidone_annulla_conferma" }],
  ]);
}

// 3) Ritirato: chip neutra, nessun pulsante, prossima raccolta.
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
  assert.match(html, /chip done">Bidone ritirato</);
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

// Solo-fuori (sacchetto): fuori confermato, nessun pulsante ritiro.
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

// Ritiro di tutti i tipi: nessun sottoinsieme, chip senza tipi.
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
  assert.match(html, /chip ok">✓ Fuori dalle 20:14 · da ritirare</);
  assert.equal(html.match(/Umido/g).length, 1, "tipi una sola volta");
  assert.deepEqual(buttons.map((b) => b.label), ["Segna ritirato", "Annulla"]);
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

// Alias legacy: stessa resa del nuovo tipo.
{
  const legacy = new LegacyCardClass();
  legacy.setConfig({});
  legacy.hass = { states: base, callService: async () => {} };
  assert.match(legacy.shadowRoot.innerHTML, /Stasera porta fuori:/);
}

// getStubConfig: sceglie il sensore rifiuti reale se presente.
{
  // Nome predefinito preferito, con prossima raccolta e bidone coerenti.
  assert.deepEqual(
    CardClass.getStubConfig({
      states: {
        "sensor.casa_rifiuti_domani": ent("sensor.casa_rifiuti_domani", "1"),
        "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "fuori"),
        ...base,
      },
    }),
    {
      entity: "sensor.rifiuti_domani",
      entity_next: "sensor.prossima_raccolta_rifiuti",
      entity_bidone: "sensor.bidone_raccolta",
    }
  );
  // Solo prefisso dispositivo: sceglie quello e i suoi compagni.
  assert.deepEqual(
    CardClass.getStubConfig({
      states: {
        "sensor.casa_rifiuti_domani": ent("sensor.casa_rifiuti_domani", "1"),
        "sensor.casa_prossima_raccolta_rifiuti": ent(
          "sensor.casa_prossima_raccolta_rifiuti",
          iso(domani)
        ),
        "sensor.altra_bidone_raccolta": ent(
          "sensor.altra_bidone_raccolta",
          "fuori"
        ),
      },
    }),
    {
      entity: "sensor.casa_rifiuti_domani",
      entity_next: "sensor.casa_prossima_raccolta_rifiuti",
    }
  );
  // Sensore disponibile preferito a uno unavailable.
  assert.equal(
    CardClass.getStubConfig({
      states: {
        "sensor.aaa_rifiuti_domani": ent("sensor.aaa_rifiuti_domani", "unavailable"),
        "sensor.zzz_rifiuti_domani": ent("sensor.zzz_rifiuti_domani", "0"),
      },
    }).entity,
    "sensor.zzz_rifiuti_domani"
  );
  // Nessun sensore (o niente hass): configurazione vuota.
  assert.deepEqual(CardClass.getStubConfig({ states: {} }), {});
  assert.deepEqual(CardClass.getStubConfig(), {});
  // Anche l'alias legacy eredita stub ed editor.
  assert.equal(
    LegacyCardClass.getStubConfig({ states: base }).entity,
    "sensor.rifiuti_domani"
  );
}

console.log("test_card.mjs: alias legacy e stub config OK");

// Editor visivo: entity/title reali, altre opzioni preservate,
// valori vuoti rimossi (ricerca automatica / titolo predefinito).
{
  const editor = CardClass.getConfigElement();
  assert.ok(editor instanceof registry.get("waste-collection-calendar-card-editor"));
  editor.setConfig({
    type: "custom:waste-collection-calendar-card",
    entity: "sensor.rifiuti_domani",
    title: "Rifiuti",
    show_bidone: false,
    entity_next: "sensor.prossima_raccolta_rifiuti",
  });
  editor.hass = { states: base };
  const host = editor.shadowRoot._host;
  assert.equal(host.querySelector("#entity").value, "sensor.rifiuti_domani");
  assert.equal(host.querySelector("#title").value, "Rifiuti");

  host.querySelector("#title").value = "  Raccolta  ";
  host.querySelector("#title").change();
  assert.equal(editor._dispatched.type, "config-changed");
  assert.deepEqual(editor._dispatched.detail.config, {
    type: "custom:waste-collection-calendar-card",
    entity: "sensor.rifiuti_domani",
    title: "Raccolta",
    show_bidone: false,
    entity_next: "sensor.prossima_raccolta_rifiuti",
  });

  // Svuotando entrambi i campi le chiavi spariscono, il resto resta.
  editor.setConfig(editor._dispatched.detail.config);
  const host3 = editor.shadowRoot._host;
  host3.querySelector("#entity").value = "";
  host3.querySelector("#title").value = "   ";
  host3.querySelector("#entity").change();
  assert.deepEqual(editor._dispatched.detail.config, {
    type: "custom:waste-collection-calendar-card",
    show_bidone: false,
    entity_next: "sensor.prossima_raccolta_rifiuti",
  });
}

console.log("test_card.mjs: editor visivo OK");

// Riga pannolini: solo se attiva e domani ammesso, conferma separata.
{
  const { html, buttons, calls } = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "da_confermare", {
      data_raccolta: iso(domani),
      rifiuti: ["secco", "umido"],
      rifiuti_fuori: ["secco", "umido"],
      rifiuti_rientro: ["umido"],
      azione_richiesta: "porta_fuori",
      pannolini_attivi: true,
      pannolini_domani: true,
      pannolini_raccolte: ["secco", "umido"],
      pannolini_nota: "Sacco dedicato accanto al bidone",
      pannolini_conferma: true,
      pannolini_stato: "da_confermare",
    }),
    "button.pannolini_segna_fuori": ent("button.pannolini_segna_fuori", "unknown"),
  });
  assert.match(html, /👶/);
  assert.match(html, /Pannolini/);
  assert.match(html, /Con secco o umido · sacco dedicato accanto al bidone/);
  const panBtn = buttons.find((b) => b.dataset.azione === "pannolini_fuori");
  assert.ok(panBtn, "pulsante pannolini presente");
  await panBtn.click();
  assert.deepEqual(calls.at(-1), [
    "button", "press", { entity_id: "button.pannolini_segna_fuori" },
  ]);
  // Spenta: nessuna riga.
  const off = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "da_confermare", {
      data_raccolta: iso(domani), rifiuti: ["secco"],
      rifiuti_fuori: ["secco"], azione_richiesta: "porta_fuori",
      pannolini_attivi: false, pannolini_domani: false,
    }),
  });
  assert.doesNotMatch(off.html, /Pannolini/);
  // Confermata: pulsante ✓ Fuori che annulla.
  const done = makeCard({
    ...base,
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", "fuori", {
      data_raccolta: iso(domani), rifiuti: ["secco", "umido"],
      rifiuti_fuori: ["secco", "umido"], rifiuti_rientro: ["umido"],
      azione_richiesta: "riporta_dentro",
      pannolini_attivi: true, pannolini_domani: true,
      pannolini_raccolte: ["secco", "umido"], pannolini_nota: "",
      pannolini_conferma: true, pannolini_stato: "fuori",
    }),
  });
  assert.match(done.html, /✓ Fuori/);
  assert.ok(done.buttons.some((b) => b.dataset.azione === "pannolini_annulla"));
}
console.log("test_card.mjs: pannolini OK");

// Ecocentro: mai nella card quotidiana; in modale collassabile chiuso.
{
  const days = {
    lunedi: [], martedi: [["14:00", "17:00"]], mercoledi: [],
    giovedi: [["14:00", "17:00"]], venerdi: [],
    sabato: [["09:00", "12:00"], ["14:00", "17:00"]], domenica: [],
  };
  const states = {
    ...base,
    "sensor.prossima_raccolta_rifiuti": ent(
      "sensor.prossima_raccolta_rifiuti", iso(domani), {
        rifiuti: ["umido"],
        prossime_raccolte: [{ data: iso(domani), rifiuti: ["umido"] }],
        ecocentri: {
          show: true, mode: "auto", recognized: true,
          source_url: "https://example.test/calendario.pdf", year: 2026,
          centers: [{
            name: "Ecocentro Mozzecane", address: "", notes: ["Documento richiesto"],
            seasons: [{ label: "Ottobre – Maggio", months: [10,11,12,1,2,3,4,5], days }],
          }],
        },
      }),
  };
  const { card, html } = makeCard(states);
  assert.doesNotMatch(html, /Ecocentro Mozzecane/);
  card._openModal();
  const modal = card.shadowRoot.innerHTML;
  assert.match(modal, /Ecocentro Mozzecane/);
  assert.match(modal, /data-eco-toggle="0"/);
  assert.match(modal, /aria-expanded="false"/);
  assert.match(modal, /id="waste-eco-0" hidden/);
  assert.match(modal, /tocca per gli orari/);
  card._ecoOpen.add(0);
  card._lastRender = "";
  card._render();
  assert.match(card.shadowRoot.innerHTML, /aria-expanded="true"/);
  assert.match(card.shadowRoot.innerHTML, /Automatico da PDF/);
}
console.log("test_card.mjs: ecocentro collassabile OK");

// Stile accenti Habix B: opt-in, classico invariato senza opzione.
{
  const classic = makeCard(base);
  assert.match(classic.html, /<ha-icon class="icon" icon="mdi:recycle"><\/ha-icon>/);
  assert.doesNotMatch(classic.html, /class="icon habix"/);
  const invalido = makeCard(base, { accent_style: "altro" });
  assert.doesNotMatch(invalido.html, /class="icon habix"/);
  // Senza sensore bidone ma raccolta domani: da esporre ambra,
  // nessun chip/pulsante inventato (degrado esistente).
  const habix = makeCard(base, { accent_style: "habix" });
  assert.match(
    habix.html,
    /<span class="icon habix accent-colorata stato-da-confermare"><ha-icon icon="mdi:recycle"><\/ha-icon><\/span>/
  );
  assert.match(habix.html, /<ha-card class="habix accent-colorata stato-da-confermare"/);
  assert.doesNotMatch(habix.html, /class="chip/);
  assert.equal(habix.buttons.length, 0);
  // Tile 48x48 raggio 14, icona bianca 28, testi allineati.
  assert.match(habix.html, /\.icon\.habix \{[\s\S]*?width: 48px; height: 48px; flex: 0 0 48px; border-radius: 14px;[\s\S]*?background: #46545e; color: #fff;/);
  assert.match(habix.html, /\.icon\.habix ha-icon \{[\s\S]*?--mdc-icon-size: 28px; width: 28px; height: 28px;[\s\S]*?color: #fff;/);
  assert.match(habix.html, /ha-card\.habix \{ min-height: 92px; \}/);
  assert.match(habix.html, /ha-card\.habix \.row \{ gap: 14px; \}/);
  assert.match(habix.html, /ha-card\.habix \.texts \{ flex: 1; \}/);
  // Colori stato dal render approvato.
  assert.match(habix.html, /\.icon\.habix\.stato-da-confermare \{ background: #a86a08; \}/);
  assert.match(habix.html, /\.icon\.habix\.stato-fuori \{ background: #1f6f63; \}/);
  assert.match(habix.html, /\.icon\.habix\.stato-ritirata \{ background: #2f5f7f; \}/);
  assert.match(habix.html, /\.icon\.habix\.stato-neutra \{ background: #46545e; \}/);
  assert.match(habix.html, /ha-card\.habix \.chip\.warn \{[\s\S]*?color: #fbbf24;/);
  assert.match(habix.html, /ha-card\.habix \.chip\.ok \{[\s\S]*?color: #34d399;/);
  assert.match(habix.html, /ha-card\.habix \.actions button\.primary \{[\s\S]*?background: #34d399; color: #fff;/);
  // Classico: nessuna classe habix/stato sulla card.
  assert.doesNotMatch(classic.html, /<ha-card class=/);
  assert.doesNotMatch(classic.html, /stato-(da-confermare|fuori|ritirata|neutra)">/);
  // Testi invariati rispetto al classico.
  assert.match(habix.html, /Raccolta differenziata/);
  assert.match(habix.html, /Stasera porta fuori:/);
  // Editor: assente = Automatico (tema), gli stili espliciti si
  // salvano (classico incluso), Automatico rimuove la chiave.
  const editor = CardClass.getConfigElement();
  editor.setConfig({
    type: "custom:waste-collection-calendar-card",
    show_bidone: false,
  });
  editor.hass = { states: base };
  let host = editor.shadowRoot._host;
  assert.equal(host.querySelector("#accent_style").value, "auto");
  assert.match(host.innerHTML, /Automatico \(tema\)/);
  assert.match(host.innerHTML, />Neutra</);
  assert.match(host.innerHTML, />Colorata</);
  assert.match(host.innerHTML, />Classico</);
  host.querySelector("#accent_style").value = "colorata";
  host.querySelector("#accent_style").change();
  assert.deepEqual(editor._dispatched.detail.config, {
    type: "custom:waste-collection-calendar-card",
    show_bidone: false,
    accent_style: "colorata",
  });
  editor.setConfig(editor._dispatched.detail.config);
  host = editor.shadowRoot._host;
  assert.equal(host.querySelector("#accent_style").value, "colorata");
  host.querySelector("#accent_style").value = "classic";
  host.querySelector("#accent_style").change();
  assert.deepEqual(editor._dispatched.detail.config, {
    type: "custom:waste-collection-calendar-card",
    show_bidone: false,
    accent_style: "classic",
  });
  editor.setConfig(editor._dispatched.detail.config);
  host = editor.shadowRoot._host;
  assert.equal(host.querySelector("#accent_style").value, "classic");
  host.querySelector("#accent_style").value = "auto";
  host.querySelector("#accent_style").change();
  assert.deepEqual(editor._dispatched.detail.config, {
    type: "custom:waste-collection-calendar-card",
    show_bidone: false,
  });
  // Alias legacy habix: mostrato come Colorata, salvato normalizzato.
  editor.setConfig({
    type: "custom:waste-collection-calendar-card",
    accent_style: "habix",
  });
  host = editor.shadowRoot._host;
  assert.equal(host.querySelector("#accent_style").value, "colorata");
  host.querySelector("#title").value = "Rifiuti";
  host.querySelector("#title").change();
  assert.deepEqual(editor._dispatched.detail.config, {
    type: "custom:waste-collection-calendar-card",
    accent_style: "colorata",
    title: "Rifiuti",
  });
  // Classico esplicito preservato modificando altri campi.
  editor.setConfig({
    type: "custom:waste-collection-calendar-card",
    accent_style: "classic",
  });
  host = editor.shadowRoot._host;
  host.querySelector("#title").value = "Rifiuti";
  host.querySelector("#title").change();
  assert.equal(editor._dispatched.detail.config.accent_style, "classic");
}

// Habix B: mappa stati reali -> colore tile, chip e pulsanti esistenti.
{
  const habixCfg = { accent_style: "habix" };
  const bidone = (state, attributes = {}) => ({
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", state, attributes),
  });
  const domaniAttrs = {
    data_raccolta: iso(domani), rifiuti: ["umido", "plastica"],
    rifiuti_fuori: ["umido", "plastica"], rifiuti_rientro: ["umido"],
    azione_richiesta: "porta_fuori",
  };
  // Da confermare: ambra, chip warn, Segna fuori.
  let r = makeCard({ ...base, ...bidone("da_confermare", domaniAttrs) }, habixCfg);
  assert.match(r.html, /icon habix accent-colorata stato-da-confermare/);
  assert.match(r.html, /chip warn">Da confermare fuori</);
  assert.deepEqual(r.buttons.map((b) => b.label), ["Segna fuori"]);
  // Fuori con ritiro: verde, chip ok con ora, Segna ritirato/Annulla.
  r = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    ...bidone("fuori", {
      data_raccolta: iso(oggi), rifiuti: ["umido"], rifiuti_fuori: ["umido"],
      rifiuti_rientro: ["umido"], azione_richiesta: "riporta_dentro",
      fuori_il: fuoriIeriSera.toISOString(),
    }),
  }, habixCfg);
  assert.match(r.html, /icon habix accent-colorata stato-fuori/);
  assert.match(r.html, /chip ok">✓ Fuori dalle 20:14 · da ritirare</);
  assert.deepEqual(r.buttons.map((b) => b.label), ["Segna ritirato", "Annulla"]);
  // Fuori solo-fuori: verde, solo Annulla (nessun ritiro inventato).
  r = makeCard({
    ...base, ...bidone("fuori", {
      data_raccolta: iso(oggi), rifiuti: ["plastica"],
      rifiuti_fuori: ["plastica"], rifiuti_rientro: [],
      azione_richiesta: "nessuna", fuori_il: fuoriIeriSera.toISOString(),
    }),
  }, habixCfg);
  assert.match(r.html, /icon habix accent-colorata stato-fuori/);
  assert.deepEqual(r.buttons.map((b) => b.label), ["Annulla"]);
  // Ritirata/completata: blu, chip done, nessun pulsante.
  r = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    ...bidone("rientrato", {
      data_raccolta: iso(oggi), rifiuti: ["umido"],
      rifiuti_rientro: ["umido"], azione_richiesta: "nessuna",
    }),
  }, habixCfg);
  assert.match(r.html, /icon habix accent-colorata stato-ritirata/);
  assert.match(r.html, /chip done">Bidone ritirato</);
  assert.equal(r.buttons.length, 0);
  // Nessun ritiro domani: neutra, nessun chip/pulsante.
  r = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    ...bidone("nessuna_raccolta", {}),
  }, habixCfg);
  assert.match(r.html, /icon habix accent-colorata stato-neutra/);
  assert.match(r.html, /Domani non è previsto alcun ritiro/);
  assert.doesNotMatch(r.html, /class="chip/);
  assert.equal(r.buttons.length, 0);
  // Non classificabile (bidone unavailable, domani vuoto): neutra.
  r = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    ...bidone("unavailable", {}),
  }, habixCfg);
  assert.match(r.html, /icon habix accent-colorata stato-neutra/);
  // Sensore rifiuti assente: neutra, testo esistente.
  r = makeCard({}, habixCfg);
  assert.match(r.html, /icon habix accent-colorata stato-neutra/);
  assert.match(r.html, /Sensore rifiuti non trovato/);
  // show_bidone false con raccolta domani: ambra da esporre, niente chip.
  r = makeCard(
    { ...base, ...bidone("da_confermare", domaniAttrs) },
    { accent_style: "habix", show_bidone: false }
  );
  assert.match(r.html, /icon habix accent-colorata stato-da-confermare/);
  assert.doesNotMatch(r.html, /class="chip/);
  assert.equal(r.buttons.length, 0);
  // Classico negli stessi stati: nessuna tile/stato Habix.
  r = makeCard({ ...base, ...bidone("fuori", {
    data_raccolta: iso(oggi), rifiuti: ["umido"], rifiuti_fuori: ["umido"],
    rifiuti_rientro: ["umido"], azione_richiesta: "riporta_dentro",
    fuori_il: fuoriIeriSera.toISOString(),
  }) });
  assert.match(r.html, /<ha-icon class="icon" icon="mdi:recycle"><\/ha-icon>/);
  assert.doesNotMatch(r.html, /<ha-card class=/);
}
console.log("test_card.mjs: stati Habix B OK");

console.log("test_card.mjs: stile accenti Habix B OK");

// Risoluzione stile: esplicito vince, auto/assente segue tema
// (variabile CSS --habix-accent-style, poi nome tema), altrimenti
// classico invariato. Neutra A: tile scura, chip/pulsanti colorati.
{
  const bidone = (state, attributes = {}) => ({
    "sensor.bidone_raccolta": ent("sensor.bidone_raccolta", state, attributes),
  });
  const domaniAttrs = {
    data_raccolta: iso(domani), rifiuti: ["umido", "plastica"],
    rifiuti_fuori: ["umido", "plastica"], rifiuti_rientro: ["umido"],
    azione_richiesta: "porta_fuori",
  };
  const tema = (theme) => ({ themes: { theme, darkMode: true } });
  const conVar = (value, fn) => {
    globalThis.__habixCssAccentStyle = value;
    try { return fn(); } finally { globalThis.__habixCssAccentStyle = ""; }
  };

  // Espliciti: neutra/colorata/habix/classic.
  let r = makeCard({ ...base, ...bidone("da_confermare", domaniAttrs) },
    { accent_style: "neutra" });
  assert.match(r.html, /<ha-card class="habix accent-neutra stato-da-confermare"/);
  assert.match(r.html, /icon habix accent-neutra stato-da-confermare/);
  assert.match(r.html, /\.icon\.habix\.accent-neutra,[\s\S]*?background: var\(--secondary-background-color, #232527\);/);
  assert.match(r.html, /chip warn">Da confermare fuori</);
  assert.deepEqual(r.buttons.map((b) => b.label), ["Segna fuori"]);
  r = makeCard(base, { accent_style: "colorata" });
  assert.match(r.html, /icon habix accent-colorata stato-da-confermare/);
  r = makeCard(base, { accent_style: "habix" });
  assert.match(r.html, /icon habix accent-colorata stato-da-confermare/);
  r = makeCard(base, { accent_style: "classic" });
  assert.match(r.html, /<ha-icon class="icon" icon="mdi:recycle"><\/ha-icon>/);
  assert.doesNotMatch(r.html, /<ha-card class=/);
  r = makeCard(base, { accent_style: "originale" });
  assert.match(r.html, /<ha-icon class="icon" icon="mdi:recycle"><\/ha-icon>/);
  assert.doesNotMatch(r.html, /<ha-card class=/);

  // Neutra in ogni stato: tile sempre scura, chip/pulsanti leggibili.
  r = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    ...bidone("fuori", {
      data_raccolta: iso(oggi), rifiuti: ["umido"], rifiuti_fuori: ["umido"],
      rifiuti_rientro: ["umido"], azione_richiesta: "riporta_dentro",
      fuori_il: fuoriIeriSera.toISOString(),
    }),
  }, { accent_style: "neutra" });
  assert.match(r.html, /icon habix accent-neutra stato-fuori/);
  assert.match(r.html, /chip ok">✓ Fuori dalle 20:14 · da ritirare</);
  assert.deepEqual(r.buttons.map((b) => b.label), ["Segna ritirato", "Annulla"]);
  r = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    ...bidone("rientrato", {
      data_raccolta: iso(oggi), rifiuti: ["umido"],
      rifiuti_rientro: ["umido"], azione_richiesta: "nessuna",
    }),
  }, { accent_style: "neutra" });
  assert.match(r.html, /icon habix accent-neutra stato-ritirata/);
  assert.match(r.html, /chip done">Bidone ritirato</);
  assert.match(r.html, /ha-card\.habix\.accent-neutra\.stato-ritirata \.chip\.done \{[\s\S]*?color: #93c5fd;/);
  r = makeCard({
    ...base,
    "sensor.rifiuti_domani": ent("sensor.rifiuti_domani", "0", { rifiuti: [] }),
    ...bidone("nessuna_raccolta", {}),
  }, { accent_style: "neutra" });
  assert.match(r.html, /icon habix accent-neutra stato-neutra/);
  assert.doesNotMatch(r.html, /class="chip/);

  // Esplicito vince su variabile CSS e nome tema.
  r = conVar("neutra", () =>
    makeCard(base, { accent_style: "classic" }, tema("Habix Neutra")));
  assert.doesNotMatch(r.html, /<ha-card class=/);
  r = conVar("colorata", () =>
    makeCard(base, { accent_style: "neutra" }, tema("Habix Colorata")));
  assert.match(r.html, /accent-neutra/);
  r = conVar("neutra", () =>
    makeCard(base, { accent_style: "habix" }, tema("Habix Neutra")));
  assert.match(r.html, /accent-colorata/);

  // Auto/assente: variabile CSS del tema (anche con virgolette).
  r = conVar("neutra", () => makeCard(base));
  assert.match(r.html, /accent-neutra/);
  r = conVar('"colorata"', () => makeCard(base, { accent_style: "auto" }));
  assert.match(r.html, /accent-colorata/);
  // La variabile vince sul nome tema.
  r = conVar("neutra", () => makeCard(base, {}, tema("Habix Colorata")));
  assert.match(r.html, /accent-neutra/);

  // Auto/assente senza variabile: fallback nome tema.
  r = makeCard(base, {}, tema("Habix Neutra"));
  assert.match(r.html, /accent-neutra/);
  r = makeCard(base, { accent_style: "auto" }, tema("Habix Colorata"));
  assert.match(r.html, /accent-colorata/);
  r = conVar("originale", () => makeCard(base, {}, tema("Habix Colorata")));
  assert.doesNotMatch(r.html, /<ha-card class=/);
  r = makeCard(base, {}, tema("Habix Originale"));
  assert.doesNotMatch(r.html, /<ha-card class=/);
  // Nessun tema Habix: classico invariato.
  for (const extra of [{}, tema("default"), tema("Midnight"), tema("")]) {
    r = makeCard(base, {}, extra);
    assert.match(r.html, /<ha-icon class="icon" icon="mdi:recycle"><\/ha-icon>/);
    assert.doesNotMatch(r.html, /<ha-card class=/);
  }
  // Valore sconosciuto: classico come prima, anche sotto tema Habix.
  r = makeCard(base, { accent_style: "altro" }, tema("Habix Neutra"));
  assert.doesNotMatch(r.html, /<ha-card class=/);

  // Cambio tema a stati invariati: lo stile risolto e' nella firma
  // render, la card si ridisegna da neutra a colorata e a classico.
  const { card } = makeCard(base, {}, tema("Habix Neutra"));
  assert.match(card.shadowRoot.innerHTML, /accent-neutra/);
  card.hass = { states: base, callService: async () => {}, ...tema("Habix Colorata") };
  assert.match(card.shadowRoot.innerHTML, /accent-colorata/);
  card.hass = { states: base, callService: async () => {}, ...tema("default") };
  assert.doesNotMatch(card.shadowRoot.innerHTML, /<ha-card class=/);
}
console.log("test_card.mjs: risoluzione tema Habix A/B/Originale OK");
