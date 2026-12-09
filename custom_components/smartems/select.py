"""Select simulation strategy without writing hardware settings."""
from homeassistant.components.select import SelectEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .access import require_admin_context
from .const import DOMAIN


class Strategy(CoordinatorEntity, SelectEntity):
    _attr_has_entity_name = True
    _attr_name = "Simulation strategy"
    _attr_options = ["self_consumption", "peak_reserve"]

    def __init__(self, monitor, entry):
        super().__init__(monitor)
        self.entry = entry
        self._attr_unique_id = entry.entry_id + "_strategy"
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": "HA SmartEMS"}

    @property
    def current_option(self):
        return self.coordinator.config.get("strategy", "peak_reserve")

    async def async_select_option(self, option):
        await require_admin_context(self.hass, self._context)
        self.hass.config_entries.async_update_entry(self.entry, data=self.entry.data | {"strategy": option})


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Strategy(hass.data[DOMAIN][entry.entry_id], entry)])
