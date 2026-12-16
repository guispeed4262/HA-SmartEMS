"""Read-only energy monitoring, forecast capture and simulation."""
from homeassistant.core import callback
import asyncio
import logging
from datetime import UTC, timedelta

from homeassistant.helpers.event import async_track_time_interval, async_track_state_change_event, async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from homeassistant.helpers.storage import Store
from .archive import Archive
from .control import Control
from .sources import resolve, EV
from .coordinator8 import evaluate
from .ledger import track, rebuild
from .ems_simulation import recommendations
from .config_flow import SOURCES, DEFAULTS, parse_hours
from .engine import ENERGY, POWER, finite, peak_period, quantity, rates, simulate
from .forecast import hourly, normalize, structured, timestamp

from .solcast import cached_forecast

_LOGGER = logging.getLogger(__name__)
MODELS = ("solcast", "open_meteo")


class Monitor(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name="SmartEMS")
        self.config = DEFAULTS | entry.data
        self.explicit = dict(self.config)
        self.detected = {}
        self.archive = Archive(hass, entry.entry_id)
        self.cancel = None
        self.closed = False
        self.projection = {}
        self.control = Control(self, Store(hass, 1, "smartems_guard_"+entry.entry_id))
        self.unsubscribe = self.pending = None
        self.lock = asyncio.Lock()

    @property
    def latest(self):
        return self.data or {}

    def state(self, key):
        return self.hass.states.get(self.config.get(key) or "")

    def number(self, key, units):
        return quantity(self.state(key), units)

    def capture(self, state, provider, target, kind, now, zone, cache=None):
        if state is None or finite(state.state) is None:
            return
        attrs = state.attributes
        if attrs.get("date_prevision", target) != target:
            return
        captured = timestamp(attrs.get("date_enregistrement"), zone) or state.last_updated
        series = normalize(provider, attrs, zone)
        if cache and not series.get("p50"):
            series = normalize(provider, {"detailedForecast": cache}, zone)
        series = {key: {t: v for t, v in values.items()
                        if timestamp(t, zone).astimezone(zone).date().isoformat() == target}
                  for key, values in series.items()}
        total = quantity(state, ENERGY)
        fresh = attrs.get("fraicheur_ok")
        if isinstance(fresh, str):
            fresh = fresh.lower() == "true"
        series_key = "p50" if provider == "solcast" else provider
        if provider == "solcast" and kind == "latest" and not series.get("p50") and self.config["legacy_import"]:
            today = now.astimezone(zone).date().isoformat()
            suffix = "aujourd_hui" if target == today else "demain"
            legacy = self.hass.states.get(f"sensor.pv_solcast_historique_{suffix}")
            if legacy and legacy.attributes.get("date_prevision") == target:
                legacy_series = normalize(provider, legacy.attributes, zone)
                if legacy_series.get("p50"):
                    series = {key: {t: v for t, v in values.items()
                                    if timestamp(t, zone).astimezone(zone).date().isoformat() == target}
                              for key, values in legacy_series.items()}
                    captured = timestamp(legacy.attributes.get("date_enregistrement"), zone) or legacy.last_updated
                    total = quantity(legacy, ENERGY)
                    fresh = legacy.attributes.get("fraicheur_ok")
        if total is None and not series.get(series_key):
            return
        if kind != "latest" and fresh is None:
            fresh = timedelta() <= now - captured <= timedelta(hours=12)
        self.archive.forecast(provider, target, kind, captured.isoformat(), series, total, fresh)

    def legacy(self, now, zone):
        """Copy restorable V6.1 references and bilan data without changing their source."""
        for provider in MODELS:
            for suffix, kind in (("reference_matin", "morning"),
                                 ("reference_veille", "previous"),
                                 ("veille_du_jour", "previous")):
                state = self.hass.states.get(f"sensor.pv_{provider}_{suffix}")
                target = state.attributes.get("date_prevision") if state else None
                if isinstance(target, str) and timestamp(target, zone):
                    self.capture(state, provider, target, kind, now, zone)

        history = self.hass.states.get("sensor.pv_production_horaire_historique")
        if history:
            for start, value in hourly(history.attributes.get("heures"), zone).items():
                target = timestamp(start, zone).astimezone(zone).date().isoformat()
                self.archive.day(target)["actual"].setdefault(start, value)
        bilan = self.hass.states.get("sensor.pv_bilan_previsions")
        rows = structured(bilan.attributes.get("jours")) if bilan else None
        for row in rows if isinstance(rows, (tuple, list)) else ():
            target = row.get("date") if isinstance(row, dict) else None
            if not isinstance(target, str) or not timestamp(target, zone):
                continue
            actual = finite(row.get("reel"))
            if actual is None or actual < 0:
                continue
            day = self.archive.day(target)
            day.setdefault("actual_total", actual)
            day["actual_complete"] = True
            for provider in MODELS:
                for suffix, kind in (("reference_matin", "morning"), ("veille_du_jour", "previous")):
                    error = finite(row.get(f"{provider}_{suffix}"))
                    if error is not None and f"{provider}/{kind}" not in day["forecasts"]:
                        self.archive.forecast(provider, target, kind, target, {}, actual + error, True)

    async def start(self):
        await self.archive.load()
        await self.control.start()
        for d in self.archive.days.values():
            rebuild(d)
        # Recover old SmartEMS snapshots without changing their original payload.
        zone = dt_util.DEFAULT_TIME_ZONE
        for row in self.archive.rows if not self.archive.preview_migrated else ():
            when = timestamp(row.get("time"), zone)
            if when is None:
                continue
            target = when.astimezone(zone).date().isoformat()
            for model in MODELS:
                old = row.get(model)
                if old:
                    attrs = old.get("attributes", {})
                    day = attrs.get("date_prevision") or target
                    self.archive.forecast(
                        model, day, "latest", when.isoformat(),
                        normalize(model, attrs, zone), finite(old.get("value")),
                    )
        self.archive.preview_migrated = True
        await self.tick()
        self.cancel = async_track_time_interval(self.hass, self.tick, timedelta(seconds=60))

    def discover(self):
        from homeassistant.helpers import entity_registry as er
        registry = er.async_get(self.hass)
        found = resolve(self.hass.states.async_entity_ids(), self.explicit, registry.async_get)
        if self.explicit.get("allow_pilot") and self.explicit.get("ev_mode_setting")=="real":
            found = {k:v for k,v in found.items() if k not in EV}
        if self.unsubscribe and self.detected == found:
            return
        self.detected = found
        self.config = self.explicit | found
        if self.unsubscribe:
            self.unsubscribe()
            self.unsubscribe = None
        sources = {self.config[k] for k in (*SOURCES, "ev_connected", "link_ok") if self.config.get(k)}
        if sources:
            self.unsubscribe = async_track_state_change_event(self.hass, list(sources), self.changed)

    @callback
    def changed(self, event):
        if not self.closed and self.pending is None:
            self.pending = async_call_later(self.hass, 2, self.refresh_decisions)

    async def refresh_decisions(self, scheduled):
        self.pending = None
        async with self.lock:
            if not self.closed:
                await self.checked_sample(True)

    async def tick(self, scheduled=None):
        async with self.lock:
            if not self.closed:
                await self.checked_sample(False)

    async def checked_sample(self, live_only):
        try:
            await self.sample(live_only)
        except Exception:
            if self.control.armed:
                await self.control.stop("Erreur de calcul")
            raise

    def is_peak_at(self, local):
        return peak_period(local, parse_hours(self.config["peak_hours"]), self.config["weekdays_only"])

    def tariff_period_end(self, local):
        """Find the next tariff change on the local weekly schedule."""
        hours = parse_hours(self.config["peak_hours"])
        weekdays_only = self.config["weekdays_only"]
        if not hours or (len(hours) == 24 and not weekdays_only):
            return None
        current = peak_period(local, hours, weekdays_only)
        start = local.astimezone(UTC)
        probe = local.replace(minute=0, second=0, microsecond=0).astimezone(UTC)
        for offset in range(1, 24 * 8 + 1):
            candidate = (probe + timedelta(hours=offset)).astimezone(local.tzinfo)
            if candidate.astimezone(UTC) <= start:
                continue
            if peak_period(candidate, hours, weekdays_only) != current:
                return candidate
        return None

    async def sample(self, live_only=False):
        if not live_only:
            self.discover()
        now = dt_util.utcnow()
        local = dt_util.as_local(now)
        zone = local.tzinfo
        target = local.date().isoformat()
        tomorrow = (local.date() + timedelta(days=1)).isoformat()
        config = self.config
        is_peak = self.is_peak_at(local)
        price = config["peak" if is_peak else "offpeak"]
        soc = self.number("battery_soc", {"%": 1})
        battery, grid, pv1, pv2, ac1, ac2 = (
            self.number(key, POWER) for key in ("battery_power", "grid_power", "pv_1", "pv_2", "ac_1", "ac_2")
        )
        expected_ac = [ac1] + ([ac2] if config.get("pv_2") or config.get("ac_2") else [])
        house = max(0, sum(expected_ac) - grid) if None not in [*expected_ac, grid] else None
        imported = max(0, -grid) if grid is not None else None
        exported = max(0, grid) if grid is not None else None
        actual = self.number("actual_today", ENERGY)
        sol_remaining = self.number("forecast_remaining", ENERGY)
        meteo_remaining = self.number("meteo_remaining", ENERGY)
        remaining = None
        for key, value in (("forecast_remaining", sol_remaining), ("meteo_remaining", meteo_remaining)):
            source = self.state(key)
            if value is not None and value>=0 and source and 0 <= (now-getattr(source,"last_reported",source.last_updated)).total_seconds() <= 43200:
                remaining = value
                break
        missing = []
        for key, label, value in (
            ("battery_power", "Puissance batterie", battery),
            ("grid_power", "Puissance réseau", grid),
            ("pv_1", "PV DC de l’onduleur 1", pv1),
            ("pv_2", "PV DC de l’onduleur 2", pv2),
            ("battery_soc", "Niveau de batterie", soc if soc is not None and 0 <= soc <= 100 else None),
        ):
            if value is None and (key != "pv_2" or config.get(key)):
                entity = config.get(key)
                missing.append(f"{label} ({entity})" if entity else f"{label} (capteur non configuré)")
        if remaining is None or remaining < 0:
            entities = ", ".join(config[key] for key in ("forecast_remaining", "meteo_remaining") if config.get(key))
            missing.append(f"Prévision solaire restante ({entities or 'capteurs non configurés'})")
        pv_values = [pv1] + ([pv2] if config.get("pv_2") else [])
        data = {
            "time": now.isoformat(), "soc": soc, "pv1_dc": pv1, "pv2_dc": pv2,
            "pv_dc": sum(pv_values) if None not in pv_values else None,
            "ac1": ac1, "ac2": ac2, "battery": battery, "grid": grid, "house": house,
            "injection_tariff": config["injection"], "tariff": price, "period": "peak" if is_peak else "offpeak", "actual_today": actual,
            "solcast_end_of_day": actual + sol_remaining if None not in (actual, sol_remaining) else None,
            "open_meteo_end_of_day": actual + meteo_remaining if None not in (actual, meteo_remaining) else None,
            "mode": "simulation",
            "decision": simulate(soc, remaining, config["capacity"], config["minimum_soc"], is_peak, not missing),
            "missing_inputs": missing,
            "capacity_kwh": config["capacity"], "max_discharge_kw": config["max_discharge_kw"],
            **rates(imported / 1000 if imported is not None else None,
                    exported / 1000 if exported is not None else None, price, config["injection"]),
        }
        if config.get("strategy") == "self_consumption" and data["decision"] != "insufficient_data":
            data["decision"] = "native"
        data["events"] = recommendations(self, data, remaining)
        day = self.archive.day(target)
        if not live_only:
            await self.capture_all(local, now, zone, target, tomorrow, config, day)
        await evaluate(self,data,local,live_only)
        data["mode"] = "armed" if self.control.armed else "simulation"
        data["control_message"] = self.control.message
        changes = day.setdefault("changes", [])
        previous = {e["module"]: e for e in self.latest.get("events", [])}
        for e in data["events"]:
            old = previous.get(e["module"], {})
            if any(old.get(k) != e.get(k) for k in ("decision", "status", "action")):
                changes.append(e)
        if live_only:
            self.async_set_updated_data(data)
            return
        if not day["samples"]:
            yesterday = (local.date() - timedelta(days=1)).isoformat()
            rows = self.archive.days.get(yesterday, {}).get("samples", [])
            if rows:
                day["ev_previous"] = rows[-1]
        data["meter_source"] = config.get("ev_energy")
        track(day,data)
        day["samples"].append(data)
        if actual is not None and actual >= 0:
            day["actual_total"] = max(actual, day.get("actual_total", actual))
            if local.hour == 23 and local.minute >= 50:
                day["actual_complete"] = True
        await self.archive.save(local)
        self.async_set_updated_data(data)

    async def capture_all(self,local,now,zone,target,tomorrow,config,day):
        hour_meter = self.state("actual_hourly")
        if hour_meter:
            attrs = hour_meter.attributes
            for start, value in hourly(attrs.get("heures"), zone).items():
                date = timestamp(start, zone).astimezone(zone).date().isoformat()
                self.archive.day(date)["actual"][start] = value
            reset = timestamp(attrs.get("last_reset"), zone)
            value = finite(attrs.get("last_period"))
            scale = ENERGY.get(attrs.get("unit_of_measurement"))
            if reset and value is not None and value >= 0 and scale is not None:
                start = reset.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
                date = start.astimezone(zone).date().isoformat()
                self.archive.day(date)["actual"][start.isoformat()] = value * scale
        solcast_cache = []
        if config["solcast_cache"] and (config.get("solcast") or config.get("solcast_tomorrow")):
            solcast_cache = await cached_forecast(self.hass, local)
        for model in MODELS:
            cache = solcast_cache if model == "solcast" else None
            today_state, tomorrow_state = self.state(model), self.state(model + "_tomorrow")
            self.capture(today_state, model, target, "latest", now, zone, cache)
            self.capture(tomorrow_state, model, tomorrow, "latest", now, zone, cache)
            if local.hour == 6 and local.minute >= 5 and f"{model}/morning" not in day["forecasts"]:
                self.capture(today_state, model, target, "morning", now, zone, cache)
            if local.hour >= 22:
                self.capture(tomorrow_state, model, tomorrow, "previous", now, zone, cache)
        if config["legacy_import"]:
            self.legacy(now, zone)

    async def stop(self):
        self.closed = True
        if self.control.armed:
            await self.control.stop("Arrêt de l’intégration")
        for cancel in (self.unsubscribe, self.pending):
            if cancel:
                cancel()
        if self.cancel:
            self.cancel()
            self.cancel = None
        async with self.lock:
            pass
