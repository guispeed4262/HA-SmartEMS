const number = new Intl.NumberFormat("fr-BE", { minimumFractionDigits: 3, maximumFractionDigits: 3 });

function reading(states, id, units) {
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

class SmartEMSEnergyFlow extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `
      <style>
        ha-card{padding:16px}
        h2{margin:0 0 12px;font-size:1.2rem;font-weight:600}
        .flow{max-width:460px;margin:auto;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(3,minmax(100px,auto));position:relative;align-items:center}
        .links{position:absolute;width:100%;height:100%;inset:0;pointer-events:none}
        line{stroke-width:2;stroke:var(--primary-color);vector-effect:non-scaling-stroke}
        line[data-idle]{opacity:.24}
        .node{position:relative;justify-self:center;box-sizing:border-box;width:min(100%,116px);padding:8px 3px;text-align:center;border:1px solid var(--divider-color);border-radius:16px;background:var(--card-background-color, var(--primary-background-color));font-size:.875rem}
        ha-icon{display:block;margin:auto;color:var(--primary-color);--mdc-icon-size:22px}
        strong,span,small{display:block;overflow-wrap:anywhere}
        small{color:var(--secondary-text-color)}
        #pv{grid-area:1/2} #battery{grid-area:2/1} #grid{grid-area:2/3} #house{grid-area:3/2}
      </style>
      <ha-card>
        <h2>Flux énergétiques</h2>
        <div class="flow">
          <svg class="links" viewBox="0 0 300 300" preserveAspectRatio="none" aria-hidden="true">
            <defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="5" refY="3" orient="auto-start-reverse"><path d="M1 1L5 3L1 5" fill="none" stroke="var(--primary-color)"/></marker></defs>
            <line id="pv-link" x1="150" y1="90" x2="150" y2="145"/>
            <line id="battery-link" x1="92" y1="150" x2="145" y2="150"/>
            <line id="grid-link" x1="208" y1="150" x2="155" y2="150"/>
            <line id="house-link" x1="150" y1="155" x2="150" y2="206"/>
            <circle cx="150" cy="150" r="4" fill="var(--primary-color)"/>
          </svg>
          <div class="node" id="pv"><ha-icon icon="mdi:solar-power"></ha-icon><strong>PV DC</strong><span></span></div>
          <div class="node" id="battery"><ha-icon icon="mdi:battery"></ha-icon><strong>Batterie</strong><span></span><small></small></div>
          <div class="node" id="grid"><ha-icon icon="mdi:transmission-tower"></ha-icon><strong>Réseau</strong><span></span><small></small></div>
          <div class="node" id="house"><ha-icon icon="mdi:home-lightning-bolt"></ha-icon><strong>Maison</strong><span></span></div>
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
    link.toggleAttribute("data-idle", !direction);
    for (const end of ["start", "end"]) {
      if (end === direction) link.setAttribute("marker-" + end, "url(#arrow)");
      else link.removeAttribute("marker-" + end);
    }
  }

  getCardSize() {
    return 7;
  }
}

if (!customElements.get("smartems-energy-flow")) customElements.define("smartems-energy-flow", SmartEMSEnergyFlow);
