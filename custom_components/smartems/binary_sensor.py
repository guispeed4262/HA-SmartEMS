"""Battery decision input status."""
from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class InputsReady(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Simulation inputs ready"

    def __init__(self, monitor, entry):
        super().__init__(monitor)
        self._attr_unique_id = entry.entry_id + "_simulation_inputs"
        self._attr_device_info = {"identifiers": {(DOMAIN, entry.entry_id)}, "name": "HA SmartEMS"}

    @property
    def is_on(self):
        return self.coordinator.latest.get("decision") not in (None, "insufficient_data")


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([InputsReady(hass.data[DOMAIN][entry.entry_id], entry)])
