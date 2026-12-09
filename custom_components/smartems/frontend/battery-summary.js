import { reading } from "./energy-flow.js?v=7.1.2";

const percent = new Intl.NumberFormat("fr-BE", { maximumFractionDigits: 1 });
const power = new Intl.NumberFormat("fr-BE", { maximumFractionDigits: 3 });

export function chargeDuration(soc, watts, capacity) {
  if (!Number.isFinite(soc) || soc < 0 || soc >= 100 || !(watts > 0) || !(capacity > 0)) {
    return null;
  }
  return Math.ceil(capacity * (100 - soc) * 600 / watts);
}

function duration(minutes) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (!hours) return `${rest} min`;
  return rest ? `${hours} h ${String(rest).padStart(2, "0")}` : `${hours} h`;
}

class SmartEMSBatterySummary extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `
      <style>
        ha-card{padding:16px}
        header{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
        h2{font-size:1.05rem;font-weight:600;margin:0}
        #level{margin-inline-start:auto;font-size:1.35rem;font-weight:650}
        ha-icon{color:var(--primary-color)}
        #status{margin-top:8px}
        #eta{margin-top:6px;color:var(--secondary-text-color);font-size:.875rem}
        #eta:empty{display:none}
      </style>
      <ha-card>
        <header><ha-icon icon="mdi:battery"></ha-icon><h2>Batterie</h2><strong id="level"></strong></header>
        <div id="status"></div>
        <div id="eta"></div>
      </ha-card>`;
  }

  setConfig(config) {
    this.config = config;
  }

  set hass(hass) {
    if (!this.config) return;
    const { level, batteryPower, capacity } = this.config;
    const soc = reading(hass.states, level, { "%": 1 });
    const watts = reading(hass.states, batteryPower, { W: 1, kW: 1000 });
    const validSoc = soc !== null && soc >= 0 && soc <= 100;
    const status = watts === null ? "État indisponible"
      : watts > 0 ? "En charge" : watts < 0 ? "En décharge" : "Au repos";
    this.shadowRoot.getElementById("level").textContent = validSoc ? percent.format(soc) + " %" : "—";
    this.shadowRoot.getElementById("status").textContent = watts === null
      ? status : status + " · " + power.format(Math.abs(watts) / 1000) + " kW";
    const minutes = chargeDuration(soc, watts, capacity);
    this.shadowRoot.getElementById("eta").textContent = minutes === null ? ""
      : `Environ ${duration(minutes)} jusqu’à 100 % à puissance constante`;
  }

  getCardSize() {
    return 2;
  }
}

if (!customElements.get("smartems-battery-summary")) {
  customElements.define("smartems-battery-summary", SmartEMSBatterySummary);
}
