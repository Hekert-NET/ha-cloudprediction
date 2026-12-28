"""Poll CloudPrediction once per 15 minutes using a shared HA session."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CloudPredictionClient, CloudPredictionError, Forecast
from .const import CONF_LOCATION_ID, DOMAIN, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

type CloudPredictionConfigEntry = ConfigEntry[CloudPredictionCoordinator]


class CloudPredictionCoordinator(DataUpdateCoordinator[Forecast]):
    """Fetch one data issue for all entities in this entry."""

    def __init__(self, hass: HomeAssistant, entry: CloudPredictionConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=UPDATE_INTERVAL,
            always_update=False,
        )
        self.client = CloudPredictionClient(async_get_clientsession(hass))
        self.location_id = entry.data[CONF_LOCATION_ID]

    async def _async_update_data(self) -> Forecast:
        try:
            return await self.client.forecast(self.location_id)
        except CloudPredictionError as err:
            raise UpdateFailed(str(err)) from err
