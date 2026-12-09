"""Read-only periodic forecast and energy snapshots."""
from datetime import timedelta
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.util import dt as dt_util
from .archive import Archive
from .engine import finite, tariff, recommendation, house_load

class Monitor:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.archive = Archive(hass, entry.entry_id)
        self.latest = {}
        self.cancel = None
    def value(self, key):
        state = self.hass.states.get(self.entry.data.get(key) or "")
        return finite(state.state) if state else None
    def forecast(self, key):
        state = self.hass.states.get(self.entry.data.get(key) or "")
        if not state:
            return None
        return {"value": finite(state.state), "attributes": {
            k: v for k,v in state.attributes.items()
            if k in ("previsions_30min_kw", "previsions_horaires_wh", "detailedForecast", "detailedHourly", "date_prevision")
        }}
    async def start(self):
        await self.archive.load()
        self.cancel = async_track_time_interval(self.hass, self.tick, timedelta(minutes=30))
        await self.tick()
    async def tick(self, now=None):
        d = self.entry.data
        local = dt_util.now()
        soc = self.value("battery_soc")
        solcast = self.forecast("solcast")
        meteo = self.forecast("open_meteo")
        remaining = self.value("forecast_remaining")
        ac1, ac2, grid = (self.value(k) for k in ("ac_1","ac_2","grid_power"))
        self.latest = {"time": dt_util.utcnow().isoformat(), "soc": soc,
            "pv1_dc": self.value("pv_1"), "pv2_dc": self.value("pv_2"),
            "battery": self.value("battery_power"), "grid": grid,
            "house": house_load(ac1, ac2, grid) if None not in (ac1,ac2,grid) else None,
            "solcast": solcast, "open_meteo": meteo,
            "tariff": tariff(local.hour, d["peak"], d["offpeak"]) if "peak" in d and "offpeak" in d else None,
            "decision": recommendation(soc, remaining, d["capacity"], local.hour) if "capacity" in d else "insufficient_data"}
        await self.archive.append(self.latest)
    def stop(self):
        if self.cancel:
            self.cancel()
