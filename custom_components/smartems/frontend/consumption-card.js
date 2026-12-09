const decimal = new Intl.NumberFormat("fr-BE", { maximumFractionDigits: 2 });
const integer = new Intl.NumberFormat("fr-BE", { maximumFractionDigits: 0 });

export class ConsumptionCard extends HTMLElement {
  constructor() {
    super();
    this.period = "day";
    const root = this.attachShadow({ mode: "open" });
    root.innerHTML = `
      <style>
        ha-card{display:block;padding:18px}
        header,.legend{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
        h2{margin:0;font-size:1.15rem}
        button{font:inherit;color:inherit;background:transparent;border:1px solid var(--divider-color);border-radius:8px;padding:7px 10px;cursor:pointer}
        button[aria-pressed=true]{border-color:var(--primary-color);color:var(--primary-color)}
        #baseline{font-size:1.35rem;font-weight:650}
        p{margin:12px 0}
        .bar{display:flex;height:12px;border-radius:8px;overflow:hidden;background:var(--divider-color)}
        .local{background:#087e68}.grid{background:#7854b6}
        .legend{margin-top:8px;font-size:.875rem}
        .legend span::before{content:"";display:inline-block;width:9px;height:9px;margin-inline-end:6px;border-radius:2px;background:#087e68}
        #grid-label::before{background:#7854b6}
        small{display:block;margin-top:8px;color:var(--secondary-text-color)}
      </style>
      <ha-card>
        <header><h2>Consommation de la maison</h2><div role="group" aria-label="Période">
          <button data-period="day" aria-pressed="true">Jour</button>
          <button data-period="month" aria-pressed="false">Mois</button>
          <button data-period="year" aria-pressed="false">Année</button>
        </div></header>
        <p>Consommation de fond <strong id="baseline">—</strong></p>
        <div class="bar" aria-hidden="true"><div class="local"></div><div class="grid"></div></div>
        <div class="legend"><span id="local-label"></span><span id="grid-label"></span></div>
        <small id="coverage"></small>
        <small>Consommation de fond : moyenne hors 10 % du temps le plus énergivore de chaque jour. La part locale comprend le PV et la batterie, quelle que soit l’origine de sa charge.</small>
      </ha-card>`;
    for (const button of root.querySelectorAll("button")) {
      button.onclick = () => {
        this.period = button.dataset.period;
        this.render();
      };
    }
  }

  set periods(value) {
    this.data = value;
    this.render();
  }

  render() {
    const root = this.shadowRoot;
    const data = this.data?.[this.period];
    for (const button of root.querySelectorAll("button")) {
      button.setAttribute("aria-pressed", String(button.dataset.period === this.period));
    }
    const gridPercent = data?.home > 0 ? Math.min(100, 100 * data.grid / data.home) : null;
    const localPercent = gridPercent === null ? null : 100 - gridPercent;
    const label = (name, value, kwh) => value === null
      ? name + " · —" : `${name} · ${decimal.format(value)} % · ${decimal.format(kwh)} kWh`;
    root.getElementById("baseline").textContent = data?.baseline_w != null
      ? integer.format(data.baseline_w) + " W" : "—";
    root.querySelector(".local").style.width = `${localPercent ?? 0}%`;
    root.querySelector(".grid").style.width = `${gridPercent ?? 0}%`;
    root.getElementById("local-label").textContent = label("Autoconsommation (PV et batterie)", localPercent, (data?.home ?? 0) - (data?.grid ?? 0));
    root.getElementById("grid-label").textContent = label("Réseau", gridPercent, data?.grid);
    root.getElementById("coverage").textContent = data?.minutes
      ? `Estimation sur ${decimal.format(data.minutes / 60)} h mesurées (${data.days_observed} j avec données).`
      : "Données insuffisantes pour cette période.";
  }
}

if (!customElements.get("smartems-consumption-card")) {
  customElements.define("smartems-consumption-card", ConsumptionCard);
}
