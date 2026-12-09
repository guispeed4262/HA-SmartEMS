"""Pure energy calculations, no device writes."""
import math

def finite(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None

def tariff(hour, peak, offpeak):
    return peak if 7 <= hour < 11 or 17 <= hour < 22 else offpeak

def recommendation(soc, forecast, capacity, hour, minimum=5):
    if soc is None or forecast is None:
        return "insufficient_data"
    if soc <= minimum:
        return "native"
    if 7 <= hour < 11 or 17 <= hour < 22:
        return "native"
    if forecast >= capacity * (100-soc)/100:
        return "native"
    return "consider_preserving_for_peak"

def house_load(ac1, ac2, grid):
    return max(0, ac1 + ac2 - grid)
