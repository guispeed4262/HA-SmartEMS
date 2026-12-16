"""Configure existing source entities and the local tariff contract."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from .const import DOMAIN
from .sources import BATTERY
from .modes import MODULES


SOURCES = (
    "pv_1", "pv_2", "ac_1", "ac_2", "battery_power", "grid_power", "p1_power", "battery_soc",
    "solcast", "solcast_tomorrow", "open_meteo", "open_meteo_tomorrow",
    "forecast_remaining", "meteo_remaining", "actual_today", "actual_hourly",
    "ev_power", "ev_energy", "ev_session",
)
BOUNDS = {'efficiency_pct': (1, 100), 'charge_kw': (0, 100), 'inverter_kw': (0.1, 100), 'base_kw': (0, 100), 'rated_cycles': (1, 100000), 'investment': (0, 1000000), 'watts_amp': (1, 1000), 'min_amp': (1, 80), 'goal_kwh': (0, 300), 'departure_hour': (0, 23), 'stale_s': (10, 3600), 'battery_first': (0, 1), 'solar_only': (0, 1), 'grid_opt_in': (0, 1)}
DEFAULTS = {
    "allow_pilot": False,
    "efficiency_pct": 90,
    "charge_kw": 3.5,
    "inverter_kw": 4.6,
    "base_kw": 0.6,
    "rated_cycles": 6000,
    "investment": 0,
    "watts_amp": 230,
    "min_amp": 6,
    "goal_kwh": 0,
    "departure_hour": 7,
    "stale_s": 180,
    "battery_first": True,
    "solar_only": True,
    "grid_opt_in": False,

    "strategy_delay_s": 120.0, "ev_limit_w": 3700.0,
    "ev_reimbursement": 0.0, "capacity": 7.0, "peak": 0.0, "offpeak": 0.0, "injection": 0.0,
    "minimum_soc": 10.0, "max_discharge_kw": 3.5, "peak_hours": "7-11,17-22", "weekdays_only": True,
    "legacy_import": False, "solcast_cache": False,
}


def parse_hours(text):
    hours = set()
    for part in filter(None, text.strip().split(",")):
        start, end = map(int, part.split("-"))
        if not 0 <= start < end <= 24:
            raise ValueError("Invalid hours")
        hours.update(range(start, end))
    return hours


def schema(base, viewers=None):
    sensor = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
    fields = {}
    for key in SOURCES:
        marker = vol.Required if key == "pv_1" else vol.Optional
        fields[marker(key, description={"suggested_value": base[key]} if base.get(key) else None)] = sensor
    fields[vol.Optional("ev_connected", description={"suggested_value": base["ev_connected"]} if base.get("ev_connected") else None)] = selector.EntitySelector(selector.EntitySelectorConfig(domain=["binary_sensor", "sensor"]))
    for module in MODULES:
        key = module+"_mode_setting"
        fields[vol.Required(key,default=base.get(key,"simulation"))] = selector.SelectSelector(
            selector.SelectSelectorConfig(options=[
                {"value":"disabled","label":"Désactivé"},
                {"value":"simulation","label":"Simulation"},
                {"value":"real","label":"Réel · armement requis"},
            ],mode=selector.SelectSelectorMode.DROPDOWN))
    for key, domain in (("ev_switch","switch"),("ev_current_limit","number"),("link_ok","binary_sensor"),("feedback",["sensor","input_text"])):
        fields[vol.Optional(key,description={"suggested_value":base[key]} if base.get(key) else None)] = selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))
    for key in BATTERY:
        domain = "switch" if key=="grid_enabled" else "number"
        fields[vol.Optional(key,description={"suggested_value":base[key]} if base.get(key) else None)] = selector.EntitySelector(selector.EntitySelectorConfig(domain=[domain,"sensor"]))
    for key, default in DEFAULTS.items():
        if isinstance(default, bool):
            validator = bool
        elif isinstance(default, str):
            validator = str
        else:
            minimum = 0.1 if key == "capacity" else 0
            maximum = 100 if key == "minimum_soc" else 1_000_000
            minimum,maximum = BOUNDS.get(key,(minimum,maximum))
            validator = vol.All(vol.Coerce(int if key in ("departure_hour","min_amp") else float), vol.Range(min=minimum, max=maximum))
        fields[vol.Required(key, default=base.get(key, default))] = validator
    if viewers is not None:
        allowed = {option["value"] for option in viewers}
        default = base.get("viewer_user_id", "admin_only")
        fields[vol.Required("viewer_user_id", default=default if default in allowed else "admin_only")] = (
            selector.SelectSelector(selector.SelectSelectorConfig(
                options=viewers, mode=selector.SelectSelectorMode.DROPDOWN,
            ))
        )
    return vol.Schema(fields)


def errors_for(values):
    try:
        parse_hours(values["peak_hours"])
    except ValueError:
        return {"peak_hours": "invalid_hours"}
    if values.get("pv_2") and values["pv_2"] == values["pv_1"]:
        return {"pv_2": "duplicate_source"}
    if values.get("ac_2") and values["ac_2"] == values.get("ac_1"):
        return {"ac_2": "duplicate_source"}
    return {}


class SmartEMSConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    def async_get_options_flow(config_entry):
        return SmartEMSOptions()

    async def async_step_user(self, user_input=None):
        errors = errors_for(user_input) if user_input is not None else {}
        if user_input is not None and not errors:
            await self.async_set_unique_id("smartems_home")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="HA SmartEMS", data=user_input)
        return self.async_show_form(step_id="user", data_schema=schema(user_input or {}), errors=errors)


class SmartEMSOptions(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        users = await self.hass.auth.async_get_users()
        viewers = [{"value": "admin_only", "label": "Administrateurs uniquement"}]
        viewers.extend({"value": user.id, "label": user.name or user.id}
                       for user in users if user.is_active and not user.system_generated and not user.is_admin)
        errors = errors_for(user_input) if user_input is not None else {}
        if user_input is not None and user_input.get("viewer_user_id", "admin_only") not in {v["value"] for v in viewers}:
            errors["viewer_user_id"] = "invalid_viewer"
        if user_input is not None and not errors:
            data = dict(user_input)
            if data.get("viewer_user_id") == "admin_only":
                data.pop("viewer_user_id")
            if "strategy" in self.config_entry.data:
                data["strategy"] = self.config_entry.data["strategy"]
            self.hass.config_entries.async_update_entry(self.config_entry, data=data)
            return self.async_create_entry(title="", data={})
        return self.async_show_form(
            step_id="init", data_schema=schema(user_input or self.config_entry.data, viewers), errors=errors,
        )
