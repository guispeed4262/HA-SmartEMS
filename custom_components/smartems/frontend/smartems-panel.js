import {renderPlan, sessions as sessionBoard} from "./energy8.js?v=8.0.0";
import { displayDate } from "./date-display.js?v=7.1.13";
import { showRoof } from "./roof-view.js?v=7.1.3";
import "./vendor/echarts.min.js";
import { showHuawei } from "./huawei-views.js?v=7.1.18";

const seriesInfo = {
  p10: ["Solcast P10", "#a580d9"], p50: ["Solcast P50", "#2c7adb"],
  p90: ["Solcast P90", "#6279c6"], open_meteo: ["Open-Meteo", "#159677"],
  actual: ["Huawei réel", "#e67d36"], pv_dc: ["PV DC", "#db9d25"],
  battery: ["Batterie", "#805de2"], grid: ["Réseau", "#4786a3"], house: ["Maison", "#dd5269"],
};
const decisions = {
  native: "Autoconsommation Huawei",
  consider_preserving_for_peak: "Réserve batterie à envisager pour les heures pleines",
  insufficient_data: "Données insuffisantes",
};
const format = (n, decimals = 2) => Number.isFinite(n)
  ? new Intl.NumberFormat("fr-BE", { maximumFractionDigits: decimals }).format(n) : "—";

