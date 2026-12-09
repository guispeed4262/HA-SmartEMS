"""Local configuration."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from .const import DOMAIN

class SmartEMSConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1
    async def async_step_user(self, user_input=None):
        if user_input is not None:
            await self.async_set_unique_id("smartems_home")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="HA SmartEMS", data=user_input)
        sensor = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
        schema = {vol.Required(k): sensor for k in ("pv_1","battery_power","grid_power","battery_soc")}
        schema.update({vol.Optional(k): sensor for k in ("pv_2","ac_1","ac_2","solcast","open_meteo","forecast_remaining")})
        schema.update({vol.Required("capacity"): vol.All(vol.Coerce(float),vol.Range(min=0.1)),vol.Required("peak"):vol.All(vol.Coerce(float),vol.Range(min=0)),vol.Required("offpeak"):vol.All(vol.Coerce(float),vol.Range(min=0)),vol.Required("injection"):vol.Coerce(float)})
        return self.async_show_form(step_id="user",data_schema=vol.Schema(schema))
