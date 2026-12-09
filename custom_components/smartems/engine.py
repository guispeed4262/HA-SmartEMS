"""Pure energy calculations, no device writes."""
import math

def finite(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError, OverflowError):
        return None

def quantity(state, units):
    if state is None:
        return None
    value = finite(state.state)
    scale = units.get(state.attributes.get("unit_of_measurement"))
    return value * scale if value is not None and scale is not None else None


POWER = {"W": 1, "kW": 1000}
ENERGY = {"Wh": 0.001, "kWh": 1, "MWh": 1000}


def peak_period(local, peak_hours, weekdays_only):
    return local.hour in peak_hours and (not weekdays_only or local.weekday() < 5)


def simulate(soc, forecast, capacity, minimum, on_peak, healthy):
    if not healthy or soc is None or forecast is None or not 0 <= soc <= 100 or forecast < 0:
        return "insufficient_data"
    if soc <= minimum or on_peak or forecast >= capacity * (100 - soc) / 100:
        return "native"
    return "consider_preserving_for_peak"


def rates(imported, exported, price, feed_in):
    cost = imported * price if imported is not None else None
    income = exported * feed_in if exported is not None else None
    return {
        "import_cost_per_hour": cost,
        "export_income_per_hour": income,
        "net_cost_per_hour": cost - income if None not in (cost, income) else None,
    }


def finance(rows):
    """Integrate observed rates only over contiguous five-minute intervals."""
    from datetime import datetime

    result = {"observed_minutes": 0, "import_cost": 0.0, "export_income": 0.0}
    for previous, current in zip(rows, rows[1:]):
        minutes = (datetime.fromisoformat(current["time"])
                   - datetime.fromisoformat(previous["time"])).total_seconds() / 60
        # A tariff change between endpoints cannot be priced from these samples.
        if (not 0 < minutes <= 6 or previous.get("tariff") != current.get("tariff")
                or previous.get("net_cost_per_hour") is None
                or current.get("net_cost_per_hour") is None):
            continue
        result["observed_minutes"] += minutes
        for key in ("import_cost", "export_income"):
            result[key] += (previous[key + "_per_hour"] + current[key + "_per_hour"]) * minutes / 120
    result["net_cost"] = result["import_cost"] - result["export_income"]
    return result
