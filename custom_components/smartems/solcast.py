"""Read Solcast's cached forecasts through its Home Assistant service."""
import logging
from datetime import datetime, time, timedelta

from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


async def cached_forecast(hass, local):
    start = datetime.combine(local.date(), time.min, tzinfo=local.tzinfo)
    if not hass.services.has_service("solcast_solar", "query_forecast_data"):
        return []
    rows = []
    for offset in range(2):
        day_start = start + timedelta(days=offset)
        day_end = day_start + timedelta(days=1)
        try:
            response = await hass.services.async_call(
                "solcast_solar", "query_forecast_data",
                {"start_date_time": day_start.isoformat(), "end_date_time": day_end.isoformat()},
                blocking=True, return_response=True,
            )
        except (HomeAssistantError, ValueError):
            _LOGGER.debug("Could not read the Solcast cache for %s", day_start.date(), exc_info=True)
            continue
        data = response.get("data") if isinstance(response, dict) else None
        if isinstance(data, (tuple, list)):
            rows.extend(data)
    return rows
