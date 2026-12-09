const tag = "photovoltaique-toiture-card";

function findCard(value) {
  if (!value || typeof value !== "object") return undefined;
  if (value.type === "custom:" + tag) return value;
  for (const child of Object.values(value)) {
    const card = findCard(child);
    if (card) return card;
  }
}

async function loadCard(hass) {
  if (customElements.get(tag)) return;
  const resources = await hass.callWS({ type: "lovelace/resources" });
  const resource = resources.find(item => {
    const url = new URL(item.url, location.origin);
    return url.origin === location.origin && /(?:photovoltaique.*toiture|toiture.*photovoltaique)/i.test(url.pathname);
  });
  if (!resource) return;
  await import(new URL(resource.url, location.origin).href);
}

export async function showRoof(panel) {
  const box = panel.$("huawei");
  if (box.firstElementChild?.localName === tag) return;
  box.textContent = "Chargement de la carte Toiture…";
  const request = panel.huaweiRequest = (panel.huaweiRequest || 0) + 1;
  const hass = panel._hass;
  let original;
  try {
    const path = await panel.legacyDashboard;
    const locations = path ? [path, null] : [null];
    for (const dashboard of locations) {
      const config = await hass.callWS({
        type: "lovelace/config", ...(dashboard && { url_path: dashboard }),
      }).catch(() => undefined);
      const view = config?.views?.find(item => findCard(item));
      if (!view) continue;
      original = dashboard ? "/" + dashboard : "/lovelace";
      if (/^[a-z0-9_-]+$/i.test(view.path || "")) original += "/" + view.path;
      const cardConfig = findCard(view);
      await loadCard(hass);
      if (!customElements.get(tag)) break;
      if (request !== panel.huaweiRequest || panel.page !== "roof") return;
      const card = document.createElement(tag);
      card.setConfig(structuredClone(cardConfig));
      card.hass = panel._hass;
      box.replaceChildren(card);
      return;
    }
  } catch {
    // The original Lovelace view remains accessible.
  }
  if (request !== panel.huaweiRequest || panel.page !== "roof") return;
  box.textContent = "La carte Toiture n’a pas pu être chargée dans SmartEMS.";
  if (original) {
    const link = document.createElement("a");
    link.href = original;
    link.textContent = "Ouvrir la vue Toiture d’origine";
    box.append(link);
  }
}
