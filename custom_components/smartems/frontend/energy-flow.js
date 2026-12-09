const number = new Intl.NumberFormat("fr-BE", { minimumFractionDigits: 3, maximumFractionDigits: 3 });

export function reading(states, id, units) {
  const state = states[id];
  const scale = units[state?.attributes?.unit_of_measurement];
  if (!state?.state?.trim() || scale === undefined) return null;
  const value = Number(state.state);
  return Number.isFinite(value) ? value * scale : null;
}

function sumPower(states, ids) {
  const values = ids.filter(Boolean).map(id => reading(states, id, { W: 1, kW: 1000 }));
  return values.length && values.every(value => value !== null)
    ? values.reduce((total, value) => total + value, 0) : null;
}

const routes = {
  pv: [[150, 88], [150, 144]],
  battery: [[91, 150], [144, 150]],
  grid: [[209, 150], [156, 150]],
  house: [[150, 156], [150, 211]],
};

function routeMarkup(id, [start, end]) {
  const segments = [
    ["end", start, end],
    ["start", end, start],
  ];
  return `<g id="${id}-link" class="route ${id}">
    <line x1="${start[0]}" y1="${start[1]}" x2="${end[0]}" y2="${end[1]}"/>
    ${segments.map(([direction, from, to]) => `<g class="chevrons toward-${direction}">
      <path d="M-5 -3 L-1 0 L-5 3 M1 -3 L5 0 L1 3"
        style="offset-path:path('M${from.join(" ")} L${to.join(" ")}')"/>
    </g>`).join("")}
  </g>`;
}

class SmartEMSEnergyFlow extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `
      <style>
        :host{display:flex}
        ha-card{box-sizing:border-box;width:100%;display:flex;flex-direction:column;padding:14px 16px}
        h2{margin:0 0 10px;font-size:1.15rem;font-weight:600}
        .flow{--solar:#a86a06;--storage:#07856c;--utility:#7862ce;--load:#147bb3;width:100%;max-width:460px;margin:auto;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(3,minmax(100px,auto));position:relative;align-items:center}
        .pv{--flow-color:var(--solar)} .battery{--flow-color:var(--storage)}
        .grid{--flow-color:var(--utility)} .house{--flow-color:var(--load)}
        .links{position:absolute;width:100%;height:100%;inset:0;pointer-events:none}
        line,.chevrons path{stroke:var(--flow-color);vector-effect:non-scaling-stroke;stroke-linecap:round;stroke-linejoin:round;fill:none}
        line{stroke-width:2;opacity:.27}
        .route[data-direction] line{opacity:.55}
        .chevrons{display:none}
        .route[data-direction="end"] .toward-end,.route[data-direction="start"] .toward-start{display:inline}
        .chevrons path{stroke-width:2;offset-anchor:0 0;offset-rotate:auto;animation:travel var(--duration, 1.8s) linear infinite}
        @keyframes travel{0%{offset-distance:6%;opacity:0}15%,85%{opacity:1}100%{offset-distance:94%;opacity:0}}
        @media(prefers-reduced-motion:reduce){.chevrons path{animation:none;offset-distance:52%}}
        .node{position:relative;justify-self:center;box-sizing:border-box;width:min(100%,108px);padding:5px 3px;text-align:center;border:1px solid var(--divider-color);border-top:3px solid var(--flow-color);border-radius:13px;background:var(--card-background-color,#fff);font-size:.875rem}
        ha-icon{display:inline-flex;align-items:center;justify-content:center;width:26px;height:26px;border-radius:10px;color:var(--flow-color);background:color-mix(in srgb,var(--flow-color) 12%,transparent);--mdc-icon-size:19px}
        strong,span,small{display:block;overflow-wrap:anywhere}
        strong{font-size:.78rem;margin-block:3px}
        span{font-variant-numeric:tabular-nums;font-weight:650}
        small{margin-top:3px;color:var(--secondary-text-color);font-size:.72rem}
        small:empty{display:none}
        #pv{grid-area:1/2} #battery{grid-area:2/1} #grid{grid-area:2/3} #house{grid-area:3/2}
      </style>
      <ha-card>
        <h2>Flux énergétiques</h2>
        <div class="flow">
          <svg class="links" viewBox="0 0 300 300" preserveAspectRatio="none" aria-hidden="true">
            ${Object.entries(routes).map(([id, points]) => routeMarkup(id, points)).join("")}
            <circle cx="150" cy="150" r="5" fill="var(--primary-text-color,#395065)"/>
          </svg>
          <div class="node pv" id="pv"><ha-icon icon="mdi:solar-power"></ha-icon><strong>PV DC</strong><span></span></div>
          <div class="node battery" id="battery"><ha-icon icon="mdi:battery"></ha-icon><strong>Batterie</strong><span></span><small></small></div>
          <div class="node grid" id="grid"><ha-icon icon="mdi:transmission-tower"></ha-icon><strong>Réseau</strong><span></span><small></small></div>
          <div class="node house" id="house"><ha-icon icon="mdi:home-lightning-bolt"></ha-icon><strong>Maison</strong><span></span></div>
        </div>
      </ha-card>`;
  }

  setConfig(config) {
    this.sources = config.sources;
  }

  set hass(hass) {
    if (!this.sources) return;
    const s = this.sources;
    const states = hass.states;
    const units = { W: 1, kW: 1000 };
    const pv = sumPower(states, [s.pv_1, s.pv_2]);
    const ac = s.ac_1 && (!s.pv_2 || s.ac_2) ? sumPower(states, [s.ac_1, s.ac_2]) : null;
    const battery = reading(states, s.battery_power, units);
    const grid = reading(states, s.grid_power, units);
    const soc = reading(states, s.battery_soc, { "%": 1 });
    const house = ac !== null && grid !== null ? Math.max(0, ac - grid) : null;
    this.updateNode("pv", pv, pv > 0 ? "end" : null);
    this.updateNode("battery", battery, battery > 0 ? "start" : battery < 0 ? "end" : null,
      [soc === null ? "" : `${soc} %`, battery > 0 ? "Charge" : battery < 0 ? "Décharge" : ""].filter(Boolean).join(" · "));
    this.updateNode("grid", grid, grid > 0 ? "start" : grid < 0 ? "end" : null,
      grid > 0 ? "Injection" : grid < 0 ? "Import" : "");
    this.updateNode("house", house, house > 0 ? "end" : null);
  }

  updateNode(id, watts, direction, status) {
    const node = this.shadowRoot.getElementById(id);
    node.querySelector("span").textContent = watts === null ? "—" : number.format(Math.abs(watts) / 1000) + " kW";
    if (status !== undefined) node.querySelector("small").textContent = status;
    const link = this.shadowRoot.getElementById(id + "-link");
    if (!direction) {
      link.removeAttribute("data-direction");
      return;
    }
    link.setAttribute("data-direction", direction);
    const duration = Math.max(0.7, 2.2 - Math.abs(watts) / 2200);
    link.style.setProperty("--duration", `${duration}s`);
  }

  getCardSize() {
    return 7;
  }
}

if (!customElements.get("smartems-energy-flow")) customElements.define("smartems-energy-flow", SmartEMSEnergyFlow);
