"""Join the forecast, measurements, strategy delay and command boundary."""
from datetime import timedelta, UTC
from .control import faults
from .modes import modes, selected
from .planner import plan, dispatch


def goal(m, local, data, connected):
    state = m.archive.runtime
    meter = data.get("ev_energy")
    if not connected:
        state.pop("goal",None)
        return 0
    if not m.config["goal_kwh"] or meter is None:
        return 0
    departure = local.replace(hour=int(m.config["departure_hour"]),minute=0,second=0,microsecond=0)
    if departure<=local:
        departure += timedelta(days=1)
    item = state.get("goal")
    if not item or item["departure"]!=departure.isoformat() or meter<item["meter"]:
        state["goal"] = item = dict(meter=meter,departure=departure.isoformat())
    return max(0,m.config["goal_kwh"]-meter+item["meter"])


def delayed(state, cmd, now, seconds):
    signature = [cmd["strategy"],cmd["mode"],bool(cmd["grid_w"]),bool(cmd["discharge_w"])]
    if not seconds or signature==state.get("active") or "active" not in state:
        state.update(active=signature,pending=None)
        return False
    if signature!=state.get("pending") or now<state["since"]:
        state.update(pending=signature,since=now)
    if now-state["since"]>=seconds:
        state.update(active=signature,pending=None)
        return False
    return True


