"""HA SmartEMS integration."""
from datetime import date
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.util import dt as dt_util

from .access import can_view
from .const import DOMAIN
from .consumption import consumption_history
from .monitor import Monitor
from .ledger import report
from .modes import modes
from .sources import BATTERY, EV

PLATFORMS = ["sensor", "binary_sensor", "select", "button"]
STATIC = "/smartems-static"


async def async_setup(hass, config):
    directory = Path(__file__).parent / "frontend"
    await hass.http.async_register_static_paths([StaticPathConfig(STATIC, str(directory), False)])
    websocket_api.async_register_command(hass, history)
    return True


@websocket_api.websocket_command({
    vol.Required("type"): "smartems/history",
    vol.Required("date"): str,
    vol.Required("reference"): vol.In(("latest", "morning", "previous")),
})
@callback
def history(hass, connection, msg):
    monitor = next(iter(hass.data.get(DOMAIN, {}).values()), None)
    if not can_view(connection.user, monitor.config if monitor else {}):
        connection.send_error(msg["id"], "unauthorized", "SmartEMS access is restricted")
        return
    if monitor is None:
        connection.send_error(msg["id"], "not_loaded", "SmartEMS is loading")
        return
    try:
        target = date.fromisoformat(msg["date"]).isoformat()
    except ValueError:
        connection.send_error(msg["id"], "invalid_date", "Use YYYY-MM-DD")
        return
    result = monitor.archive.query(target, msg["reference"])
    now = dt_util.now()
    period_end = monitor.tariff_period_end(now)
    connection.send_result(msg["id"], {
        "projection": monitor.projection,
        "ledger": report(monitor.archive.days, target, monitor.config),
        "control": {"modes":modes(monitor.config),"armed":monitor.control.armed,"dirty":monitor.control.dirty,"message":monitor.control.message},
        **result, "today": now.date().isoformat(),
        "tariff_period": "peak" if monitor.is_peak_at(now) else "offpeak",
        "tariff_period_end": period_end.isoformat() if period_end else None,
        "zone": str(dt_util.DEFAULT_TIME_ZONE), "live": monitor.latest,
        "consumption": consumption_history(monitor.archive.days, dt_util.now().date()),
        "sim_limits": {k:monitor.config[k] for k in ("minimum_soc","charge_kw","max_discharge_kw")},
        "detected": list(monitor.detected),
        "battery_capacity": monitor.config.get("capacity"),
        "sources": {key: monitor.config[key] for key in (
            *BATTERY, *EV,
            "pv_1", "pv_2", "ac_1", "ac_2", "grid_power", "p1_power", "actual_today", "battery_power", "battery_soc",
        ) if monitor.config.get(key)},
    })


async def async_setup_entry(hass, entry):
    monitor = Monitor(hass, entry)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = monitor
    try:
        await monitor.start()
    except OSError as err:
        await monitor.stop()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise ConfigEntryNotReady("Cannot open SmartEMS history") from err
    except Exception:
        await monitor.stop()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    try:
        await panel_custom.async_register_panel(
            hass, frontend_url_path=DOMAIN, webcomponent_name="smartems-panel",
            sidebar_title="SmartEMS", sidebar_icon="mdi:solar-power",
            module_url=f"{STATIC}/smartems-panel.js?v=8.1.0",
            require_admin=not bool(entry.data.get("viewer_user_id")),
        )
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except Exception:
        frontend.async_remove_panel(hass, DOMAIN)
        await monitor.stop()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        raise
    entry.async_on_unload(entry.add_update_listener(reload_entry))
    return True


async def reload_entry(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    frontend.async_remove_panel(hass, DOMAIN)
    await hass.data[DOMAIN].pop(entry.entry_id).stop()
    return True
