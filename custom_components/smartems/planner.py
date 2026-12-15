"""UTC time steps, local tariffs. All energy in kWh."""
from datetime import datetime, timedelta, UTC
from statistics import median, mean
from math import sqrt, ceil
from .forecast import timestamp

MODELS = ("solcast", "open_meteo")


def calibration(days, today):
    out = {}
    for model in MODELS:
        pairs = []
        for key in sorted(k for k in days if k < today)[-30:]:
            d = days[key]
            f = d.get("forecasts", {}).get(model + "/morning", {})
            if d.get("actual_complete") and f.get("fresh") is True and (f.get("total") or 0) > .1 and d.get("actual_total") is not None:
                pairs.append((d["actual_total"], f["total"]))
        factor = max(.5, min(1.5, sum(a for a,b in pairs)/sum(b for a,b in pairs))) if len(pairs)>=3 else 1
        mae = mean(abs(a-b*factor) for a,b in pairs) if len(pairs)>=3 else None
        out[model] = dict(days=len(pairs), factor=factor, mae=mae)
    for model, info in out.items():
        other = out["open_meteo" if model=="solcast" else "solcast"]
        info["weight"] = .5 if None in (info["mae"], other["mae"]) else (other["mae"]+.1)/(info["mae"]+other["mae"]+.2)
    return out


def project(slots, capacity, soc, cfg, strategy):
    eta = sqrt(cfg["efficiency_pct"]/100)
    energy = capacity*soc/100
    floor = capacity*cfg["minimum_soc"]/100
    cost = losses = discharged = 0
    trace = []
    for i, t in enumerate(slots):
        dt = t["hours"]
        reserve = floor
        if strategy == "reserve" and not t["peak"]:
            need = 0
            for future in slots[i+1:]:
                if future["peak"]:
                    need += max(0, future["load"]-future["pv"])/eta
                elif need:
                    break
            reserve = min(capacity, floor+need)
        net = t["pv"]-t["load"]-t.get("ev",0)
        charge = min(max(0, net), cfg["charge_kw"]*dt, max(0,capacity-energy)/eta)
        grid = 0
        if (strategy=="reserve" and cfg["grid_opt_in"] and not t["peak"]
                and not t.get("ev") and net<=0 and cfg["peak"]*eta**2 > t["price"]):
            solar = sum(max(0,r["pv"]-r["load"]-r.get("ev",0)) for r in slots[i+1:i+13])
            grid = min(cfg["charge_kw"]*dt, max(0,(reserve-energy)/eta-solar))
        discharge = 0 if strategy=="none" or t.get("ev") else min(
            max(0,-net), cfg["max_discharge_kw"]*dt, max(0,energy-reserve)*eta)
        if strategy=="none":
            charge = grid = 0
        energy += (charge+grid)*eta-discharge/eta
        losses += (charge+grid)*(1-eta)+discharge*(1/eta-1)
        discharged += discharge
        flow = net-charge-grid+discharge
        cost += max(0,-flow)*t["price"]-max(0,flow)*cfg["injection"]
        trace.append(dict(**t, soc=100*energy/capacity, target=100*reserve/capacity,
                          grid_charge=grid, export=max(0,flow), full=energy>=capacity-.001))
    return dict(cost=cost, losses=losses, cycles=discharged/(capacity*eta),
                final=energy, trace=trace, adjusted=cost-(energy-capacity*soc/100)*eta*min(cfg["offpeak"],cfg["peak"]))


