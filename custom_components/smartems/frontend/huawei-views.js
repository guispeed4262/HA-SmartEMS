import "./consumption-card.js?v=7.1.5";
import "./battery-summary.js?v=7.1.6";

const inverterFields = {
  rendement: "Rendement", production_quotidienne: "Aujourd’hui",
  production_cumulee: "Cumul", optimiseurs_en_ligne: "Optimiseurs",
  etat_de_l_onduleur: "État", alarmes: "Alarmes",
  tension_pv_1: "Tension PV 1", courant_pv_1: "Courant PV 1",
  tension_pv_2: "Tension PV 2", courant_pv_2: "Courant PV 2",
};

function related(id, suffix) {
  return id?.endsWith("_puissance_active") ? id.replace(/puissance_active$/, suffix) : null;
}

function entityRows(entries, states) {
  return entries.filter(([id]) => states[id]).map(([entity, name]) => ({ entity, name }));
}

export async function showHuawei(panel, view) {
  const box = panel.$("huawei");
  const hass = panel._hass;
  const config = panel.data?.sources || {};
  const request = panel.huaweiRequest = (panel.huaweiRequest || 0) + 1;
  const states = hass.states || {};
  const rows = entries => entityRows(entries, states);
  const cumulative = ["sensor.solaire_production_cumulee", "sensor.pv_production_cumulee_totale"].find(id => states[id]);
  const acTotal = ["sensor.solaire_puissance_totale", "sensor.pv_production_puissance_totale"].find(id => states[id]);
  const ac = rows([[config.ac_1, "Onduleur 1 · AC"], [config.ac_2, "Onduleur 2 · AC"]]);
  const cards = [];
  let productionStack;
  if (view === "overview") {
    const totals = rows([
      [acTotal, "Production AC"], [config.actual_today, "Aujourd’hui"],
      ["sensor.solaire_production_mensuelle", "Ce mois"],
      ["sensor.solaire_production_annuelle", "Cette année"],
      [cumulative, "Depuis installation"], ["sensor.solaire_optimiseurs_en_ligne", "Optimiseurs en ligne"],
    ]);
    const production = [];
    if (totals.length) production.push({ type: "grid", columns: 2, square: false,
      cards: totals.map(entity => ({ type: "tile", ...entity })) });
    if (acTotal || ac.length) production.push({ type: "history-graph", title: "Production AC — 24 h",
      hours_to_show: 24, entities: acTotal ? [acTotal] : ac });
    if (production.length) {
      productionStack = { type: "vertical-stack", cards: production };
      cards.push(productionStack);
    }

    const meter = rows([[config.grid_power, "Puissance réseau (signée)"],
      [related(config.grid_power, "consommation"), "Import cumulé"],
      [related(config.grid_power, "exporte"), "Export cumulé"]]);
    const status = [];
    if (meter.length) status.push({type: "entities", title: "Compteur Huawei",
      show_header_toggle: false, entities: meter});
    if (config.battery_soc || config.battery_power) status.push({
      type: "custom:smartems-battery-summary",
      level: config.battery_soc, batteryPower: config.battery_power,
      capacity: panel.data?.battery_capacity,
    });
    if (config.pv_1 || config.grid_power || config.battery_power) {
      status.push({type: "custom:smartems-energy-flow", sources: config});
    }
    if (status.length) cards.push({type: "vertical-stack", cards: status});
  }
  if (view === "inverters") {
    for (const n of [1, 2]) {
      const id = config["ac_" + n];
      const entities = rows([[id,"Puissance AC"], [config["pv_" + n], "Puissance PV DC"],
        ...Object.entries(inverterFields).map(([suffix, label]) => [related(id, suffix), label])]);
      if (entities.length) cards.push({type:"entities", title:"Onduleur " + n, entities});
    }
  }
  if (view === "history") {
    if (ac.length) cards.push({type:"history-graph", title:"Comparaison AC · 24 h", hours_to_show:24, entities:ac});
    if (cumulative) cards.push({type:"statistics-graph", title:"Production journalière · 30 jours",
      chart_type:"bar", period:"day", days_to_show:30, stat_types:["change"], entities:[cumulative]});
  }
  if (!cards.length) {
    box.textContent = "Les capteurs de cette vue sont indisponibles.";
    return;
  }
  try {
    const helpers = await window.loadCardHelpers();
    const elements = cards.map(card => helpers.createCardElement(card));
    if (request !== panel.huaweiRequest) return;
    for (const card of elements) card.hass = panel._hass;
    if (view === "overview") {
      const consumption = panel.consumptionCard ??= document.createElement("smartems-consumption-card");
      consumption.history = panel.data;
      const column = document.createElement("div");
      column.className = "overview-production";
      if (productionStack) column.append(elements.shift());
      column.append(consumption);
      elements.unshift(column);
    }
    box.replaceChildren(...elements);
  } catch {
    if (request === panel.huaweiRequest) box.textContent = "Cartes Home Assistant indisponibles. Ouvre le tableau de bord Photovoltaïque existant pour consulter ces mesures.";
  }
}
