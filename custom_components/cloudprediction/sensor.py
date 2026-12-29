"""Read-only irradiance sensor; never report stale or invented zero values."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import ATTR_ATTRIBUTION, UnitOfIrradiance
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import BASE_URL, CONF_LOCATION_ID, CONF_LOCATION_NAME, CONF_MUNICIPALITY, DOMAIN
from .roof_beta import CONF_ROOF_ID, RoofSensor
from .roof_site import CONF_ROOF_SITE, RoofSiteSensor, SUBENTRY_ROOF
from .coordinator import CloudPredictionConfigEntry, CloudPredictionCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CloudPredictionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add one forecast sensor per configured town."""
    if entry.data.get(CONF_ROOF_SITE):
        async_add_entities([RoofSiteSensor(entry.runtime_data, entry, k) for k in ('status', 'power', 'energy')])
        for roof in entry.get_subentries_of_type(SUBENTRY_ROOF):
            async_add_entities([RoofSiteSensor(entry.runtime_data, entry, k, roof) for k in ('status','power','energy')], config_subentry_id=roof.subentry_id)
        return
    if CONF_ROOF_ID in entry.data:
        async_add_entities([RoofSensor(entry.runtime_data,entry,k) for k in ("status","power","energy")])
        return
    async_add_entities([IrradianceSensor(entry.runtime_data, entry)])


class IrradianceSensor(CoordinatorEntity[CloudPredictionCoordinator], SensorEntity):
    """Mean predicted global horizontal irradiance, not PV generation."""

    _attr_has_entity_name = True
    _attr_translation_key = "irradiance"
    _attr_device_class = SensorDeviceClass.IRRADIANCE
    _attr_native_unit_of_measurement = UnitOfIrradiance.WATTS_PER_SQUARE_METER
    _attr_icon = "mdi:sun-clock"

    def __init__(self, coordinator: CloudPredictionCoordinator, entry: CloudPredictionConfigEntry) -> None:
        super().__init__(coordinator)
        location_id = entry.data[CONF_LOCATION_ID]
        self._attr_unique_id = f"{location_id}_irradiance"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, location_id)},
            name=f"CloudPrediction {entry.data[CONF_LOCATION_NAME]} ({entry.data[CONF_MUNICIPALITY]})",
            manufacturer="Hekert.NET",
            model="CloudPrediction",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=BASE_URL,
        )

    async def async_added_to_hass(self) -> None:
        """Switch cached forecast quarters and expire stale issues without extra requests."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_utc_time_change(
                self.hass, self._async_quarter_changed, minute=[0, 15, 30, 45], second=0
            )
        )

    @callback
    def _async_quarter_changed(self, now: datetime) -> None:
        self.async_write_ha_state()

    @property
    def available(self) -> bool:
        """Require a successful update and a still-current validated issue."""
        return (super().available and self.coordinator.data is not None
                and self.coordinator.data.is_fresh(dt_util.utcnow()))

    @property
    def native_value(self) -> float | None:
        """Current quarter prediction in W/m², unavailable rather than stale."""
        if not self.available:
            return None
        current = self.coordinator.data.current(dt_util.utcnow())
        return current.irradiance_w_m2 if current is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """One compact grid-point forecast issue, without a changing fetch clock."""
        if not self.available:
            return {}
        issue = self.coordinator.data
        return {
            ATTR_ATTRIBUTION: issue.attribution,
            "source": issue.source,
            "source_url": issue.source_url,
            "issued_at": issue.issued_at.isoformat(),
            "available_at": issue.available_at.isoformat(),
            "location_id": issue.location.id,
            "location": issue.location.name,
            "municipality": issue.location.municipality,
            "forecast": [row.as_dict() for row in issue.forecast],
        }
