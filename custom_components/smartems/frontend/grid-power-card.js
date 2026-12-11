import { reading } from "./energy-flow.js?v=7.1.8";

const wattsFormat = new Intl.NumberFormat("fr-BE", {
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});

class SmartEMSGridPower extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `
      <style>
        :host{display:grid}
        ha-card{padding:16px;box-sizing:border-box}
        header{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
        h2{font-size:1.05rem;font-weight:600;margin:0}
        strong{margin-inline-start:auto;font-size:1.35rem;font-variant-numeric:tabular-nums}
        #direction{margin-top:8px}
        .reading{margin-inline-start:auto;display:inline-flex;align-items:baseline;gap:6px;flex-wrap:wrap}
        .source{color:var(--secondary-text-color);font-size:.75rem}
        #p1-row:not([hidden]){display:flex;margin-top:8px}
        [data-direction="import"]{color:var(--error-color,#b3261e)}
        [data-direction="export"]{color:var(--success-color,#167748)}
      </style>
      <ha-card>
        <header><ha-icon icon="mdi:transmission-tower"></ha-icon><h2>Puissance réseau</h2><span class="reading"><strong id="watts"></strong><small class="source">(EnergieMeter)</small></span></header>
        <div id="direction"></div>
        <div id="p1-row" hidden><span class="reading"><strong id="p1-watts"></strong><small class="source">(P1)</small></span></div>
      </ha-card>`;
  }

  setConfig(config) {
    this.entity = config.entity;
    this.p1Entity = config.p1Entity;
    this.shadowRoot.getElementById("p1-row").hidden = !this.p1Entity;
  }

  set hass(hass) {
    const watts = reading(hass.states, this.entity, { W: 1, kW: 1000 });
    if (this.p1Entity) {
      const p1 = reading(hass.states, this.p1Entity, { W: 1, kW: 1000 });
      this.shadowRoot.getElementById("p1-watts").textContent = p1 === null ? "—" : wattsFormat.format(p1) + " W";
    }
    const gridFlow = watts > 0 ? "export" : watts < 0 ? "import" : "neutral";
    const value = this.shadowRoot.getElementById("watts");
    const direction = this.shadowRoot.getElementById("direction");
    value.dataset.direction = direction.dataset.direction = gridFlow;
    value.textContent = watts === null ? "—" : wattsFormat.format(watts) + " W";
    direction.textContent = watts === null ? "Indisponible"
      : gridFlow === "import" ? "Import" : gridFlow === "export" ? "Export" : "Aucun échange";
  }

  getCardSize() {
    return 2;
  }
}

if (!customElements.get("smartems-grid-power")) customElements.define("smartems-grid-power", SmartEMSGridPower);
