import { reading } from "./energy-flow.js?v=7.1.8";

const wattsFormat = new Intl.NumberFormat("fr-BE", {
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});

function directionOf(watts) {
  return watts > 0 ? "export" : watts < 0 ? "import" : "neutral";
}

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
        .status{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap;margin-top:8px}
        #period{margin-inline-start:auto;text-align:end;font-size:.875rem;font-weight:600}
        #period[data-period="peak"]{color:var(--error-color,#b3261e)}
        #period[data-period="offpeak"]{color:var(--success-color,#167748)}
        .readings{margin-inline-start:auto;display:flex;align-items:baseline;justify-content:flex-end;gap:6px 14px;flex-wrap:wrap}
        .reading{display:inline-flex;align-items:baseline;gap:6px;white-space:nowrap}
        .source{color:var(--secondary-text-color);font-size:.75rem}
        .reading[hidden]{display:none}
        [data-direction="import"]{color:var(--error-color,#b3261e)}
        [data-direction="export"]{color:var(--success-color,#167748)}
      </style>
      <ha-card>
        <header>
          <ha-icon icon="mdi:transmission-tower"></ha-icon><h2>Puissance réseau</h2>
          <div class="readings">
            <span class="reading"><strong id="watts"></strong><small class="source">(Meter)</small></span>
            <span class="reading" id="p1-row" hidden><strong id="p1-watts"></strong><small class="source">(P1)</small></span>
          </div>
        </header>
        <div class="status"><span id="direction"></span><span id="period" hidden></span></div>
      </ha-card>`;
  }

  setConfig(config) {
    this.entity = config.entity;
    this.p1Entity = config.p1Entity;
    this.tariff = config.tariff;
    this.shadowRoot.getElementById("p1-row").hidden = !this.p1Entity;
  }

  set tariff(data) {
    const period = data?.tariff_period;
    const end = data?.tariff_period_end;
    const label = this.shadowRoot.getElementById("period");
    label.textContent = period === "peak" ? "Heures pleines" : period === "offpeak" ? "Heures creuses" : "";
    if (label.textContent && end) {
      const [year, month, day] = end.slice(0, 10).split("-");
      const date = end.slice(0, 10) === data.today ? "" : ` le ${day}/${month}/${year}`;
      label.textContent += ` · jusqu’à ${end.slice(11, 16)}${date}`;
    }
    label.hidden = !label.textContent;
    label.dataset.period = label.hidden ? "" : period;
  }

  set hass(hass) {
    const watts = reading(hass.states, this.entity, { W: 1, kW: 1000 });
    if (this.p1Entity) {
      const p1 = reading(hass.states, this.p1Entity, { W: 1, kW: 1000 });
      const displayed = p1 === null ? null : -p1;
      const p1Value = this.shadowRoot.getElementById("p1-watts");
      p1Value.dataset.direction = directionOf(displayed);
      p1Value.textContent = displayed === null ? "—" : wattsFormat.format(displayed) + " W";
    }
    const gridFlow = directionOf(watts);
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
