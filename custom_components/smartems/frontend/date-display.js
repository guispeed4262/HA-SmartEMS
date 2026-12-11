export function displayDate(value) {
  if (!/^\d{4}-\d{2}(?:-\d{2})?$/.test(value || "")) return value || "";
  return value.split("-").reverse().join("/");
}

class SmartEMSDateDisplay extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" }).innerHTML = `
      <style>
        :host{position:relative;display:inline-flex;align-items:center}
        #display{display:none;pointer-events:none}
        :host([data-format]:not(:focus-within)) #display{display:block;position:absolute;inset-inline-start:9px;font-variant-numeric:tabular-nums}
        :host([data-format]:not(:focus-within)) ::slotted(input){color:transparent;min-width:8rem}
      </style>
      <slot></slot><span id="display" aria-hidden="true"></span>`;
  }

  connectedCallback() {
    this.addEventListener("input", this);
    this.addEventListener("change", this);
    this.sync();
  }

  disconnectedCallback() {
    this.removeEventListener("input", this);
    this.removeEventListener("change", this);
  }

  handleEvent() {
    this.sync();
  }

  sync() {
    const field = this.querySelector("input");
    const formatted = ["date", "month"].includes(field?.type) && Boolean(field.value);
    this.toggleAttribute("data-format", formatted);
    this.shadowRoot.getElementById("display").textContent = formatted ? displayDate(field.value) : "";
  }
}

if (!customElements.get("smartems-date-display")) {
  customElements.define("smartems-date-display", SmartEMSDateDisplay);
}
