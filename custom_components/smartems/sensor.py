"""Read-only energy flow sensors for SmartEMS."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfPower
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.core import callback
from homeassistant.helpers.restore_state import RestoreEntity
from .const import DOMAIN, CONF_PV_1, CONF_PV_2, CONF_BATTERY_POWER, CONF_GRID_POWER, CONF_SOC

class SmartEMSPowerSensor(SensorEntity):
    """Calculate a solar estimate from PV DC inputs only.

    Note: PV input is DC power, NOT exact PV AC yield. AC energy and historical
    production must be validated separately before migration of V6.1 metrics.
    """

    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, hass, entry, name, key, source_ids, compute):
        self.hass = hass
        self._entry = entry
        self._attr_name = name
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._source_ids = source_ids
        self._compute = compute
        self._attr_native_value = None

    @property
    def device_info(self):
        return {"identifiers": {(DOMAIN, self._entry.entry_id)}, "name": "HA SmartEMS", "manufacturer": "Community"}

    def _value(self, entity_id):
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        try:
            return float(state.state)
        except (ValueError, TypeError):
            return None

    @callback
    def _refresh(self, *_):
        values = [self._value(eid) for eid in self._source_ids]
        if any(value is None for value in values):
            self._attr_native_value = None
        else:
            self._attr_native_value = round(self._compute(*values), 1)
        self.async_write_ha_state()

    async def async_added_to_hass(self):
        self.async_on_remove(async_track_state_change_event(self.hass, self._source_ids, self._refresh))
        self._refresh()

async def async_setup_entry(hass, entry, async_add_entities):
    data = entry.data
    pv1, pv2 = data[CONF_PV_1], data[CONF_PV_2]
    batt, grid = data[CONF_BATTERY_POWER], data[CONF_GRID_POWER]
    # Battery: negative = discharge; meter: negative = grid import.
    # Grid-side load = total inverter AC output - meter net power.
    async_add_entities([
        SmartEMSPowerSensor(hass, entry, "Solar DC input", "pv_dc", [pv1, pv2], lambda a, b: a + b),
        SmartEMSPowerSensor(hass, entry, "Battery discharge power", "battery_discharge", [batt], lambda a: max(0, -a)),
        SmartEMSPowerSensor(hass, entry, "Battery charge power", "battery_charge", [batt], lambda a: max(0, a)),
        SmartEMSPowerSensor(hass, entry, "Grid import power", "grid_import", [grid], lambda a: max(0, -a)),
        SmartEMSPowerSensor(hass, entry, "Grid export power", "grid_export", [grid], lambda a: max(0, a)),
    ])
