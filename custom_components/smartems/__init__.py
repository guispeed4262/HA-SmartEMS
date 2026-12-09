"""Local read-only EMS."""
from .const import DOMAIN
from .monitor import Monitor
PLATFORMS = ["sensor"]
async def async_setup_entry(hass, entry):
    monitor = Monitor(hass, entry)
    hass.data.setdefault(DOMAIN,{})[entry.entry_id] = monitor
    try:
        await monitor.start()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        monitor.stop()
        hass.data[DOMAIN].pop(entry.entry_id,None)
        raise
    return True
async def async_unload_entry(hass,entry):
    if await hass.config_entries.async_unload_platforms(entry,PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id).stop()
        return True
    return False