def plan(days, local, cfg, soc, peak_at, ev_remaining):
    today = local.date().isoformat()
    fits = calibration(days, today)
    profile = [[] for _ in range(24)]
    for key in sorted(k for k in days if k<today)[-28:]:
        for row in days[key].get("samples",[]):
            if row.get("house") is not None:
                h = datetime.fromisoformat(row["time"]).astimezone(local.tzinfo).hour
                profile[h].append(max(0,row["house"]-(row.get("ev_power") or 0))/1000)
    values = {}
    for n in range(3):
        key = (local.date()+timedelta(days=n)).isoformat()
        forecasts = days.get(key,{}).get("forecasts",{})
        for name in MODELS:
            source = forecasts.get(name+"/latest",{})
            captured = timestamp(source.get("captured"),local.tzinfo)
            if source.get("fresh") is False or not captured or not 0 <= (local.astimezone(UTC)-captured).total_seconds() <= 43200:
                continue
            for start, kwh in source["series"].get("p50" if name=="solcast" else name,{}).items():
                fit = fits[name]
                values.setdefault(timestamp(start,local.tzinfo),[]).append((kwh*fit["factor"],fit["weight"]))
    now = local.astimezone(UTC)
    base = now.replace(minute=0,second=0,microsecond=0)
    departure = local.replace(hour=int(cfg["departure_hour"]),minute=0,second=0,microsecond=0)
    if departure <= local:
        departure += timedelta(days=1)
    slots = []
    for i in range(49):
        start = base+timedelta(hours=i)
        duration = (min(start+timedelta(hours=1),now+timedelta(hours=48))-max(now,start)).total_seconds()/3600
        if duration<=0:
            continue
        wall = start.astimezone(local.tzinfo)
        peak = peak_at(wall)
        estimates = values.get(start,[])
        pv = sum(v*w for v,w in estimates)/sum(w for v,w in estimates) if estimates else 0
        hist = profile[wall.hour]
        slots.append(dict(time=wall.isoformat(), hours=duration, peak=peak, price=cfg["peak" if peak else "offpeak"],
                          pv=pv*duration, known=bool(estimates), load=(median(hist) if hist else cfg["base_kw"])*duration,
                          ev=0, eligible=start<departure.astimezone(UTC)))
    left = ev_remaining
    eligible = [s for s in slots if s["eligible"]]
    for solar in (True,False):
        if not solar and cfg["solar_only"]:
            break
        for t in sorted(eligible,key=lambda x:(x["price"],x["time"])):
            maximum = int(cfg["ev_limit_w"]//cfg["watts_amp"])*cfg["watts_amp"]/1000*t["hours"]
            if maximum < cfg["watts_amp"]*cfg["min_amp"]*t["hours"]/1000:
                continue
            if solar:
                maximum = min(maximum,max(0,t["pv"]-t["load"]))
                if maximum < cfg["watts_amp"]*cfg["min_amp"]*t["hours"]/1000:
                    continue
            take = min(left,max(0,maximum-t["ev"]))
            t["ev"] += take
            left -= take
    runs = {mode:project(slots,cfg["capacity"],soc,cfg,mode) for mode in ("none","native","reserve")}
    best = "native" if cfg.get("strategy")=="self_consumption" else min(("native","reserve"),key=lambda k:runs[k]["adjusted"])
    trace = runs[best]["trace"]
    return dict(trace=trace, calibration=fits, strategy=best, shortfall=left,
                departure=departure.isoformat(), history_hours=sum(bool(h) for h in profile),
                costs={k:{p:v for p,v in r.items() if p!="trace"} for k,r in runs.items()})


def dispatch(data, cfg, plan, remaining, connected):
    """Prioritise domestic load, then reserve or EV. Never feed an EV from storage."""
    slot = plan["trace"][0]
    ev = max(0,data.get("ev_power") or 0)
    available = max(0,ev+data["grid"]+min(0,data["battery"]))
    if cfg["battery_first"]:
        if data["soc"] < slot["target"]:
            available = max(0,available-max(0,cfg["charge_kw"]*1000-max(0,data["battery"])))
    elif data["grid"]>=0:
        available += max(0,data["battery"])
    available = min(available, max(0,data.get("pv_dc") or 0)) if cfg["solar_only"] else available
    limit = int(cfg["ev_limit_w"]//cfg["watts_amp"])
    amps = min(limit,int(available//cfg["watts_amp"]))
    minimum = int(cfg["min_amp"])
    if amps < minimum:
        amps = 0
    mode = "solar" if amps else "wait"
    if not cfg["solar_only"] and remaining>0 and slot["ev"]>0 and slot["ev"]>max(0,slot["pv"]-slot["load"]):
        amps = min(limit,max(minimum,ceil(slot["ev"]*1000/slot["hours"]/cfg["watts_amp"])))
        mode = "scheduled"
    if not connected or (cfg["goal_kwh"] and remaining<=0) or 0<amps<minimum:
        amps,mode = 0,"idle"
    dis = 0 if amps or ev>50 or data["soc"]<=slot["target"] else int(cfg["max_discharge_kw"]*1000)
    grid = 0 if amps or ev>50 or not slot["known"] else int(slot["grid_charge"]*1000/slot["hours"])
    if grid:
        dis = 0
    return dict(ev_a=amps, discharge_w=dis, grid_w=grid, target_soc=round(slot["target"],2),
                mode=mode, available_w=round(available), strategy=plan["strategy"])

