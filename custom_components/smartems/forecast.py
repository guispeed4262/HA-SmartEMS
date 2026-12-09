"""Normalize provider and V6.1 forecast data to UTC hourly kWh."""
import ast
import json
import re
from datetime import datetime, timedelta, timezone

from .engine import finite

UTC = timezone.utc


def timestamp(value, zone):
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if dt.tzinfo is None:
        first, second = (dt.replace(tzinfo=zone, fold=fold) for fold in (0, 1))
        if first.utcoffset() != second.utcoffset():
            return None
        dt = first
    return dt.astimezone(UTC)


def structured(value):
    if isinstance(value, str) and len(value) < 200_000:
        for parser in (json.loads, ast.literal_eval):
            try:
                return parser(value)
            except (ValueError, SyntaxError, RecursionError):
                continue
    return value


def hourly(values, zone, scale=1):
    values = structured(values)
    result = {}
    if isinstance(values, dict):
        for start, value in values.items():
            dt, n = timestamp(start, zone), finite(value)
            if dt is not None and dt.minute == dt.second == 0 and n is not None and n >= 0:
                result[dt.isoformat()] = n * scale
    return result


def solcast_rows(value, zone):
    rows = structured(value)
    if not isinstance(rows, str):
        return rows
    # Older template states serialize Python datetimes inside the list.
    pattern = r"datetime\.datetime\((\d+(?:,\s*\d+){4,5}),\s*tzinfo=zoneinfo\.ZoneInfo\(key=['\"][^'\"]+['\"]\)\)"

    def replace(match):
        try:
            dt = datetime(*map(int, match[1].split(",")))
            parsed = timestamp(dt, zone)
            return repr(parsed.isoformat()) if parsed else "None"
        except ValueError:
            return "None"

    return structured(re.sub(pattern, replace, rows))


def normalize(provider, attributes, zone):
    if provider == "open_meteo":
        return {"open_meteo": hourly(
            attributes.get("previsions_horaires_wh") or attributes.get("wh_period"),
            zone, 0.001,
        )}
    half = attributes.get("previsions_30min_kw") or attributes.get("detailedForecast")
    values = solcast_rows(half or attributes.get("detailedHourly"), zone)
    result = {key: {} for key in ("p10", "p50", "p90")}
    if not isinstance(values, (tuple, list)):
        return result
    slots = {}
    for row in values:
        if not isinstance(row, dict):
            continue
        dt = timestamp(row.get("period_start"), zone)
        if dt and dt.second == 0 and dt.minute in ((0, 30) if half else (0,)):
            slots[dt] = row
    for start, row in slots.items():
        if start.minute:
            continue
        other = slots.get(start + timedelta(minutes=30)) if half else row
        if other is None:
            continue
        for key, field in (("p10", "pv_estimate10"), ("p50", "pv_estimate"), ("p90", "pv_estimate90")):
            pair = [finite(item.get(field)) for item in (row, other)]
            if all(value is not None and value >= 0 for value in pair):
                result[key][start.isoformat()] = sum(pair) / 2
    return result
