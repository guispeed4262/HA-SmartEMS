"""Read Solcast's cached forecasts through its Home Assistant service."""
import logging
from datetime import datetime, time, timedelta

from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


async def cached_forecast(hass, local):
    start = datetime.combine(local.date(), time.min, tzinfo=local.tzinfo)
    end = start + timedelta(days=2)
    if not hass.services.has_service("solcast_solar", "query_forecast_data"):
        return []
    try:
        response = await hass.services.async_call(
            "solcast_solar", "query_forecast_data",
            {"start_date_time": start.isoformat(), "end_date_time": end.isoformat()},
            blocking=True, return_response=True,
        )
    except (HomeAssistantError, ValueError):
        _LOGGER.debug("Could not read the Solcast cache", exc_info=True)
        return []
    if not isinstance(response, dict) or not isinstance(response.get("data"), list):
        return []
    return response["data"]
