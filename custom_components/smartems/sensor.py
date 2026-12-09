"""Live local energy sensors."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.core import callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from .engine import POWER, quantity
from .const import DOMAIN

class Power(SensorEntity):
    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = "W"
    def __init__(self,hass,entry,key,name,ids,fn):
        self.hass=hass
        self._attr_unique_id=entry.entry_id+"_"+key
        self._attr_name=name
        self._attr_device_info={"identifiers":{(DOMAIN,entry.entry_id)},"name":"HA SmartEMS"}
        self.ids=ids
        self.fn=fn
    @callback
    def refresh(self,*args):
        values=[]
        for eid in self.ids:
            s=self.hass.states.get(eid)
            values.append(quantity(s, POWER))
        self._attr_available=all(v is not None for v in values)
        self._attr_native_value=round(self.fn(*values),1) if self._attr_available else None
        self.async_write_ha_state()
    async def async_added_to_hass(self):
        self.async_on_remove(async_track_state_change_event(self.hass,self.ids,self.refresh))
        self.refresh()

class Snapshot(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name=True
    def __init__(self,entry,monitor):
        super().__init__(monitor)
        self.monitor=monitor
        self._attr_name="EMS recommendation"
        self._attr_unique_id=entry.entry_id+"_decision"
        self._attr_device_info={"identifiers":{(DOMAIN,entry.entry_id)},"name":"HA SmartEMS"}
    @property
    def native_value(self):
        return self.monitor.latest.get("decision","insufficient_data")
    @property
    def extra_state_attributes(self):
        return {k:v for k,v in self.monitor.latest.items() if k not in ("solcast","open_meteo")}

async def async_setup_entry(hass,entry,async_add_entities):
    d=entry.data
    pv=[d[k] for k in ("pv_1","pv_2") if d.get(k)]
    b, g = d.get("battery_power"), d.get("grid_power")
    specs = [("pv_dc", "Solar DC input", pv, lambda *v: sum(v))]
    for key, label in (("pv_1", "Inverter 1 PV DC"), ("pv_2", "Inverter 2 PV DC"),
                       ("ac_1", "Inverter 1 AC"), ("ac_2", "Inverter 2 AC")):
        if d.get(key):
            specs.append((key, label, [d[key]], lambda value: value))
    if b:
        specs.extend([
            ("battery_charge", "Battery charge", [b], lambda value: max(0, value)),
            ("battery_discharge", "Battery discharge", [b], lambda value: max(0, -value)),
        ])
    if g:
        specs.extend([
            ("grid_import", "Grid import", [g], lambda value: max(0, -value)),
            ("grid_export", "Grid export", [g], lambda value: max(0, value)),
        ])
    if g and d.get("ac_1") and (not d.get("pv_2") or d.get("ac_2")):
        ids = [d[k] for k in ("ac_1", "ac_2") if d.get(k)] + [g]
        specs.append(("house", "House AC load", ids, lambda *v: max(0, sum(v[:-1]) - v[-1])))
    monitor = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([Power(hass, entry, *spec) for spec in specs] + [Snapshot(entry, monitor)])
