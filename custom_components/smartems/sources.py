"""Read-only source resolution. Never infer control targets."""
import re

BATTERY = {
    "soc_floor": ("end_of_discharge_soc", "soc_minimum", "soc_de_fin_de_decharge", "fin_de_decharge_soc", "soc_fin_de_decharge"),
    "soc_ceiling": ("end_of_charge_soc", "soc_maximum", "soc_de_fin_de_charge", "fin_de_charge_soc", "soc_fin_de_charge"),
    "charge_limit": ("maximum_charging_power", "max_charging_power", "puissance_maximale_de_charge", "puissance_de_charge_maximale"),
    "discharge_limit": ("maximum_discharging_power", "max_discharging_power", "puissance_maximale_de_decharge", "puissance_de_decharge_maximale"),
    "grid_enabled": ("charge_from_grid", "charge_depuis_le_reseau", "charge_a_partir_du_reseau", "charge_sur_reseau"),
}
EV = {
    "ev_power": ("puissance", "power"),
    "ev_energy": ("energie_importee", "imported_energy", "energy_imported"),
    "ev_session": ("session", "session_energy"),
    "ev_connected": ("etat_evcc", "evcc_state"),
    "ev_status": ("etat_evse", "evse_status"),
    "ev_charge": ("etat_de_charge", "charging_state", "charging_status"),
    "ev_current": ("courant", "current"),
    "ev_max": ("courant_maximal", "connector_max_current", "maximum_current"),
    "ev_limit": ("limite_de_courant_de_charge", "max_charging_speed", "charging_current_limit"),
    "ev_mode": ("mode_de_charge", "charging_mode"),
}


def resolve(ids, cfg, lookup):
    result = {}
    anchor = cfg.get("battery_soc")
    entry = lookup(anchor) if anchor else None
    device = getattr(entry, "device_id", None)
    prefix = re.sub(r"_(etat_de_charge|etat_de_capacite|state_of_capacity|state_of_charge|soc)$", "", (anchor or "").partition(".")[2])
    for key, aliases in BATTERY.items():
        domain = "switch" if key == "grid_enabled" else "number"
        matches = []
        for eid in ids:
            if not eid.startswith(domain+"."):
                continue
            reg = lookup(eid)
            if device and reg and reg.device_id and reg.device_id != device:
                continue
            if (device and reg and reg.device_id == device and
                    (getattr(reg,"translation_key",None) in aliases or eid.endswith(tuple("_"+a for a in aliases)))):
                matches.append(eid)
            elif prefix and eid in {domain+"."+prefix+"_"+a for a in aliases}:
                matches.append(eid)
        if len(matches)==1:
            result[key] = matches[0]
    groups = {}
    for eid in ids:
        match = re.fullmatch(r"(sensor|number|select)\.(.+_connector_\d+)_(.+)", eid)
        if not match:
            continue
        domain, station, suffix = match.groups()
        reg = lookup(eid)
        for key, aliases in EV.items():
            expected = "number" if key in ("ev_limit","ev_max") else "select" if key=="ev_mode" else "sensor"
            if domain == expected and (suffix in aliases or getattr(reg,"translation_key",None) in aliases):
                groups.setdefault(station,{}).setdefault(key,[]).append(eid)
    valid = []
    for group in groups.values():
        values = {k:v[0] for k,v in group.items() if len(v)==1}
        if not values.get("ev_power") or not (values.get("ev_status") or values.get("ev_session")):
            continue
        if any(cfg.get(k) and cfg[k] != values.get(k) for k in ("ev_power","ev_energy","ev_session")):
            continue
        if cfg.get("ev_connected") and "_connector_" in cfg["ev_connected"] and cfg["ev_connected"] != values.get("ev_connected"):
            continue
        valid.append(values)
    if len(valid)==1:
        result.update(valid[0])
    return {k:v for k,v in result.items() if not cfg.get(k)}