async def evaluate(m, data, local, live_only):
    c = m.config
    settings = modes(c)
    real = selected(c)
    data["events"] = [e for e in data["events"] if settings[e["module"]]!="disabled"]
    data["module_modes"] = settings
    issues = list(data["missing_inputs"])+faults(m,local.astimezone(UTC))
    ev_issues = [x for x in issues if x.startswith("ev_")]
    issues = [x for x in issues if not x.startswith("ev_")]
    plug = m.state("ev_connected")
    connected = bool(plug and plug.state in ("on","B","C","D"))
    if c.get("ev_power") and (not plug or plug.state not in ("on","off","A","B","C","D")
                              or data.get("ev_power") is None or data["ev_power"]<0):
        ev_issues.append("Connexion ou puissance EV invalide")
    if c["goal_kwh"] and c.get("ev_power") and data.get("ev_energy") is None:
        ev_issues.append("Compteur EV absent")
    if m.control.armed and "ev" in real:
        issues.extend(ev_issues)
    if issues:
        data.update(decision="insufficient_data",missing_inputs=issues)
        for event in data["events"]:
            event.update(status="blocked",reason=" · ".join(issues),target=None,action="Mesures invalides")
        if m.control.armed:
            await m.control.stop("Mesures indisponibles ou périmées")
        m.projection = {}
        return
    left = 0 if settings["ev"]=="disabled" or ev_issues else goal(m,local,data,connected)
    if not live_only or not m.projection:
        m.projection = plan(m.archive.days,local,c,data["soc"],m.is_peak_at,left)
    p = m.projection
    cmd = dispatch(data,c,p,left,connected and not ev_issues)
    if settings["ev"]=="disabled":
        cmd.update(ev_a=0,mode="idle")
        if (data.get("ev_power") or 0)<=50 and data["soc"]>cmd["target_soc"] and not cmd["grid_w"]:
            cmd["discharge_w"] = int(c["max_discharge_kw"]*1000)
    if settings["battery"]=="disabled":
        cmd.update(grid_w=0,discharge_w=0,strategy="native")
    if "ev" in real and "battery" not in real:
        # Never budget a simulated battery command as available power.
        if data["battery"] < -100 or (c["solar_only"] and data["grid"] < -100 and (data.get("ev_power") or 0)<50):
            cmd.update(ev_a=0,mode="wait")
        if c["solar_only"]:
            supply = max(0,(data.get("ev_power") or 0)+data["grid"]+min(0,data["battery"]))
            amps = min(cmd["ev_a"],int(supply//c["watts_amp"]))
            cmd["ev_a"] = amps if amps>=c["min_amp"] else 0
            if not cmd["ev_a"]:
                cmd["mode"]="wait" if connected else "idle"
    cmd["surplus_w"] = int(max(0,data["grid"]+min(0,data["battery"])-max(0,cmd["ev_a"]*c["watts_amp"]-(data.get("ev_power") or 0))))
    timing = cmd
    if ev_issues and m.archive.runtime.get("active"):
        timing = dict(cmd, mode=m.archive.runtime["active"][1], discharge_w=int(m.archive.runtime["active"][3]))
    if real==("ev",):
        timing = dict(timing, strategy="ev", grid_w=0, discharge_w=0)
    waiting = delayed(m.archive.runtime,timing,local.timestamp(),c["strategy_delay_s"])

    if m.control.armed and "battery" in real and cmd["grid_w"] and (not p["trace"][0]["known"] or p["shortfall"]>0):
        issues.append("Couverture horaire insuffisante ou objectif irréalisable")
    if m.control.armed and "ev" in real and c.get("ev_power") and cmd["ev_a"] and data["battery"] < -100:
        issues.append("Décharge batterie détectée avant recharge EV")
    outgoing = cmd
    if waiting:
        # Never continue a charge through a pending strategy transition.
        outgoing = dict(cmd,ev_a=0,grid_w=0,discharge_w=0,surplus_w=0,mode="wait")
    status = await m.control.apply(outgoing,issues,not live_only)
    if status=="executed" and m.control.last:
        cmd = m.control.last
    if waiting:
        issues.append("Temporisation de changement de stratégie")
        if status=="executed":
            data["hold_confirmed"] = True
    if issues and status!="executed":
        status = "blocked"
    slot = p["trace"][0]
    data["command"] = cmd
    data["decision"] = "native" if cmd["strategy"]=="native" else "consider_preserving_for_peak"
    labels = {"idle":"Arrêt EV","solar":"Recharge solaire","scheduled":"Recharge planifiée","wait":"Attente solaire"}
    for e in data["events"]:
        mod = e["module"]
        e.update(status=status if mod in real or status=="blocked" else "simulated")
        if mod=="battery":
            e.update(decision=data["decision"],action="Limite de décharge",target=cmd["discharge_w"],
                     current=max(0,-data["battery"]),unit="W",
                     reason=f"Stratégie {cmd['strategy']}, réserve {cmd['target_soc']} %, charge réseau {cmd['grid_w']} W. Décharge nulle demandée en cas de recharge EV.")
        elif mod=="solar":
            e.update(decision="full" if slot["full"] else "forecast",action="Projection fin de créneau",
                     current=data["soc"], target=round(slot["soc"],2),unit="%",
                     reason=f"Production {slot['pv']:.2f} kWh, maison {slot['load']:.2f} kWh, injection {slot['export']:.2f} kWh." if slot["known"] else "Prévision horaire manquante, hypothèse de production nulle.")
        else:
            e.update(decision=cmd["mode"],action=labels[cmd["mode"]],unit="A",target=cmd["ev_a"],
                     current=round(data["ev_power"]/c["watts_amp"],2),
                     reason=f"Surplus disponible {cmd['available_w']} W, objectif restant {left:.2f} kWh, départ {p['departure']}.")
        if mod=="solar" and mod in real:
            e.update(action="Surplus disponible",current=data["grid"],target=cmd["surplus_w"],unit="W")
        if mod=="ev" and ev_issues:
            e.update(status="blocked", action="Vérifier les sources EV", decision="insufficient_data",
                     reason=" · ".join(ev_issues),target=None)
        if data.get("hold_confirmed") and mod in real:
            e["action"] = "Maintien temporaire à zéro"
        if issues:
            e["reason"] += " "+" · ".join(issues)
        if status=="blocked" and not waiting:
            e["reason"] += " "+m.control.message

