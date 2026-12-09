"""Estimate household consumption from consecutive power samples."""
from datetime import datetime
from math import isfinite


def daily_consumption(samples):
    """Integrate observed intervals and trim the highest 10% of load duration."""
    intervals = []
    home_kwh = grid_kwh = minutes = 0.0
    for previous, current in zip(samples, samples[1:]):
        duration = (datetime.fromisoformat(current["time"])
                    - datetime.fromisoformat(previous["time"])).total_seconds() / 60
        if not 0 < duration <= 6:
            continue
        loads = [sample.get("house") for sample in (previous, current)]
        grid = [sample.get("grid") for sample in (previous, current)]
        if any(value is None or not isfinite(value) for value in (*loads, *grid)):
            continue
        load = sum(loads) / 2
        imported = sum(min(load_w, max(0, -grid_w)) for load_w, grid_w in zip(loads, grid)) / 2
        home_kwh += load * duration / 60000
        grid_kwh += imported * duration / 60000
        minutes += duration
        intervals.append((load, duration))
    remaining = minutes * 0.9
    baseline = 0.0
    for load, duration in sorted(intervals):
        used = min(remaining, duration)
        baseline += load * used
        remaining -= used
        if remaining <= 0:
            break
    return {
        "minutes": minutes,
        "home": home_kwh,
        "grid": grid_kwh,
        "baseline_w": baseline / (minutes * 0.9) if minutes else None,
    }


def consumption_periods(days, today):
    target = today.isoformat()
    result = {}
    daily = {
        day: data["consumption"] if "consumption" in data
        else daily_consumption(data.get("samples", []))
        for day, data in days.items()
        if day[:4] == target[:4] and day <= target
    }
    for key, prefix in (("day", target), ("month", target[:7]), ("year", target[:4])):
        rows = [row for day, row in daily.items() if day.startswith(prefix) and row["minutes"]]
        totals = {field: sum(row[field] for row in rows) for field in ("minutes", "home", "grid")}
        totals["days_observed"] = len(rows)
        totals["baseline_w"] = (
            sum(row["baseline_w"] * row["minutes"] for row in rows) / totals["minutes"]
            if rows else None
        )
        result[key] = totals
    return result
