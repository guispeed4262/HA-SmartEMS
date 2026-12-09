"""Capture monitoring and forecast data on demand."""
from homeassistant.components.button import ButtonEntity

from .access import require_admin_context
from .const import DOMAIN


class Capture(ButtonEntity):
    _attr_has_entity_name = True
    _attr_name = "Capture snapshot"

    def __init__(self, monitor, entry):
        self.monitor = monitor
        self._attr_unique_id = entry.entry_id + "_capture"
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": "HA SmartEMS"}

    async def async_press(self):
        await require_admin_context(self.hass, self._context)
        await self.monitor.tick()


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Capture(hass.data[DOMAIN][entry.entry_id], entry)])
