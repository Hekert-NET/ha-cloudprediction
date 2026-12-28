"""CloudPrediction solar irradiance forecast integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import CloudPredictionConfigEntry, CloudPredictionCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: CloudPredictionConfigEntry) -> bool:
    """Set up a selected town via a config entry, retry if data is unavailable."""
    coordinator = CloudPredictionCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CloudPredictionConfigEntry) -> bool:
    """Unload the read-only sensor and stop coordinator polling."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
