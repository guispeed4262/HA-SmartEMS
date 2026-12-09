import { reading } from "./energy-flow.js?v=7.1.8";

const energyFormat = new Intl.NumberFormat("fr-BE", { maximumFractionDigits: 2 });

class SmartEMSDailyProduction extends HTMLElement {
  constructor() {
    super();
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        :host{display:grid}
        ha-card{display:grid;box-sizing:border-box}
        button{display:flex;align-items:center;gap:8px;flex-wrap:wrap;width:100%;padding:16px;text-align:start;font:inherit;color:inherit;background:none;border:0;border-radius:inherit;cursor:pointer}
        ha-icon{color:var(--primary-color)}
        .label{font-size:1.05rem;font-weight:600}
        strong{margin-inline-start:auto;font-size:1.35rem;font-variant-numeric:tabular-nums;white-space:nowrap}
      </style>
      <ha-card>
        <button type="button">
          <ha-icon icon="mdi:solar-power"></ha-icon>
          <span class="label">Production du jour</span>
          <strong id="energy"></strong>
        </button>
      </ha-card>`;
    root.querySelector("button").onclick = () => this.dispatchEvent(new CustomEvent("hass-more-info", {
      bubbles: true, composed: true, detail: { entityId: this.entity },
    }));
  }

  setConfig(config) {
    this.entity = config.entity;
  }

  set hass(hass) {
    const kwh = reading(hass.states, this.entity, { Wh: 0.001, kWh: 1, MWh: 1000 });
    this.shadowRoot.getElementById("energy").textContent = kwh === null
      ? "—" : energyFormat.format(kwh) + " kWh";
  }

  getCardSize() {
    return 2;
  }
}

if (!customElements.get("smartems-daily-production")) {
  customElements.define("smartems-daily-production", SmartEMSDailyProduction);
}