function localDate(value, zone) {
  const parts = new Intl.DateTimeFormat("fr", {
    timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(value);
  return ["year", "month", "day"].map(key => parts.find(part => part.type === key).value).join("-");
}

class SmartEMSPanel extends HTMLElement {
  set hass(value) {
    this._hass = value;
    const cards = this.$("huawei")?.querySelectorAll(":scope > :not(.overview-totals), :scope > .overview-totals > *");
    for (const card of cards || []) card.hass = value;
    if (this.data && this.page === "battery") this.showEnergyDetails(this.page);
    if (this.isConnected && !this.timer) this.start();
  }

  connectedCallback() {
    if (!this.shadowRoot) this.render();
    if (this._hass && !this.timer) this.start();
  }

  disconnectedCallback() {
    clearInterval(this.timer);
    this.timer = null;
    this.request = (this.request || 0) + 1;
    this.resize?.disconnect();
    this.chart?.dispose();
    this.chart = null;
  }

  render() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;color:var(--primary-text-color);background:var(--primary-background-color);min-height:100%}
        main{max-width:1320px;margin:auto;padding:20px;box-sizing:border-box;font:inherit}
        header,.controls{display:flex;flex-wrap:wrap;align-items:center;gap:12px}
        h1{font-size:24px;margin:6px 0} header{justify-content:space-between}
        header>div{display:flex;align-items:center;gap:10px}
        .controls,.tiles{margin:16px 0}
        .tiles{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(108px,1fr);gap:8px;overflow-x:auto;align-items:stretch}
        .tiles article{padding:9px 10px;display:grid;align-content:space-between;gap:4px;line-height:1.2}
        .tiles small{font-size:.75rem}
        .tiles strong{display:block;font-size:.95rem;font-variant-numeric:tabular-nums;overflow-wrap:break-word}
        article,section{padding:16px;border:1px solid var(--divider-color);border-radius:12px;background:var(--card-background-color)}
        nav{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
        nav[hidden]{display:none}
        nav a{color:var(--primary-color);padding:10px}
        nav button[aria-pressed=true]{border-color:var(--primary-color);color:var(--primary-color)}
        #huawei:not([hidden]){display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:16px;align-items:start}
        #huawei[data-view="roof"]:not([hidden]){grid-template-columns:minmax(0,1fr)}
        main:has(#huawei[data-view="overview"]:not([hidden])){max-width:none}
        #huawei[data-view="overview"]:not([hidden]){
          grid-template-columns:repeat(6,minmax(0,1fr));
          grid-template-areas:
            "grid-power grid-power today today battery battery"
            "production production production flow flow flow"
            "consumption consumption consumption consumption consumption consumption"
            "totals totals totals totals totals totals";
          gap:10px;
        }
        #huawei[data-view="overview"] > *{min-width:0}
        #huawei[data-view="overview"] > :is(hui-tile-card,smartems-grid-power,smartems-daily-production,smartems-battery-summary){align-self:stretch}
        @media(min-width:821px){#huawei[data-view="overview"] > smartems-energy-flow{align-self:stretch}}
        #huawei smartems-consumption-card{grid-area:consumption}
        .overview-totals{grid-area:totals;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,165px),1fr));gap:10px}
        @media(max-width:820px){
          #huawei[data-view="overview"]:not([hidden]){
            grid-template-columns:repeat(3,minmax(0,1fr));
            grid-template-areas:
              "grid-power today battery"
              "production production production"
              "flow flow flow"
              "consumption consumption consumption"
              "totals totals totals";
          }
        }
        @media(max-width:520px){
          #huawei[data-view="overview"]:not([hidden]){
            grid-template-columns:minmax(0,1fr) minmax(0,1fr);
            grid-template-areas:
              "grid-power grid-power"
              "today battery"
              "production production"
              "flow flow"
              "consumption consumption"
              "totals totals";
          }
        }
        small,#status{color:var(--secondary-text-color)}
        button,input,select{font:inherit;background:var(--card-background-color);color:inherit;border:1px solid var(--divider-color);border-radius:8px;padding:8px;min-height:40px;box-sizing:border-box}
        .date-navigation{display:inline-flex;align-items:center;gap:6px}
        .date-navigation button{min-width:40px}
        button{cursor:pointer} button:disabled{cursor:default;opacity:.5}
        #chart{height:clamp(340px,55vh,620px);width:100%}
        .table-scroll{overflow:auto;margin-top:12px}
        summary{cursor:pointer;font-weight:600;padding-block:6px}
        #reliability-periods button[aria-pressed=true]{border-color:var(--primary-color);color:var(--primary-color)}
        table{width:100%;border-collapse:collapse;white-space:nowrap}
        td,th{text-align:right;padding:8px;border-top:1px solid var(--divider-color)}
        td:first-child,th:first-child{text-align:left}
      </style>
      <main>
        <header><div><button id="menu" aria-label="Ouvrir le menu Home Assistant">☰</button><h1>SmartEMS</h1></div><small id="pilot-status">Simulation</small></header>
        <p id="panel-access" role="status" hidden></p>
        <nav id="view-navigation" aria-label="Vues SmartEMS" hidden>
          <button data-page="overview">Vue générale</button>
          <button data-page="forecast">Prévisions et simulation</button>
          <button data-page="plan">Plan 48 h et bilans</button>
          <button data-page="battery">Batterie</button>
          <button data-page="ev">Recharge EV</button>
          <button data-page="roof">Panneaux</button>
          <button data-page="inverters">Onduleurs</button>
          <button data-page="history">Historique</button>
          <a id="legacy-dashboard" hidden>Tableau photovoltaïque d’origine</a>
        </nav>
        <div id="huawei" hidden></div>
        <div id="forecast">
        <div class="tiles" id="tiles" role="region" aria-label="Indicateurs des prévisions" tabindex="0"></div>
        <section>
          <div class="controls">
            <div class="date-navigation" role="group" aria-label="Navigation par date">
              <button type="button" id="previous-date" aria-label="Jour précédent" title="Jour précédent">‹</button>
              <smartems-date-display><input id="date" type="date" aria-label="Date des prévisions"></smartems-date-display>
              <button type="button" id="next-date" aria-label="Jour suivant" title="Jour suivant">›</button>
            </div>
            <button id="today">Aujourd’hui</button><button id="tomorrow">Demain</button>
            <label>Capture <select id="reference"><option value="latest">Dernière</option><option value="morning">Matin</option><option value="previous">Veille</option></select></label>
            <label>Vue <select id="view"><option value="forecast">Prévisions et réel</option><option value="power">Puissances</option></select></label>
            <label>Graphique <select id="type"><option value="line" selected>Courbes</option><option value="bar">Histogramme</option></select></label>
            <button id="export" disabled>Exporter en CSV</button>
          </div>
          <div id="status" role="status"></div><div id="chart" aria-label="Graphique énergétique"></div>
        </section>
        <section id="hourly-section">
          <details>
            <summary>Données horaires · kWh</summary>
            <div class="table-scroll">
              <table><thead><tr><th>Heure</th><th>P10</th><th>P50</th><th>P90</th><th>Open-Meteo</th><th>Huawei</th><th>Écart Solcast / Open-Meteo</th></tr></thead><tbody id="hourly"></tbody></table>
            </div>
            <small>Écart = prévision moins production mesurée. Solcast utilise P50.</small>
          </details>
        </section>
        <section>
          <details open>
            <summary>Fiabilité journalière</summary>
            <div id="reliability-periods" class="controls" role="group" aria-label="Période de fiabilité">
              <button data-period="7">7 j</button><button data-period="30" aria-pressed="true">30 j</button>
              <button data-period="90">90 j</button><button data-period="365">365 j</button>
            </div>
            <div class="table-scroll">
              <table><thead><tr><th>Référence</th><th>Jours communs</th><th>MAE Solcast</th><th>MAE Open-Meteo</th><th>Biais Solcast / Open-Meteo</th><th>Meilleur</th></tr></thead><tbody id="accuracy"></tbody></table>
            </div>
            <small id="accuracy-period"></small>
            <small>MAE = erreur absolue moyenne en kWh. Un biais positif indique une surestimation. Seuls les jours terminés avec deux références fraîches sont comparés.</small>
          </details>
        </section>
        <section id="replay-section">
          <h3>Gain simulé de la réserve batterie</h3>
          <div class="tiles" id="replay"></div>
          <small id="replay-coverage"></small>
          <small>Comparaison avec Huawei. Seule la décharge reportée des heures creuses aux heures pleines est comptée. La charge réseau et l’injection restent hors de ce calcul.</small>
        </section>
        <section><details open><summary>Chronologie des décisions SmartEMS</summary>
          <div class="controls"><label>Module <select id="audit-module"><option value="all">Tous les EMS</option><option value="battery">Battery EMS</option><option value="solar">Solar EMS</option><option value="ev">EV EMS</option></select></label></div>
          <small>Les commandes EV sont contrôlées par les mesures Smappee. Les projections solaires restent simulées.</small>
          <ul id="audit" style="list-style:none;padding:0"></ul></details></section><section><details><summary>Blocages et erreurs <span id="audit-error-count"></span></summary><ul id="audit-errors" style="list-style:none;padding:0"></ul></details></section>
        </div>
      </main>`;
    this.$("menu").onclick = () => this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
    this.$("previous-date").onclick = () => this.shiftDate(-1);
    this.$("next-date").onclick = () => this.shiftDate(1);
    this.$("today").onclick = () => this.choose(0);
    this.$("tomorrow").onclick = () => this.choose(1);
    for (const id of ["date", "reference"]) this.$(id).onchange = () => this.load();
    for (const id of ["type", "view"]) this.$(id).onchange = () => this.plot();
    this.$("export").onclick = () => this.exportCsv();
    this.$("audit-module").onchange = () => this.renderAudit();
    for (const button of this.shadowRoot.querySelectorAll("[data-period]")) {
      button.onclick = () => {
        this.reliabilityPeriod = Number(button.dataset.period);
        this.renderAccuracy();
      };
    }
    for (const button of this.shadowRoot.querySelectorAll("[data-page]")) {
      button.onclick = () => this.showPage(button.dataset.page);
    }
  }

  $(id) { return this.shadowRoot?.getElementById(id); }

  showPage(page) {
    this.page = page;
    const forecast = page === "forecast";
    this.$("huawei").dataset.view = page;
    this.$("huawei").hidden = forecast;
    this.$("forecast").hidden = !forecast;
    for (const button of this.shadowRoot.querySelectorAll("[data-page]")) {
      button.setAttribute("aria-pressed", String(button.dataset.page === page));
    }
    this.huaweiRequest = (this.huaweiRequest || 0) + 1;
    if (forecast) this.plot();
    else if (page === "roof") showRoof(this);
    else if (this.data && ["ev", "battery"].includes(page)) this.showEnergyDetails(page);
    else if (this.data && page === "plan") renderPlan(this);
    else if (this.data) showHuawei(this, page);
  }

  moduleStatus(key) {
    const control = this.data.control;
    const mode = control.modes?.[key];
    if (mode==="disabled") return "Désactivé";
    if (mode!=="real") return "Simulation";
    if (control.armed) return "Réel · armé";
    return control.dirty ? "Vérifier le retour" : "Simulation · réel non armé";
  }

  showEnergyDetails(page) {
    const box = this.$("huawei");
    const states = this._hass?.states || {};
    const config = this.data?.sources || {};
    const section = (title, rows) => {
      const card = document.createElement("article");
      const heading = document.createElement("h3");
      heading.textContent = title;
      card.append(heading);
      for (const [label, value] of rows) {
        const row = document.createElement("p");
        const name = document.createElement("small");
        name.textContent = label + " : ";
        const strong = document.createElement("strong");
        strong.textContent = value ?? "—";
        row.append(name, strong);
        card.append(row);
      }
      return card;
    };
    const display = state => !state || ["unknown", "unavailable"].includes(state.state)
      ? "—" : state.state + (state.attributes?.unit_of_measurement ? " " + state.attributes.unit_of_measurement : "");
    const numeric = state => state && !["unknown","unavailable",""].includes(state.state) && Number.isFinite(Number(state.state)) ? Number(state.state) : null;
    const fmt = (n, unit) => Number.isFinite(n) ? n.toLocaleString("fr-BE", {maximumFractionDigits:2}) + " " + unit : "—";
    if (page === "battery") {
      const soc = numeric(states[config.battery_soc]);
      const capacity = Number(this.data?.battery_capacity);
      const powerState = states[config.battery_power];
      const rawPower = numeric(powerState);
      const watts = rawPower === null ? null : powerState.attributes?.unit_of_measurement === "kW" ? rawPower * 1000 : powerState.attributes?.unit_of_measurement === "W" ? rawPower : null;
      const stored = soc !== null && soc >= 0 && soc <= 100 && capacity > 0 ? capacity * soc / 100 : null;
      const limits = this.data.sim_limits || {};
      const source = key => states[config[key]];
      const read = key => config[key] ? (numeric(source(key)) === null && ["unavailable","unknown",undefined].includes(source(key)?.state) ? "Indisponible · "+config[key] : display(source(key))) : "À sélectionner dans les options";
      const minimum = numeric(source("soc_floor"));
      const minSoc = minimum ?? limits.minimum_soc;
      const usable = stored !== null && minSoc !== null && minSoc >= 0 && minSoc <= 100 ? Math.max(0, stored - capacity * minSoc / 100) : null;
      const autonomy = usable !== null && watts < 0 ? usable * 1000 / -watts : null;
      const summary = document.createElement("smartems-battery-summary");
      summary.setConfig({level: config.battery_soc, batteryPower: config.battery_power, capacity: this.data?.battery_capacity});
      summary.hass = this._hass;
      box.replaceChildren(summary, section("Mesures batterie", [
        ["SOC", display(states[config.battery_soc])],
        ["Puissance", display(states[config.battery_power])],
        ["Capacité", this.data?.battery_capacity != null ? this.data.battery_capacity + " kWh" : "—"],
        ["Énergie stockée", fmt(stored, "kWh")],
        [minimum == null ? "Énergie utilisable estimée (seuil EMS)" : "Énergie utilisable", fmt(usable, "kWh")],
        ["Autonomie à puissance constante", watts === 0 ? "Au repos" : watts > 0 ? "En charge" : fmt(autonomy, "h")],
        ["SOC minimum Huawei", read("soc_floor")], ["SOC maximum Huawei", read("soc_ceiling")],
        ["Limite de charge Huawei", read("charge_limit")],
        ["Limite de décharge Huawei", read("discharge_limit")],
        ["Charge réseau Huawei", read("grid_enabled")],
        ["Seuil EMS", fmt(limits.minimum_soc, "%")],
        ["Plafonds EMS charge / décharge", fmt(limits.charge_kw,"kW")+" / "+fmt(limits.max_discharge_kw,"kW")],
        ["Pilotage", this.moduleStatus("battery")],
      ]));
      return;
    }
    const { ev_finance: daily, ev_periods: periods, ev_sessions: sessions = [], live } = this.data;
    const when = value => {
      const dt = new Date(value);
      return value && Number.isFinite(+dt) ? dt.toLocaleString("fr-BE", {timeZone:this.data.zone}) : "—";
    };
    const summary = (label, record) => {
      if (!record?.observed_minutes) return section(label, [["Compteur EV", "Aucun intervalle exploitable"]]);
      const complete = Math.abs(record.energy - record.priced_kwh) < 1e-6;
      return section(label, [
        ["Relevés exploitables", fmt(record.observed_minutes / 60, "h")],
        ["Consommation", fmt(record.energy, "kWh")],
        ...[["Solaire","solar"],["Batterie","battery"],["Réseau HP","peak"],["Réseau HC","offpeak"],["Indéterminé","unattributed_kwh"]]
          .map(([name,key]) => [name, fmt(record[key], "kWh")]),
        ["Remboursement", fmt(record.reimbursement, "€")],
        ["Coût estimé hors batterie et indéterminé", fmt(record.estimated_cost, "€")],
        ["Solde estimé", complete ? fmt(record.reimbursement-record.estimated_cost,"€") : "Coût incomplet"]
      ]);
    };
    const history = section("Sessions enregistrées jusqu’au " + this.loadedDate,
      sessions.length ? sessions.map(s => [when(s.start), fmt(s.energy,"kWh")+" · "+(s.end ? when(s.end) : "fin inconnue")]) :
      [["Historique", "Aucune session horodatée"]]);
    history.style.cssText = "max-height:420px;overflow:auto";
    const nav = section("Date du bilan", []);
    const picker = document.createElement("input");
    picker.type = "date";
    picker.value = this.loadedDate;
    picker.max = this.data.today;
    picker.onchange = () => {
      if (!picker.value) return;
      this.$("date").value = picker.value;
      this.load();
    };
    nav.append(picker);
    const latest = sessions[0];
    const evRead = key => !config[key] ? "À configurer" : display(states[config[key]]) === "—" ? "Indisponible · "+config[key] : display(states[config[key]]);
    const link = states[config.ev_connected]?.state;
    const vehicle = ["A","off"].includes(link) ? "Débranché" : ["on","B","C","D"].includes(link) ? "Branché" : evRead("ev_connected");
    const cards = [
      nav, sessionBoard(this.data),
      section("État EV", [
        ["Puissance", evRead("ev_power")], ["Compteur", evRead("ev_energy")],
        ["Véhicule branché", vehicle],
        ["Remboursement actuel", Number.isFinite(live?.reimbursement) ? live.reimbursement+" €/kWh" : "—"],
        ["Pilotage", this.moduleStatus("ev")], ["Décision", this.data.control.modes?.ev==="disabled" ? "Désactivé" : live?.events?.find(e=>e.module==="ev")?.action || "Configurer les sources EV"],
        ["Sources EV automatiques", (this.data.detected || []).filter(k=>k.startsWith("ev_")).map(k=>config[k]).join(", ") || "Aucune"],
        ["Origine", "Répartition estimée au prorata des puissances observées"]
      ]),
      summary(this.loadedDate,daily), summary("Mois à cette date",periods?.month),
      summary("Année à cette date",periods?.year), history
    ];
    const candidates = Object.keys(states).filter(id => /^sensor\..+_connector_\d+_puissance$/.test(id)
      && Boolean(states[id.replace(/_puissance$/, "_etat_evse")])
      && Boolean(states[id.replace(/_puissance$/, "_session")]));
    if (config.ev_power) {
      const chosen = /^sensor\..+_connector_\d+_(puissance|power)$/.test(config.ev_power) ? [config.ev_power] : [];
      candidates.splice(0, candidates.length, ...chosen);
    }
    if (candidates.length !== 1) {
      box.replaceChildren(section("Dernière session enregistrée", [
        ["Début",when(latest?.start)],["Fin",when(latest?.end)],["Énergie",fmt(latest?.energy,"kWh")],
        ["Source",config.ev_session || "Sélectionner la session dans les options"]
      ]), ...cards);
      return;
    }
    const prefix = candidates[0].slice(7).replace(/_(puissance|power)$/, "");
    const get = (suffix, domain = "sensor") => states[domain + "." + prefix + "_" + suffix];
    const session = config.ev_session ? states[config.ev_session] : get("session");
    const attrs = session?.attributes || {};
    const stationPrefix = prefix.replace(/_connector_\d+$/, "");
    const mqtt = Object.keys(states).filter(id => id.startsWith("binary_sensor.") && id.endsWith("_mqtt_connecte") && stationPrefix.includes(id.slice(14, -"_mqtt_connecte".length)));
    const sessionEnergy = numeric(session);
    const date = value => {
      const parsed = new Date(value);
      return value && Number.isFinite(parsed.getTime()) ? parsed.toLocaleString("fr-BE", {timeZone: this._hass.config.time_zone}) : "—";
    };
    const info = (key,suffix,domain) => config[key] ? evRead(key) : display(get(suffix,domain)) === "—" ? "Indisponible" : display(get(suffix,domain));
    const fallback = numeric(session) === null && latest;
    box.replaceChildren(
      section("Recharge automobile · Smappee", [
        ["MQTT", mqtt.length === 1 ? display(states[mqtt[0]]) : "—"], ["Véhicule", vehicle], ["État borne", info("ev_status","etat_evse")], ["État charge", info("ev_charge","etat_de_charge")],
        ["Puissance", info("ev_power","puissance")], ["Courant", info("ev_current","courant")],
        ["Limite de courant", info("ev_limit","limite_de_courant_de_charge", "number")],
        ["Courant maximal", info("ev_max","courant_maximal", "number")],
        ["Mode", info("ev_mode","mode_de_charge", "select")],
        ["Énergie cumulée", info("ev_energy","energie_importee")],
      ]),
      section(fallback ? "Dernière session archivée" : "Dernière session", [
        ["Énergie", fallback ? fmt(latest.energy,"kWh") : display(session) === "—" ? "Aucune donnée de session" : display(session)], ["Début", date(fallback ? latest.start : attrs.session_started_at || attrs.from)],
        ["Fin", date(fallback ? latest.end : attrs.session_ended_at || attrs.to)], ["Durée", attrs.duration_formatted],
        ["État", attrs.status], ["Pilotage", this.moduleStatus("ev")],
      ]),
      ...cards
    );
  }

  start() {
    this.showPage("overview");
    this.legacyDashboard = this.findLegacyDashboard();
    if (!this.$("date").value) this.choose(0);
    else this.load();
    this.timer = setInterval(() => this.load(), 60_000);
    this.resize = new ResizeObserver(() => this.chart?.resize());
    this.resize.observe(this.$("chart"));
  }

  async findLegacyDashboard() {
    try {
      const dashboards = await this._hass.callWS({type:"lovelace/dashboards/list"});
      const dashboard = dashboards.find(item => /photovolta[iï]que/i.test(item.title || ""));
      if (!dashboard || !/^[a-z0-9_-]+$/i.test(dashboard.url_path || "")) return;
      const link = this.$("legacy-dashboard");
      link.href = "/" + dashboard.url_path;
      link.hidden = false;
      return dashboard.url_path;
    } catch {
      // The original dashboard remains accessible through Home Assistant navigation.
    }
  }

  choose(offset) {
    const zone = this.data?.zone || this._hass.config.time_zone;
    const today = localDate(new Date(), zone);
    this.setDate(today, offset);
  }

  shiftDate(offset) {
    const selected = this.$("date").value;
    if (selected) this.setDate(selected, offset);
    else this.choose(offset);
  }

  setDate(base, offset) {
    const date = new Date(base + "T00:00:00Z");
    date.setUTCDate(date.getUTCDate() + offset);
    const field = this.$("date");
    field.value = date.toISOString().slice(0, 10);
    field.parentElement.sync();
    this.load();
  }

  async load() {
    if (!this.$("date").value) return;
    const id = this.request = (this.request || 0) + 1;
    const date = this.$("date").value;
    try {
      const result = await this._hass.callWS({
        type: "smartems/history", date, reference: this.$("reference").value,
      });
      if (id !== this.request) return;
      const firstLoad = !this.data;
      this.data = result;
      const gridPower = this.$("huawei").querySelector("smartems-grid-power");
      if (gridPower) gridPower.tariff = result;
      this.$("view-navigation").hidden = false;
      this.$("panel-access").hidden = true;
      if (this.consumptionCard) this.consumptionCard.history = result;
      this.loadedDate = date;
      this.$("pilot-status").textContent = (result.control.dirty && !result.control.armed ? "⚠ Retour à vérifier · " : "") + ["EV "+this.moduleStatus("ev"),"Batterie "+this.moduleStatus("battery"),"Solaire "+this.moduleStatus("solar")].join(" | ");
      if (["ev", "battery"].includes(this.page)) this.showEnergyDetails(this.page);
      else if (this.page === "plan") renderPlan(this);
      else if (firstLoad && this.page && !["forecast", "roof"].includes(this.page)) showHuawei(this, this.page);
      if (!this.page || this.page === "forecast") {
        this.$("forecast").hidden = false;
        this.plot();
      }
    } catch (error) {
      if (id !== this.request) return;
      this.data = null;
      const access = this.$("panel-access");
      access.hidden = false;
      access.textContent = error.code === "unauthorized"
        ? "Ce compte n’a pas accès à SmartEMS."
        : "Impossible de charger les données SmartEMS.";
      this.chart?.clear();
      this.$("export").disabled = true;
      this.$("tiles").replaceChildren();
      this.$("accuracy").replaceChildren();
      this.$("hourly").replaceChildren();
      this.$("accuracy-period").textContent = "";
      this.$("audit").replaceChildren();
      this.$("audit-errors").replaceChildren();
      this.$("audit-error-count").textContent = "";
      this.$("replay").replaceChildren();
      this.$("replay-coverage").textContent = "";
      this.$("status").textContent = error.message || "Historique indisponible.";
      if (error.code === "unauthorized") {
        this.huaweiRequest = (this.huaweiRequest || 0) + 1;
        this.$("view-navigation").hidden = true;
        this.$("huawei").replaceChildren();
        this.$("forecast").hidden = true;
      }
    }
  }

  plot() {
    if (!this.data) return;
    const { live, finance, forecasts, zone, actual, actual_total, samples } = this.data;
    const power = this.$("view").value === "power";
    const source = power
      ? Object.fromEntries(["pv_dc", "battery", "grid", "house"].map(key => [key, Object.fromEntries(samples.map(row => [row.time, row[key]]))]))
      : { ...forecasts.solcast?.series, ...forecasts.open_meteo?.series, actual };
    this.columns = Object.keys(source).filter(key => Object.values(source[key]).some(Number.isFinite));
    this.times = [...new Set(this.columns.flatMap(key => Object.keys(source[key])))].sort();
    this.source = source;
    this.$("export").disabled = !this.times.length;
    const captures = Object.entries(forecasts).map(([provider, forecast]) => {
      const label = provider === "solcast" ? "Solcast" : "Open-Meteo";
      const captured = new Date(forecast.captured);
      const when = forecast.captured.length > 10 && Number.isFinite(captured.getTime())
        ? new Intl.DateTimeFormat("fr-BE", { timeZone: zone, day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(captured)
        : displayDate(forecast.captured);
      return label + " · " + when + (forecast.fresh === false ? " · fraîcheur non confirmée" : "");
    });
    const status = captures.join(" | ");
    const missing = !power && !this.columns.includes("p50") && forecasts.solcast
      ? "Détail horaire Solcast indisponible pour cette capture." : "";
    this.$("status").textContent = this.times.length
      ? (power ? "" : [status, missing].filter(Boolean).join(" · "))
      : ["Aucune série disponible pour cette date et cette vue.", missing].filter(Boolean).join(" ");
    const currency = finance.observed_minutes ? format(finance.net_cost) + " €" : "—";
    const shortDecision = {
      native: "Mode Huawei",
      consider_preserving_for_peak: "Réserve HP",
      insufficient_data: "Données insuffisantes",
    }[live.decision];
    const tiles = [
      ["Batterie", format(live.soc) + " %"], ["Tarif actuel", format(live.tariff, 5) + " €/kWh"],
      ["Décision EMS", shortDecision || "—", live.missing_inputs?.join(" · ") || decisions[live.decision]],
      ["Solcast", format(forecasts.solcast?.total) + " kWh"],
      ["Open-Meteo", format(forecasts.open_meteo?.total) + " kWh"],
      ["Production réelle", format(actual_total) + " kWh"],
      ["Coût net estimé", currency],
      ["Import / injection", finance.observed_minutes
        ? format(finance.import_cost) + " € / " + format(finance.export_income) + " €" : "—"],
      ["Fin de jour · S / OM", format(live.solcast_end_of_day) + " / " + format(live.open_meteo_end_of_day) + " kWh", "Estimation de fin de journée · Solcast / Open-Meteo"],
    ];
    this.$("tiles").replaceChildren(...tiles.map(([label, value, detail]) => {
      const card = document.createElement("article");
      const title = document.createElement("small");
      const content = document.createElement("strong");
      title.textContent = label;
      if (detail) card.title = detail;
      content.textContent = value;
      card.append(title, content);
      return card;
    }));
    const hour = new Intl.DateTimeFormat("fr-BE", { timeZone: zone, hour: "2-digit", minute: "2-digit", timeZoneName: "shortOffset" });
    this.$("hourly-section").hidden = power;
    if (!power) this.renderHourly(hour);
    this.renderAccuracy();
    this.renderReplay();
    this.renderAudit();
    if (!this.chart) this.chart = globalThis.echarts.init(this.$("chart"));
    const sameView = this.seriesDate === this.loadedDate && this.seriesView === power;
    const old = sameView ? this.chart.getOption() : {};
    this.seriesDate = this.loadedDate;
    this.seriesView = power;
    const color = getComputedStyle(this).getPropertyValue("--primary-text-color").trim() || "#4c5260";
    this.chart.setOption({
      animation: false, textStyle: { color },
      grid: { top: 62, left: 55, right: power ? 55 : 24, bottom: 76 },
      legend: { type: "scroll", textStyle: { color }, selected: old.legend?.[0]?.selected },
      tooltip: { trigger: "axis", confine: true, renderMode: "richText" },
      xAxis: { type: "category", axisLabel: { color }, data: this.times.map(t => hour.format(new Date(t))) },
      yAxis: power ? [{ name: "W · PV / maison", axisLabel: { color } }, { name: "W · flux signés", axisLabel: { color } }] : [{ name: "kWh", axisLabel: { color } }],
      dataZoom: [{ type: "slider", start: old.dataZoom?.[0]?.start ?? 0, end: old.dataZoom?.[0]?.end ?? 100 }],
      series: this.columns.map(key => ({
        name: seriesInfo[key][0], type: this.$("type").value, itemStyle: { color: seriesInfo[key][1] },
        yAxisIndex: power && ["battery", "grid"].includes(key) ? 1 : 0,
        data: this.times.map(t => source[key][t] ?? null), showSymbol: false,
      })),
    }, true);
  }

  renderReplay() {
    const replay = this.data.replay;
    const available = replay?.minutes > 0;
    this.$("replay").replaceChildren(...[
      ["Déplacé de HP vers HC", "shifted_kwh", "kWh"],
      ["Prélèvement net évité", "net_grid_saved_kwh", "kWh"],
      ["Gain estimé", "savings_eur", "€"],
    ].map(([label, key, unit]) => {
      const card = document.createElement("article");
      const title = document.createElement("small");
      const value = document.createElement("strong");
      title.textContent = label;
      value.textContent = available ? format(replay[key], 3) + " " + unit : "—";
      card.append(title, value);
      return card;
    }));
    this.$("replay-coverage").textContent = available
      ? `${format(replay.minutes / 60)} h de mesures exploitables. Seuls les reports réalisés avant la fin de la journée sont valorisés.`
      : "Données insuffisantes pour cette journée. Le calcul utilise les nouveaux relevés SmartEMS.";
  }

  renderAudit() {
    const list = this.$("audit");
    if (!list || !this.data) return;
    const filter = this.$("audit-module").value;
    const hour = new Intl.DateTimeFormat("fr-BE", {timeZone: this.data.zone || this._hass.config.time_zone, hour:"2-digit", minute:"2-digit", second:"2-digit", timeZoneName:"shortOffset"});
    const modules = {battery:"Battery EMS", solar:"Solar EMS", ev:"EV EMS"};
    const colors = {battery:"#16a34a", solar:"#d97706", ev:"#2563eb"};
    const previous = new Map();
    const items = [];
    const errors = [];
    const rows = [...(this.data.decisions || [])].sort((a,b) => new Date(a.time)-new Date(b.time));
    for (const row of rows) {
      const module = row.module || "battery";
      if (filter !== "all" && filter !== module) continue;
      const timestamp = new Date(row.time);
      if (!Number.isFinite(timestamp.getTime())) continue;
      const signature = JSON.stringify([row.decision,row.action,row.target,row.reason,row.status,row.missing_inputs]);
      if (previous.get(module) === signature) continue;
      previous.set(module,signature);
      const item = document.createElement("li");
      item.style.cssText = "padding:12px;margin:8px 0;border:1px solid var(--divider-color);border-inline-start:4px solid "+(colors[module] || "var(--primary-color)")+";border-radius:8px";
      const heading = document.createElement("strong");
      heading.textContent = hour.format(timestamp)+" · "+(modules[module] || module)+" · "+(row.action || decisions[row.decision] || row.decision || "—");
      const details = document.createElement("div");
      details.textContent = row.reason || row.missing_inputs?.join(" · ") || "Justification détaillée non archivée.";
      const metadata = document.createElement("small");
      const fields = [["Valeur actuelle",row.current],["Cible",row.target],["SOC",row.soc],["PV (W)",row.pv_power],["EV (W)",row.ev_power],["Tarif",row.tariff]];
      metadata.textContent = [({blocked:"Bloquée",executed:"Exécutée",simulated:"Simulée"})[row.status] || "Simulation", row.unit, ...fields.filter(([,v])=>v!==undefined && v!==null).map(([k,v])=>k+" : "+v)].join(" · ");
      item.append(heading,details,metadata);
      if (row.status === "blocked" || row.decision === "insufficient_data") {
        item.style.borderInlineStartColor = "var(--error-color, #dc2626)";
        errors.push(item);
      } else {
        items.push(item);
      }
    }
    const errorList = this.$("audit-errors");
    this.$("audit-error-count").textContent = "(" + errors.length + ")";
    if (!errors.length) {
      const empty = document.createElement("li");
      empty.textContent = "Aucune erreur archivée pour ce module et cette date.";
      errors.push(empty);
    }
    errorList.replaceChildren(...errors.reverse());
    if (!items.length) {
      const empty = document.createElement("li");
      empty.textContent = "Aucune décision archivée pour ce module et cette date.";
      items.push(empty);
    }
    list.replaceChildren(...items.reverse());
  }

  appendRow(table, values) {
    const row = table.insertRow();
    for (const value of values) row.insertCell().textContent = value;
  }

  renderHourly(hour) {
    const table = this.$("hourly");
    table.replaceChildren();
    const keys = ["p10", "p50", "p90", "open_meteo", "actual"];
    for (const time of this.times) {
      const values = keys.map(key => this.source[key]?.[time]);
      const actual = values[4];
      const errors = [values[1], values[3]].map(value =>
        format(Number.isFinite(actual) && Number.isFinite(value) ? value - actual : undefined));
      this.appendRow(table, [hour.format(new Date(time)), ...values.map(value => format(value)), errors.join(" / ")]);
    }
    if (!this.times.length) this.appendRow(table, ["Aucune donnée horaire"]);
  }

  renderAccuracy() {
    if (!this.data) return;
    const days = this.reliabilityPeriod ?? 30;
    for (const button of this.shadowRoot.querySelectorAll("[data-period]")) {
      button.setAttribute("aria-pressed", String(Number(button.dataset.period) === days));
    }
    const table = this.$("accuracy");
    table.replaceChildren();
    this.$("accuracy-period").textContent = `${days} jours précédant le ${displayDate(this.loadedDate)}. `;
    for (const [key, label] of [["morning", "Matin"], ["previous", "Veille"]]) {
      const stats = this.data.accuracy?.[key]?.[days];
      const [solcast, meteo] = stats?.models ?? [];
      const winner = !solcast || !meteo ? "—" : Math.abs(solcast.mae - meteo.mae) < 1e-9
        ? "Égalité" : solcast.mae < meteo.mae ? "Solcast" : "Open-Meteo";
      this.appendRow(table, [label, stats?.days ?? 0, format(solcast?.mae), format(meteo?.mae),
        format(solcast?.bias) + " / " + format(meteo?.bias), winner]);
    }
  }

  exportCsv() {
    const csv = [
      ["timestamp_utc", ...this.columns].join(","),
      ...this.times.map(t => [t, ...this.columns.map(key => this.source[key][t] ?? "")].join(",")),
    ].join("\r\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = `smartems-${this.loadedDate}-${this.$("view").value}.csv`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

if (!customElements.get("smartems-panel")) customElements.define("smartems-panel", SmartEMSPanel);
