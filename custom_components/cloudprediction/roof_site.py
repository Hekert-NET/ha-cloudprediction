"""Local named sites with independently paired roof planes."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import logging

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfPower, UnitOfEnergy
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import _utc
from .const import DOMAIN
from .roof_beta import CONF_ROOF_ID, CONF_ROOF_TOKEN, CONF_ROOF_NAME, EDITOR_URL, fetch_roof

CONF_ROOF_SITE = "roof_site"
SUBENTRY_ROOF = "roof"
MAX_ROOFS = 10
_LOGGER = logging.getLogger(__name__)


def current_row(data, now):
    if not data or data.get("status") != "ready" or not data.get("forecast"):
        return None
    if now - _utc(data["issued_at"]) >= timedelta(hours=1) or _utc(data["available_at"]) > now + timedelta(minutes=2):
        return None
    return next((r for r in data["forecast"] if _utc(r["start"]) <= now < _utc(r["end"])), None)


def aggregate_roofs(data, roof_ids, now):
    """Only total matching complete, fresh forecast issues; never a partial sum."""
    planes = [data.get(i) for i in roof_ids]
    if not planes or any(current_row(p, now) is None for p in planes):
        return None
    first = planes[0]
    starts = [(_utc(row["start"]), _utc(row["end"])) for row in first["forecast"]]
    if any([(_utc(row["start"]), _utc(row["end"])) for row in plane["forecast"]] != starts for plane in planes):
        return None
    rows = [{"start": row["start"], "end": row["end"],
             "power_w": round(sum(p["forecast"][i]["power_w"] for p in planes), 3),
             "energy_kwh": round(sum(p["forecast"][i]["energy_kwh"] for p in planes), 6)}
            for i, row in enumerate(first["forecast"])]
    return {"status": "ready", "forecast": rows, "issued_at": first["issued_at"],
            "available_at": max((p["available_at"] for p in planes), key=_utc),
            "source": "site_total", "roof_count": len(planes)}


class RoofSiteCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name="roof site beta", config_entry=entry,
                         update_interval=timedelta(minutes=1), always_update=False)
        self.session = async_get_clientsession(hass)
        self.roofs = tuple(entry.get_subentries_of_type(SUBENTRY_ROOF))
        self.roof_ids = tuple(s.data[CONF_ROOF_ID] for s in self.roofs)

    async def _async_update_data(self):
        async def fetch(roof):
            try:
                return await fetch_roof(self.session, roof.data[CONF_ROOF_ID], roof.data[CONF_ROOF_TOKEN])
            except UpdateFailed:
                return None
        values = await asyncio.gather(*(fetch(roof) for roof in self.roofs))
        # One unavailable roof does not suppress the other roof's sensors.
        ready = bool(values) and all(v and v.get("status") == "ready" and v.get("forecast") for v in values)
        self.update_interval = timedelta(minutes=15 if ready else 1)
        return dict(zip(self.roof_ids, values, strict=True))


class RoofSiteSensor(CoordinatorEntity[RoofSiteCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, kind, roof=None):
        super().__init__(coordinator)
        self.kind = kind
        self.roof_id = roof.data[CONF_ROOF_ID] if roof else None
        prefix = f"site_{entry.entry_id}"
        identifier = prefix if roof is None else f"{prefix}_roof_{self.roof_id}"
        self._attr_unique_id = f"{identifier}_{kind}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identifier)}, name=entry.title if roof is None else roof.title,
            manufacturer="Hekert.NET", model="Solar Irradiance Forecast · Roof site beta" if roof is None else "Solar Irradiance Forecast · Roof beta",
            entry_type=DeviceEntryType.SERVICE, configuration_url=EDITOR_URL,
            **({"via_device": (DOMAIN, prefix)} if roof is not None else {}))
        self._attr_translation_key = f"roof_{kind}" if roof else f"site_{kind}"
        if kind == "status":
            self._attr_icon = "mdi:progress-clock"
        elif kind == "power":
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_native_unit_of_measurement = UnitOfPower.WATT
        else:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_utc_time_change(self.hass, self._quarter,
                                                        minute=[0, 15, 30, 45], second=0))

    @callback
    def _quarter(self, now: datetime):
        self.async_write_ha_state()

    def _data(self):
        data = self.coordinator.data or {}
        if self.roof_id is not None:
            return data.get(self.roof_id)
        return aggregate_roofs(data, self.coordinator.roof_ids, dt_util.utcnow())

    @property
    def available(self):
        if not super().available:
            return False
        return self.kind == "status" or current_row(self._data(), dt_util.utcnow()) is not None

    @property
    def native_value(self):
        data = self._data()
        if self.kind == "status":
            if self.roof_id is not None:
                if not data:
                    return "unavailable"
                return data["status"] if data.get("forecast") or data["status"] != "ready" else "waiting_for_forecast"
            if data:
                return "ready"
            states = [p.get("status") if p else "unavailable" for p in (self.coordinator.data or {}).values()]
            return "waiting_for_forecast" if states and all(s == "ready" for s in states) else "partial_or_unavailable"
        if not self.available or not data:
            return None
        if self.kind == "power":
            return current_row(data, dt_util.utcnow())["power_w"]
        return round(sum(r["energy_kwh"] for r in data["forecast"]), 3)

    @property
    def extra_state_attributes(self):
        data = self._data() or {}
        if self.kind == "status":
            return {"roof_id": self.roof_id} if self.roof_id is not None else {"roof_count": len(self.coordinator.roof_ids)}
        if self.kind == "power" and self.available:
            return {k: data[k] for k in ("forecast", "issued_at", "available_at", "source", "radiation_components", "profile_version", "roof_count") if k in data}
        return {}
