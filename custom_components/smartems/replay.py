"""Conservative replay of measured discharge deferred from off-peak to peak."""
from collections import deque
from datetime import datetime


def replay(samples):
    pending = deque()
    stored = moved = savings = minutes = 0.0
    for previous, current in zip(samples, samples[1:]):
        elapsed = (datetime.fromisoformat(current["time"])
                   - datetime.fromisoformat(previous["time"])).total_seconds() / 60
        if not 0 < elapsed <= 6 or any(
            row.get("decision") in (None, "insufficient_data")
            or any(row.get(key) is None for key in ("grid", "battery", "soc", "tariff", "capacity_kwh", "max_discharge_kw"))
            for row in (previous, current)
        ):
            pending.clear()
            stored = 0.0
            continue
        if previous["period"] != current["period"]:
            continue
        minutes += elapsed
        hours = elapsed / 60
        # Energy deferred is measured at discharge output. Using the same
        # discharge efficiency at both times cancels it for matched energy.
        # Keep a 10% margin when translating SOC headroom to usable output.
        headroom = min(row["capacity_kwh"] * (100 - row["soc"]) * 0.009
                       for row in (previous, current))
        if stored > headroom:
            pending.clear()
            stored = 0.0
        if current["period"] == "offpeak" and previous["decision"] == "consider_preserving_for_peak":
            if max(previous["grid"], current["grid"]) > 0:
                continue
            discharge = max(0, -max(previous["battery"], current["battery"])) / 1000
            held = min(discharge * hours, max(0, headroom - stored))
            if held > 0:
                pending.append((held, previous["tariff"]))
                stored += held
        elif current["period"] == "peak" and pending and max(previous["battery"], current["battery"]) <= 0:
            limit = min(row["max_discharge_kw"] + row["battery"] / 1000 for row in (previous, current))
            grid_import = max(0, -max(previous["grid"], current["grid"])) / 1000
            extra = max(0, min(limit, grid_import)) * hours
            while pending and extra > 0:
                available, price = pending[0]
                used = min(extra, available)
                moved += used
                savings += used * (previous["tariff"] - price)
                extra -= used
                stored -= used
                if used == available:
                    pending.popleft()
                else:
                    pending[0] = (available - used, price)
    return {
        "minutes": minutes,
        "shifted_kwh": moved,
        "net_grid_saved_kwh": 0.0,
        "savings_eur": savings,
    }
