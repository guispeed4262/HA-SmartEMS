"""Read-only decisions. A pending strategy never represents an executed command."""
from datetime import datetime
from .engine import quantity, POWER, ENERGY


def recommendations(monitor, data, remaining):
    cfg = monitor.config
    ev = monitor.number("ev_power", POWER)
    session = monitor.state("ev_session")
    connected = monitor.state("ev_connected")
    data.update(ev_power=ev, ev_energy=monitor.number("ev_energy", ENERGY),
                reimbursement=cfg.get("ev_reimbursement", 0))
    if session and quantity(session, ENERGY) is not None:
        attrs = session.attributes
        start = attrs.get("session_started_at") or attrs.get("from")
        end = attrs.get("session_ended_at") or attrs.get("to")
        data["ev_session"] = dict(energy=quantity(session, ENERGY),
                                  start=str(start) if start else None,
                                  end=str(end) if end else None)
    events = []
    now = datetime.fromisoformat(data["time"]).timestamp()
    delay = cfg.get("strategy_delay_s", 120)
    if not hasattr(monitor, "strategies"):
        monitor.strategies = {}

    def add(module, key, action, reason, current, target, unit, immediate=False):
        states = monitor.strategies
        active, pending, since = states.get(module, (None, None, now))
        status = "simulated"
        if key == "insufficient_data":
            status = "blocked"
            states.pop(module, None)
        elif active and active != key and delay and not immediate:
            if pending != key:
                since = now
            if now - since < delay:
                states[module] = (active, key, since)
                status = "blocked"
                reason += f" Temporisation de {delay:g} s depuis {datetime.fromtimestamp(since, datetime.fromisoformat(data['time']).tzinfo).isoformat()}."
                if module == "battery":
                    data["decision"] = active
        if status == "simulated":
            states[module] = (key, None, now)
        events.append(dict(time=data["time"], module=module, decision=key, action=action,
                           reason=reason, current=current, target=target, unit=unit,
                           status=status, soc=data["soc"], pv_power=data["pv_dc"],
                           ev_power=ev, tariff=data["tariff"]))

    soc, grid, battery = data["soc"], data["grid"], data["battery"]
    key = data["decision"]
    peak = data["period"] == "peak"
    if key == "insufficient_data":
        reason = " · ".join(data["missing_inputs"])
        add("battery", key, "Données insuffisantes", reason, battery, None, "W")
        add("solar", key, "Données insuffisantes", reason, soc, None, "%")
    else:
        capacity = cfg["capacity"]
        room = capacity * (100 - soc) / 100
        low = soc <= cfg["minimum_soc"]
        reason = (f"SOC {soc:.1f} %, minimum {cfg['minimum_soc']:g} %, "
                  f"{'HP' if peak else 'HC'}, prévision {remaining:.2f} kWh "
                  f"pour {room:.2f} kWh disponibles en batterie. ")
        preserve = key != "native"
        why = ("Réserve minimale atteinte." if low else
               "Autoconsommation sélectionnée." if cfg.get("strategy") == "self_consumption" else
               "Décharge autorisée en HP." if peak else
               "Prévision insuffisante pour remplir la batterie avant les HP." if preserve else
               "Production prévue suffisante hors consommation.")
        add("battery", key, "Préserver la réserve" if preserve else "Mode Huawei",
            reason + why, max(0, -battery), 0 if preserve or low else cfg["max_discharge_kw"] * 1000,
            "W de décharge (cible maximale)", low)
        add("solar", "solar_surplus" if remaining > room else "solar_store",
            "Surplus potentiel après stockage" if remaining > room else "Privilégier le stockage",
            reason + f"Excédent potentiel {max(0, remaining-room):.2f} kWh hors usages et pertes.",
            soc, round(min(100, soc + remaining * 100 / capacity), 1), "% SOC théorique")

    if cfg.get("ev_power"):
        def charge(key, action, reason, target, immediate=False):
            add("ev", key, action, reason, ev, target, "W", immediate)
        if connected and connected.state in ("off", "A"):
            charge("ev_idle", "Débranché", "Véhicule absent.", 0, True)
        elif (ev is None or ev < 0 or not connected or connected.state not in ("on", "B", "C", "D")
              or grid is None or battery is None or remaining is None or remaining < 0):
            charge("insufficient_data", "Mesures manquantes",
                   "Vérifier connexion, puissance EV, batterie, réseau et prévision.", None)
        else:
            available = max(0, ev + grid + min(0, battery))
            limit = cfg.get("ev_limit_w", 3700)
            reason = (f"{'HP' if peak else 'HC'}, disponible hors décharge {available:.0f} W, "
                      f"seuil 1 400 W, plafond {limit:g} W, reste solaire {remaining:.2f} kWh.")
            if min(limit, available) >= 1400:
                charge("ev_solar", "Recharge solaire", reason, round(min(limit, available)))
            elif not peak and remaining < 1 and limit >= 1400:
                charge("ev_offpeak", "Recharge en HC", reason + " Prévision sous 1 kWh.", limit)
            else:
                charge("ev_wait", "Attendre", reason, 0)
    return events
