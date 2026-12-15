"""Atomic local history with one retained forecast per day, source and reference."""
from datetime import date, datetime, timedelta

from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .consumption import daily_consumption
from .engine import finance
from .ev_history import ev_finance
from .replay import replay


def decision_history(samples):
    previous = None
    modules = {}
    changes = []
    for sample in samples:
        if "events" in sample:
            for event in sample["events"]:
                module = event["module"]
                signature = (event["decision"], event.get("action"), event.get("status"))
                if modules.get(module) != signature:
                    changes.append(event)
                    modules[module] = signature
            continue
        decision = sample["decision"]
        missing = sample.get("missing_inputs", [])
        state = (decision, missing)
        if state != previous:
            changes.append({"time": sample["time"], "decision": decision, "missing_inputs": missing})
            previous = state
    return changes


def ev_totals(record):
    """Assign the interval across midnight to the closing meter reading."""
    if "ev_finance" in record:
        return record["ev_finance"]
    rows = record.get("samples", [])
    if rows and record.get("ev_previous"):
        rows = [record["ev_previous"], *rows]
    return ev_finance(rows)


class Archive:
    def __init__(self, hass, entry_id):
        self.store = Store(hass, 1, "smartems_" + entry_id)
        self.rows = []
        self.preview_migrated = False
        self.days = {}
        self.runtime = {}

    async def load(self):
        data = await self.store.async_load() or {}
        self.rows = data.get("rows", [])
        self.preview_migrated = data.get("preview_migrated", False)
        self.runtime = data.get("runtime", {})
        self.days = data.get("days", {})

    def day(self, target):
        return self.days.setdefault(target, {"forecasts": {}, "actual": {}, "samples": []})

    def prune(self, now):
        cutoff = (now.date() - timedelta(days=364)).isoformat()
        self.days = {day: data for day, data in self.days.items() if day >= cutoff}
        row_cutoff = (now - timedelta(days=365)).isoformat()
        self.rows = [row for row in self.rows if row["time"] >= row_cutoff]
        recent = (now.date() - timedelta(days=2)).isoformat()
        for day, data in self.days.items():
            samples = data.get("samples", [])
            if day >= recent or not samples:
                continue
            if "consumption" not in data:
                data["consumption"] = daily_consumption(samples)
            if "finance" in data:
                continue
            data["ev_finance"] = ev_totals(data)
            data["ev_finance"]["curve"] = []
            data["finance"] = finance(samples)
            data["replay"] = replay(samples)
            data["decisions"] = decision_history(samples)
            data["samples"] = list({sample["time"][:13]: sample for sample in samples}.values())

    def forecast(self, provider, target, kind, captured, series, total=None, fresh=None):
        forecasts = self.day(target)["forecasts"]
        key = f"{provider}/{kind}"
        prior = forecasts.get(key)
        if prior:
            prior_has_detail = any(prior["series"].values())
            has_detail = any(series.values())
            if prior_has_detail and not has_detail:
                return
            backfill_detail = has_detail and not prior_has_detail
            if prior["captured"] > captured and not backfill_detail:
                return
            if kind != "latest" and fresh is False and prior.get("fresh") is not False:
                return
        forecasts[key] = {"captured": captured, "series": series, "total": total, "fresh": fresh}

    def query(self, target, kind):
        day = self.days.get(target, {})
        forecasts = {key.split("/")[0]: value for key, value in day.get("forecasts", {}).items()
                     if key.endswith("/" + kind)}
        periods = {}
        sessions = {}
        retained = {}
        for key in sorted(self.days):
            if key > target:
                continue
            record = self.days[key]
            totals = ev_totals(record)
            retained[key] = totals
            for session in totals.get("sessions", []):
                if session.get("start"):
                    sessions[str(session["start"])] = session
        events = day.get("decisions")
        if events is None:
            events = decision_history(day.get("samples", []))
        combined = {(e["time"], e.get("module", "battery")): e
                    for e in [*events, *day.get("changes", [])]}
        for name, prefix in (("month", target[:7]), ("year", target[:4])):
            entries = [v for k, v in retained.items() if k.startswith(prefix)]
            periods[name] = {k: sum(e.get(k, 0) for e in entries) for k in ("observed_minutes", "energy", "solar", "battery", "peak", "offpeak", "unattributed_kwh", "reimbursement", "estimated_cost", "priced_kwh")}
        return {
            "ev_sessions": list(reversed(sessions.values())),
            "ev_periods": periods,
            "ev_finance": ev_totals(day),
            "forecasts": forecasts, "actual": day.get("actual", {}),
            "actual_total": day.get("actual_total"), "samples": [
                {k:r.get(k) for k in ("time","grid","battery","pv_dc","house","soc","ev_power")}
                for r in day.get("samples",[])],
            "replay": day["replay"] if "replay" in day else replay(day.get("samples", [])),
            "finance": day["finance"] if "finance" in day else finance(day.get("samples", [])),
            "decisions": sorted(combined.values(), key=lambda event: event["time"]),
            "accuracy": {reference: self.accuracy(target, reference) for reference in ("morning", "previous")},
        }

    def accuracy(self, target, kind):
        end = date.fromisoformat(target)
        results = {}
        for length in (7, 30, 90, 365):
            start = (end - timedelta(days=length)).isoformat()
            pairs = []
            for day, data in self.days.items():
                if not start <= day < target or data.get("actual_total") is None or not data.get("actual_complete"):
                    continue
                actual = data["actual_total"]
                errors = []
                for provider in ("solcast", "open_meteo"):
                    entry = data["forecasts"].get(f"{provider}/{kind}", {})
                    if entry.get("total") is None or entry.get("fresh") is not True:
                        break
                    errors.append(entry["total"] - actual)
                if len(errors) == 2:
                    pairs.append(errors)
            results[length] = {
                "days": len(pairs),
                "models": [{"mae": sum(map(abs, values)) / len(values),
                            "bias": sum(values) / len(values)} for values in zip(*pairs)],
            }
        return results

    async def save(self, now):
        self.prune(now)
        await self.store.async_save({
            "runtime": self.runtime, "rows": self.rows, "days": self.days, "preview_migrated": self.preview_migrated,
        })
