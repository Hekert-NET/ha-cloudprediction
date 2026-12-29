"""CloudPrediction solar irradiance forecast integration."""

from pathlib import Path

from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType

from .roof_beta import CONF_ROOF_ID, RoofCoordinator
from .roof_site import CONF_ROOF_SITE, RoofSiteCoordinator
from .coordinator import CloudPredictionConfigEntry, CloudPredictionCoordinator

PLATFORMS = [Platform.SENSOR]
CARD_URL = "/cloudprediction/solar-irradiance-forecast-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the optional Lovelace module once, without changing dashboards."""
    await hass.http.async_register_static_paths([
        StaticPathConfig(
            CARD_URL,
            str(Path(__file__).parent / "www" / "solar-irradiance-forecast-card.js"),
            cache_headers=False,
        )
    ])
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CloudPredictionConfigEntry) -> bool:
    """Set up a selected town via a config entry, retry if data is unavailable."""
    if entry.data.get(CONF_ROOF_SITE):
        coordinator = RoofSiteCoordinator(hass, entry)
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(_async_reload_site))
        return True
    coordinator = RoofCoordinator(hass, entry) if CONF_ROOF_ID in entry.data else CloudPredictionCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CloudPredictionConfigEntry) -> bool:
    """Unload the read-only sensor and stop coordinator polling."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload_site(hass, entry):
    hass.config_entries.async_schedule_reload(entry.entry_id)
