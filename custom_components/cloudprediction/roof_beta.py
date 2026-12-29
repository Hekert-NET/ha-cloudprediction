"""Private roof-beta, independent of stable town forecasts."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
import json
import logging
import math
from typing import Any

import aiohttp
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfPower, UnitOfEnergy
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_utc_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import _utc
from .const import BASE_URL, DOMAIN

CONF_ROOF_ID = "roof_id"
CONF_ROOF_TOKEN = "roof_beta_token"
CONF_ROOF_NAME = "roof_name"
EDITOR_URL = BASE_URL + "/beta/roofs"
_LOGGER = logging.getLogger(__name__)


def parse_roof(raw: Any, roof_id: int) -> dict:
    if not isinstance(raw, dict) or type(raw.get("roof_id")) is not int or raw["roof_id"] != roof_id or raw.get("status") not in {"pending", "processing", "ready", "failed"}:
        raise ValueError("Invalid roof response")
    if not isinstance(raw.get("name"), str) or not 1 <= len(raw["name"]) <= 80:
        raise ValueError("Invalid name")
    rows = raw.get("forecast")
    if rows is None:
        return raw
    if raw["status"] != "ready" or not isinstance(rows, list) or len(rows) != 96:
        raise ValueError("Incomplete forecast")
    issued = _utc(raw["issued_at"])
    available = _utc(raw["available_at"])
    if available < issued:
        raise ValueError("Invalid issue")
    for i, row in enumerate(rows):
        start, end = _utc(row["start"]), _utc(row["end"])
        if start != issued + timedelta(minutes=15*i) or end != start + timedelta(minutes=15):
            raise ValueError("Invalid quarter")
        for key in ("power_w", "energy_kwh"):
            val = row[key]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0:
                raise ValueError("Invalid forecast value")
    return raw


async def fetch_roof(session, roof_id: int, token: str) -> dict:
    try:
        async with asyncio.timeout(15):
            async with session.get(f"{BASE_URL}/api/beta/roofs/{roof_id}", headers={"Authorization":f"Bearer {token}"}, allow_redirects=False) as response:
                if response.status != 200:
                    raise ValueError(f"Roof beta HTTP {response.status}")
                body = bytearray()
                async for chunk in response.content.iter_chunked(8192):
                    body.extend(chunk)
                    if len(body) > 256*1024:
                        raise ValueError("Roof response exceeds bound")
                return parse_roof(json.loads(body), roof_id)
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as err:
        # Never log bearer tokens or response bodies.
        raise UpdateFailed("Roof beta unavailable or invalid response") from err


async def pair_request(session, token: str | None = None) -> dict:
    """Create a pairing or check a pairing with its own bearer token."""
    try:
        async with asyncio.timeout(15):
            args = {"allow_redirects":False}
            if token is not None:
                args["headers"] = {"Authorization":f"Bearer {token}"}
            method = session.post if token is None else session.get
            async with method(f"{BASE_URL}/api/beta/pair", **args) as response:
                if response.status != 200:
                    raise ValueError(f"Roof pairing HTTP {response.status}")
                body=bytearray()
                async for chunk in response.content.iter_chunked(4096):
                    body.extend(chunk)
                    if len(body)>16384:
                        raise ValueError("Invalid pairing reply")
                data=json.loads(body)
                if not isinstance(data,dict):
                    raise ValueError("Invalid pairing reply")
                if token is None:
                    from uuid import UUID
                    value=data["pair_code"]
                    if str(UUID(value))!=value:
                        raise ValueError("Invalid pairing code")
                elif data.get("status") not in ("pending","registered"):
                    raise ValueError("Invalid pairing status")
                elif data["status"]=="registered" and (type(data.get("roof_id")) is not int or data["roof_id"]<1):
                    raise ValueError("Invalid roof identifier")
                return data
    except (aiohttp.ClientError, TimeoutError, ValueError, KeyError, TypeError) as err:
        raise UpdateFailed("Roof pairing unavailable") from err


class RoofCoordinator(DataUpdateCoordinator[dict]):
    def __init__(self, hass, entry):
        super().__init__(hass, _LOGGER, name="roof beta", config_entry=entry, update_interval=timedelta(minutes=1), always_update=False)
        self.session = async_get_clientsession(hass)
        self.roof_id = entry.data[CONF_ROOF_ID]
        self.token = entry.data[CONF_ROOF_TOKEN]

    async def _async_update_data(self):
        data = await fetch_roof(self.session, self.roof_id, self.token)
        # While preparing, poll frequently. After readiness, quarter-hour cadence.
        self.update_interval = timedelta(minutes=15 if data["status"] == "ready" and data.get("forecast") else 1)
        return data


class RoofSensor(CoordinatorEntity[RoofCoordinator], SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, kind):
        super().__init__(coordinator)
        self.kind = kind
        self._attr_unique_id = f"roof_{entry.data[CONF_ROOF_ID]}_{kind}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"roof_{entry.data[CONF_ROOF_ID]}")}, name=entry.data[CONF_ROOF_NAME], manufacturer="Hekert.NET", model="Solar Irradiance Forecast · Roof beta", entry_type=DeviceEntryType.SERVICE, configuration_url=EDITOR_URL)
        if kind == "status":
            self._attr_name = "Roof status"
            self._attr_icon = "mdi:progress-clock"
        elif kind == "power":
            self._attr_name = "Predicted power"
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_native_unit_of_measurement = UnitOfPower.WATT
        else:
            self._attr_name = "Predicted energy next 24 hours"
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(async_track_utc_time_change(self.hass, self._quarter, minute=[0,15,30,45], second=0))

    @callback
    def _quarter(self, now: datetime):
        self.async_write_ha_state()

    def _current(self):
        data=self.coordinator.data or {}
        now=dt_util.utcnow()
        rows=data.get("forecast")
        if not rows or now-_utc(data["issued_at"])>=timedelta(hours=1) or _utc(data["available_at"])>now+timedelta(minutes=2):
            return None
        return next((r for r in rows if _utc(r["start"])<=now<_utc(r["end"])), None)

    @property
    def available(self):
        return super().available and self.coordinator.data is not None and (self.kind=="status" or self._current() is not None)

    @property
    def native_value(self):
        if not self.available:
            return None
        data=self.coordinator.data
        if self.kind=="status":
            return data["status"] if data.get("forecast") or data["status"]!="ready" else "waiting_for_forecast"
        if self.kind=="power":
            return self._current()["power_w"]
        return round(sum(r["energy_kwh"] for r in data["forecast"]),3)

    @property
    def extra_state_attributes(self):
        data=self.coordinator.data or {}
        if self.kind=="status":
            return {"roof_id":self.coordinator.roof_id,"message":"Initial processing may take longer" if data.get("status") in ("pending","processing") else None}
        if self.kind=="power" and self.available:
            return {k:data[k] for k in ("forecast","issued_at","available_at","source","radiation_components","profile_version") if k in data}
        return {}
