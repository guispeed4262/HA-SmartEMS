import "./date-display.js?v=7.1.13";

const decimal = new Intl.NumberFormat("fr-BE", { maximumFractionDigits: 2 });
const integer = new Intl.NumberFormat("fr-BE", { maximumFractionDigits: 0 });

const lengths = { day: 10, month: 7, year: 4 };

export function summarize(days, period, start, end) {
  const totals = { minutes: 0, home: 0, grid: 0, days_observed: 0, baseline_w: null };
  let weighted = 0;
  for (const [day, data] of Object.entries(days)) {
    const matches = period === "range"
      ? start && end && day >= start && day <= end
      : day.startsWith(start.slice(0, lengths[period]));
    if (!matches || !data.minutes) continue;
    for (const key of ["minutes", "home", "grid"]) totals[key] += data[key];
    totals.days_observed++;
    weighted += data.baseline_w * data.minutes;
  }
  if (totals.minutes) totals.baseline_w = weighted / totals.minutes;
  return totals;
}

export function adjacentDate(date, period, offset) {
  const length = lengths[period];
  const base = (date.slice(0, length) + "-01-01").slice(0, 10);
  const next = new Date(base + "T00:00:00Z");
  if (period === "year") next.setUTCFullYear(next.getUTCFullYear() + offset);
  if (period === "month") next.setUTCMonth(next.getUTCMonth() + offset);
  if (period === "day") next.setUTCDate(next.getUTCDate() + offset);
  return next.toISOString().slice(0, 10);
}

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
        .filters,.date-control,.range-control,.segments{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
        .filters{gap:12px}
        .segments{gap:0}
        .segments button:not(:first-child){border-start-start-radius:0;border-end-start-radius:0;margin-inline-start:-1px}
        .segments button:not(:last-child){border-start-end-radius:0;border-end-end-radius:0}
        [hidden]{display:none}
        input{font:inherit;color:inherit;background:var(--card-background-color);border:1px solid var(--divider-color);border-radius:8px;padding:6px}
        button:disabled{opacity:.45;cursor:default}
        button{font:inherit;color:inherit;background:transparent;border:1px solid var(--divider-color);border-radius:8px;padding:7px 10px;cursor:pointer}
        button[aria-pressed=true]{position:relative;background:var(--primary-color);border-color:var(--primary-color);color:var(--text-primary-color,#fff)}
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
        <header><h2>Consommation de la maison</h2>
          <div class="filters">
            <div class="segments" role="group" aria-label="Période">
              <button data-period="day" aria-pressed="true">Jour</button>
              <button data-period="month" aria-pressed="false">Mois</button>
              <button data-period="year" aria-pressed="false">Année</button>
              <button data-period="range" aria-pressed="false">Durée personnalisée</button>
            </div>
            <div class="date-control" id="calendar">
              <button id="previous" aria-label="Période précédente">‹</button>
              <smartems-date-display><input id="date" type="date" aria-label="Date de consommation"></smartems-date-display>
              <button id="next" aria-label="Période suivante">›</button>
            </div>
            <div class="range-control" id="range" hidden>
              <label>Du <smartems-date-display><input id="from" type="date"></smartems-date-display></label>
              <label>au <smartems-date-display><input id="to" type="date"></smartems-date-display></label>
            </div>
          </div>
        </header>
        <p>Consommation de fond <strong id="baseline">—</strong></p>
        <div class="bar" aria-hidden="true"><div class="local"></div><div class="grid"></div></div>
        <div class="legend"><span id="local-label"></span><span id="grid-label"></span></div>
        <small id="coverage"></small>
        <small>Consommation de fond : moyenne hors 10 % du temps le plus énergivore de chaque jour. La part locale comprend le PV et la batterie, quelle que soit l’origine de sa charge.</small>
      </ha-card>`;
    for (const button of root.querySelectorAll("[data-period]")) {
      button.onclick = () => {
        this.period = button.dataset.period;
        this.render();
      };
    }
  }

  set history(payload) {
    if (!payload?.today) return;
    this.today = payload.today;
    this.selected ??= this.today;
    this.from ??= this.selected;
    this.to ??= this.selected;
    this.data = payload.consumption ?? {};
    this.render();
  }

  navigate(offset) {
    this.selected = adjacentDate(this.selected, this.period, offset);
    this.render();
  }

  render() {
    if (!this.today) return;
    const root = this.shadowRoot;
    const $ = id => root.getElementById(id);
    const custom = this.period === "range";
    $("calendar").hidden = custom;
    $("range").hidden = !custom;
    for (const button of root.querySelectorAll("[data-period]")) {
      button.setAttribute("aria-pressed", String(button.dataset.period === this.period));
    }
    const length = lengths[this.period];
    if (!custom) {
      const field = $("date");
      const latest = this.today.slice(0, length);
      field.type = { day: "date", month: "month", year: "number" }[this.period];
      field.max = latest;
      field.min = this.period === "year" ? "1000" : "";
      field.value = this.selected.slice(0, length);
      field.parentElement.sync();
      field.onchange = () => {
        const value = field.value;
        const patterns = { day: /^\d{4}-\d{2}-\d{2}$/, month: /^\d{4}-(0[1-9]|1[0-2])$/, year: /^[1-9]\d{3}$/ };
        if (patterns[this.period].test(value) && value <= latest && field.checkValidity()) {
          this.selected = (value + "-01-01").slice(0, 10);
        }
        this.render();
      };
      $("previous").onclick = () => this.navigate(-1);
      $("previous").disabled = this.selected.slice(0, length) <= "1000-01-01".slice(0, length);
      $("next").onclick = () => this.navigate(1);
      $("next").disabled = this.selected.slice(0, length) >= latest;
    } else {
      for (const id of ["from", "to"]) {
        const field = $(id);
        field.max = this.today;
        field.value = this[id];
        field.parentElement.sync();
        field.onchange = () => {
          if (field.value && field.checkValidity()) this[id] = field.value;
          this.render();
        };
      }
    }
    const data = summarize(this.data, this.period, custom ? this.from : this.selected, this.to);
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
      : custom && this.from > this.to
        ? "La date de début doit précéder ou égaler la date de fin."
        : "Données insuffisantes pour cette période.";
  }
}

if (!customElements.get("smartems-consumption-card")) {
  customElements.define("smartems-consumption-card", ConsumptionCard);
}
