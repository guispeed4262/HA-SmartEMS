"""Meter-based sessions and battery replay from contiguous measurements."""
from datetime import datetime
from math import sqrt
from .ev_history import ev_finance
from .planner import project

FIELDS = ("energy","solar","battery","peak","offpeak","estimated_cost","priced_kwh",
          "reimbursement","unattributed_kwh","observed_minutes")


def empty():
    return dict(in_kwh=0., out_kwh=0., value=0., minutes=0., sessions={}, slots=[])


def add_interval(book, a, b):
    start, end = [datetime.fromisoformat(x["time"]) for x in (a,b)]
    hours = (end-start).total_seconds()/3600
    if not 0<hours<=1/30:
        return
    if all(r.get(k) is not None for r in (a,b) for k in ("grid","battery","tariff","injection_tariff")):
        power = (a["battery"]+b["battery"])/2000
        flow = (a["grid"]+b["grid"])/2000
        before = flow+power
        def value(w):
            return w*(a["injection_tariff"] if w>=0 else a["tariff"])
        book["value"] += hours*(value(flow)-value(before))
        book["minutes"] += hours*60
        book["in_kwh"] += max(0,power)*hours
        book["out_kwh"] += max(0,-power)*hours
        key = (int(start.timestamp())//900,a["period"],a["tariff"])
        if not book["slots"] or tuple(book["slots"][-1]["key"])!=key:
            book["slots"].append(dict(key=list(key),price=a["tariff"],peak=a["period"]=="peak",hours=0,pv=0,load=0))
        slot = book["slots"][-1]
        slot["hours"] += hours
        slot["pv"] += max(0,before)*hours
        slot["load"] += max(0,-before)*hours
    if a.get("meter_source") != b.get("meter_source"):
        return
    metrics = ev_finance([a,b])
    if not metrics["energy"] and not any((r.get("ev_power") or 0)>50 for r in (a,b)):
        return
    sid = b.get("session_key") or a.get("session_key")
    if not sid:
        return
    item = book["sessions"].setdefault(sid,dict(start=sid,curve=[],**dict.fromkeys(FIELDS,0.)))
    item["end"] = b["time"]
    for k in FIELDS:
        item[k] += metrics[k]
    if b.get("ev_power") is not None:
        item["curve"].append([b["time"],b["ev_power"]])


def track(day, row):
    samples = day["samples"]
    prev = samples[-1] if samples else day.get("ev_previous")
    book = day.setdefault("ledger", empty())
    if not prev:
        if (row.get("ev_power") or 0)>50:
            row["session_key"] = row["time"]
        return
    age = (datetime.fromisoformat(row["time"])-datetime.fromisoformat(prev["time"])).total_seconds()
    if 0<age<=120:
        if (row.get("ev_power") or 0)>50 or (row.get("ev_energy") or 0)>(prev.get("ev_energy") or 0):
            row["session_key"] = (prev.get("session_key") if (prev.get("ev_power") or 0)>50 else None) or prev["time"]
        add_interval(book,prev,row)


def rebuild(day):
    if "ledger" in day or "finance" in day:
        return
    rows = day.get("samples",[])
    day["samples"] = []
    for row in rows:
        track(day,row)
        day["samples"].append(row)


def report(days, target, cfg):
    sessions = {}
    totals = empty()
    slots = []
    for key in sorted(k for k in days if k<=target):
        book = days[key].get("ledger",{})
        for k in ("in_kwh","out_kwh","value","minutes"):
            totals[k] += book.get(k,0)
        if key==target:
            slots = book.get("slots",[])
        for sid,part in book.get("sessions",{}).items():
            item = sessions.setdefault(sid,dict(start=sid,curve=[],**dict.fromkeys(FIELDS,0.)))
            item["end"] = part["end"]
            for k in FIELDS:
                item[k] += part[k]
            if key==target:
                item["curve"].extend(part["curve"])
    for item in sessions.values():
        item["net"] = item["reimbursement"]-item["estimated_cost"] if item["energy"]>0 and abs(item["energy"]-item["priced_kwh"])<1e-6 else None
    totals.pop("slots")
    totals["sessions"] = list(reversed(sessions.values()))
    totals["cycles"] = totals["out_kwh"]/cfg["capacity"]/sqrt(cfg["efficiency_pct"]/100)
    totals["wear"] = 100*totals["cycles"]/cfg["rated_cycles"]
    totals["roi"] = 100*totals["value"]/cfg["investment"] if cfg["investment"] else None
    totals["loss"] = totals["in_kwh"]*(1-cfg["efficiency_pct"]/100)
    totals["comparisons"] = []
    if slots:
        base = project(slots,7,cfg["minimum_soc"],cfg,"none")
        for size in (7,14,21):
            power = min(cfg["inverter_kw"],size/2)
            settings = dict(cfg,charge_kw=power,max_discharge_kw=power)
            for mode in ("native","reserve"):
                r = project(slots,size,cfg["minimum_soc"],settings,mode)
                totals["comparisons"].append(dict(size=size,mode=mode,power=power,cost=r["cost"],
                    saving=base["cost"]-r["cost"],losses=r["losses"],cycles=r["cycles"]))
    return totals
