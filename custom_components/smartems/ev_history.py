"""Conservative accounting from contiguous observations, never invent missing energy."""
from datetime import datetime

def ev_finance(samples):
    result = {"energy": 0.0, "observed_minutes": 0, "unattributed_kwh": 0.0,
              "reimbursement": 0.0, "sessions": [], "curve": []}
    sessions = {}
    for row in samples:
        session = row.get("ev_session")
        if session and session.get("start"):
            sessions[str(session["start"])] = session
        if row.get("ev_power") is not None:
            result["curve"].append({"time": row["time"], "power": row["ev_power"]})
    for a,b in zip(samples,samples[1:]):
        minutes = (datetime.fromisoformat(b["time"])-datetime.fromisoformat(a["time"])).total_seconds()/60
        x,y = a.get("ev_energy"),b.get("ev_energy")
        if not 0 < minutes <= 2 or x is None or y is None or y < x:
            continue
        delta = y-x
        result["energy"] += delta
        result["observed_minutes"] += minutes
        result["unattributed_kwh"] += delta
        result["reimbursement"] += delta * a.get("reimbursement",0)
    result["sessions"] = list(sessions.values())
    return result
