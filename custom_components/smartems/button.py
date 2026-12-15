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


class Pilot(Capture):
    def __init__(self, monitor, entry, arm):
        super().__init__(monitor,entry)
        self.arm = arm
        self._attr_unique_id = entry.entry_id + ("_arm" if arm else "_emergency_stop")
        self._attr_name = "Armer le pilotage réel" if arm else "Arrêt et retour natif"

    async def async_press(self):
        await require_admin_context(self.hass,self._context)
        if self.arm:
            if not self._context or not self._context.user_id:
                raise ValueError("Armement manuel uniquement")
            await self.monitor.control.arm()
        else:
            if self.monitor.control.armed or self.monitor.control.dirty and self.monitor.config.get("allow_pilot"):
                await self.monitor.control.stop()
        await self.monitor.tick()


async def async_setup_entry(hass, entry, async_add_entities):
    monitor = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([Capture(monitor,entry),Pilot(monitor,entry,True),Pilot(monitor,entry,False)])
