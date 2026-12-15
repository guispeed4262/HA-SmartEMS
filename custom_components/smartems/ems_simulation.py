"""Read-only EV and solar recommendations. No service calls."""
from .engine import finite, quantity, POWER, ENERGY

def recommendations(monitor, data, remaining):
    config = monitor.config
    ev = monitor.number("ev_power", POWER)
    energy = monitor.number("ev_energy", ENERGY)
    session = monitor.state("ev_session")
    connected = monitor.state("ev_connected")
    data.update(ev_power=ev, ev_energy=energy, reimbursement=config.get("ev_reimbursement", 0))
    if session and finite(session.state) is not None:
        attrs = session.attributes
        data["ev_session"] = {"energy": quantity(session, ENERGY),
            "start": attrs.get("session_started_at") or attrs.get("from"),
            "end": attrs.get("session_ended_at") or attrs.get("to")}
    def event(module, decision, reason, current=None, target=None, blocked=False):
        return {"time": data["time"], "module": module, "decision": decision,
                "reason": reason, "current": current, "target": target,
                "status": "blocked" if blocked else "simulated",
                "soc": data["soc"], "pv_power": data["pv_dc"],
                "ev_power": ev, "tariff": data["tariff"]}
    battery = data["decision"]
    events = [event("battery", battery,
        " · ".join(data["missing_inputs"]) if data["missing_inputs"] else
        ("Maintien du mode natif selon SOC, tarif et prévision." if battery == "native" else
         "Préserver la réserve pour les heures pleines."),
        blocked=battery == "insufficient_data")]
    events.append(event("solar", "forecast_available" if remaining is not None and remaining >= 0 else "insufficient_data",
        "Prévision restante disponible." if remaining is not None and remaining >= 0 else "Prévision restante indisponible.",
        remaining, blocked=remaining is None or remaining < 0))
    if config.get("ev_power"):
        if ev is None or connected is None or connected.state not in ("on", "off") or data["grid"] is None or remaining is None or remaining < 0:
            events.append(event("ev", "insufficient_data", "Mesures EV, réseau ou prévisions indisponibles.", blocked=True))
        elif connected.state == "off":
            events.append(event("ev", "ev_idle", "Véhicule non connecté.", ev, 0))
        elif data["grid"] >= 1400:
            events.append(event("ev", "ev_solar", "Surplus réseau mesuré suffisant.", ev, ev + data["grid"]))
        elif data["period"] == "offpeak" and remaining < 1:
            events.append(event("ev", "ev_offpeak", "Heures creuses et faible prévision restante.", ev))
        else:
            events.append(event("ev", "ev_wait", "Attendre un surplus ou un tarif favorable.", ev, 0))
    return events
