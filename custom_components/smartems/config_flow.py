"""Configuration flow for SmartEMS."""

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from .const import (
    DOMAIN, CONF_PV_1, CONF_PV_2, CONF_BATTERY_POWER, CONF_GRID_POWER,
    CONF_SOC, DEFAULT_PV_1, DEFAULT_PV_2, DEFAULT_BATTERY,
    DEFAULT_GRID, DEFAULT_SOC,
)

FIELDS = {
    CONF_PV_1: DEFAULT_PV_1,
    CONF_PV_2: DEFAULT_PV_2,
    CONF_BATTERY_POWER: DEFAULT_BATTERY,
    CONF_GRID_POWER: DEFAULT_GRID,
    CONF_SOC: DEFAULT_SOC,
}

class SmartEMSConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure local source entities; do not connect to Modbus."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Collect source entities for monitoring."""
        if user_input is not None:
            await self.async_set_unique_id("smartems_home")
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title="HA SmartEMS", data=user_input)
        schema = vol.Schema({
            vol.Required(key, default=default): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="sensor")
            ) for key, default in FIELDS.items()
        })
        return self.async_show_form(step_id="user", data_schema=schema)
