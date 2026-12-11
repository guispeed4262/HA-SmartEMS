import "./daily-production-card.js?v=7.1.12";
import "./grid-power-card.js?v=7.1.16";
import "./consumption-card.js?v=7.1.13";
import "./battery-summary.js?v=7.1.8";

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
  const areas = [];
  const addOverviewCard = (area, card) => {
    areas.push(area);
    cards.push(card);
  };
  if (view === "overview") {
    if (config.grid_power || config.p1_power) addOverviewCard("grid-power", {type: "custom:smartems-grid-power",
      entity: config.grid_power, p1Entity: config.p1_power, tariffPeriod: panel.data?.tariff_period});
    if (config.actual_today) addOverviewCard("today", {type: "custom:smartems-daily-production",
      entity: config.actual_today});
    if (config.battery_soc || config.battery_power) addOverviewCard("battery", {
      type: "custom:smartems-battery-summary",
      level: config.battery_soc, batteryPower: config.battery_power,
      capacity: panel.data?.battery_capacity,
    });
    if (acTotal || ac.length) addOverviewCard("production", {
      type: "history-graph", title: "Production AC — 24 h",
      hours_to_show: 24, entities: acTotal ? [acTotal] : ac,
    });
    if (config.pv_1 || config.grid_power || config.battery_power) {
      addOverviewCard("flow", {type: "custom:smartems-energy-flow", sources: config});
    }
    const totals = rows([
      [acTotal, "Production AC"],
      ["sensor.solaire_production_mensuelle", "Ce mois"],
      ["sensor.solaire_production_annuelle", "Cette année"],
      [cumulative, "Depuis l’installation"],
      ["sensor.solaire_optimiseurs_en_ligne", "Optimiseurs en ligne"],
    ]);
    for (const entity of totals) addOverviewCard("totals", {type: "tile", ...entity});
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
      const totals = document.createElement("div");
      totals.className = "overview-totals";
      const overview = [];
      elements.forEach((card, index) => {
        if (areas[index] === "totals") totals.append(card);
        else {
          card.style.gridArea = areas[index];
          overview.push(card);
        }
      });
      overview.push(consumption);
      if (totals.childElementCount) overview.push(totals);
      box.replaceChildren(...overview);
    } else {
      box.replaceChildren(...elements);
    }
  } catch {
    if (request === panel.huaweiRequest) box.textContent = "Cartes Home Assistant indisponibles. Ouvre le tableau de bord Photovoltaïque existant pour consulter ces mesures.";
  }
}
