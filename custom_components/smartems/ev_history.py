"""Conservative accounting from contiguous observations, never invent missing energy."""
from datetime import datetime

def ev_finance(samples):
    result = {"energy": 0.0, "observed_minutes": 0, "unattributed_kwh": 0.0,
              "reimbursement": 0.0, "solar": 0.0, "battery": 0.0, "peak": 0.0, "offpeak": 0.0, "estimated_cost": 0.0, "priced_kwh": 0.0, "sessions": [], "curve": []}
    sessions = {}
    for row in samples:
        session = row.get("ev_session")
        if session and session.get("start"):
            sessions[str(session["start"])] = session
        if row.get("ev_power") is not None:
            result["curve"].append({"time": row["time"], "power": row["ev_power"]})
    for a,b in zip(samples,samples[1:]):
        minutes = (datetime.fromisoformat(b["time"])-datetime.fromisoformat(a["time"])).total_seconds()/60
        if a.get("meter_source") != b.get("meter_source"):
            continue
        x,y = a.get("ev_energy"),b.get("ev_energy")
        if not 0 < minutes <= 2 or x is None or y is None or y < x:
            continue
        delta = y-x
        result["energy"] += delta
        result["observed_minutes"] += minutes
        # Grid and battery flows cannot uniquely identify the EV source.
        # Allocate proportionally to observed supply, explicitly as an estimate.
        keys = ("pv_dc", "battery", "grid", "ev_power")
        if any(row.get(k) is None for row in (a,b) for k in keys) or a.get("period") != b.get("period") or a.get("tariff") != b.get("tariff"):
            result["unattributed_kwh"] += delta
        else:
            pv, battery, grid, ev = (sum(row[k] for row in (a,b))/2 for k in keys)
            solar = max(0, pv - max(0, grid) - max(0, battery))
            storage = max(0, -battery)
            imported = max(0, -grid)
            total = solar + storage + imported
            if total <= 0 or ev <= 0 or a.get("tariff") is None:
                result["unattributed_kwh"] += delta
            else:
                result["solar"] += delta * solar / total
                result["battery"] += delta * storage / total
                result["peak" if a["period"] == "peak" else "offpeak"] += delta * imported / total
                # Battery acquisition cost is unknown; do not price it as free.
                result["estimated_cost"] += delta * (imported * a["tariff"] + solar * a.get("injection_tariff", 0)) / total
                result["priced_kwh"] += delta * (imported + solar) / total
        result["reimbursement"] += delta * a.get("reimbursement",0)
    result["sessions"] = list(sessions.values())
    result["net_gain"] = result["reimbursement"] - result["estimated_cost"] if abs(result["priced_kwh"] - result["energy"]) < 1e-6 and result["energy"] > 0 else None
    return result
