"""Small, read-only client for the CloudPrediction v1 API."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import math
import re
from typing import Any
from urllib.parse import urlparse

import aiohttp

from .const import BASE_URL, MAX_FORECAST_AGE

QUARTER = timedelta(minutes=15)
SUPPORTED_QUARTER_COUNTS = frozenset({16, 96})


class CloudPredictionError(Exception):
    """Network, temporary availability, or invalid data error."""


def _text(data: Any) -> str:
    if not isinstance(data, (str, int)) or isinstance(data, bool):
        raise ValueError("Invalid text")
    value = str(data).strip()
    if not value or len(value) > 1024:
        raise ValueError("Invalid text")
    return value


def _number(data: Any) -> float:
    if not isinstance(data, (float, int)) or isinstance(data, bool):
        raise ValueError("Invalid number")
    value = float(data)
    if not math.isfinite(value):
        raise ValueError("Non-finite number")
    return value


def _utc(data: Any) -> datetime:
    if not isinstance(data, str):
        raise ValueError("Invalid timestamp")
    parsed = datetime.fromisoformat(data.replace("Z", "+00:00"))
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("Expected UTC timestamp")
    return parsed.astimezone(UTC)


@dataclass(frozen=True)
class Country:
    """A country with locations actually available in the service catalogue."""

    code: str
    name: str
    locations: int

    @classmethod
    def parse(cls, raw: Any) -> Country:
        code = _text(raw["code"])
        count = raw["locations"]
        if not re.fullmatch(r"[A-Z]{2}", code) or type(count) is not int or count < 1:
            raise ValueError("Invalid country")
        return cls(code, _text(raw["name"]), count)


@dataclass(frozen=True)
class Location:
    """A public town identifier, not a home address."""

    id: str
    name: str
    municipality: str
    latitude: float
    longitude: float

    @property
    def label(self) -> str:
        """Always disambiguate by municipality and stable ID."""
        return f"{self.name} ({self.municipality}) · {self.id}"

    @classmethod
    def parse(cls, raw: Any) -> Location:
        location = cls(
            _text(raw["id"]),
            _text(raw["name"]),
            _text(raw["municipality"]),
            _number(raw["latitude"]),
            _number(raw["longitude"]),
        )
        if not -90 <= location.latitude <= 90 or not -180 <= location.longitude <= 180:
            raise ValueError("Invalid coordinates")
        return location


@dataclass(frozen=True)
class Quarter:
    """Forecast mean irradiance across a UTC quarter-hour."""

    start: datetime
    end: datetime
    irradiance_w_m2: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "irradiance_w_m2": self.irradiance_w_m2,
        }


@dataclass(frozen=True)
class Forecast:
    """One validated, immutable forecast issue."""

    location: Location
    issued_at: datetime
    available_at: datetime
    source: str
    source_url: str
    forecast: tuple[Quarter, ...]

    @property
    def attribution(self) -> str:
        """Credit the actual upstream provider, not a hardcoded model."""
        host = urlparse(self.source_url).hostname or ""
        if (host == "knmi.nl" or host.endswith(".knmi.nl")) and "knmi" in self.source.casefold():
            return "Solar irradiance forecast: KNMI, CC BY 4.0; processed by CloudPrediction"
        if (host == "dwd.de" or host.endswith(".dwd.de")) and "dwd" in self.source.casefold():
            return "Solar irradiance forecast: Deutscher Wetterdienst (DWD); processed by CloudPrediction"
        return f"Solar irradiance forecast: {self.source}; processed by CloudPrediction"

    def current(self, now: datetime) -> Quarter | None:
        return next((row for row in self.forecast if row.start <= now < row.end), None)

    def is_fresh(self, now: datetime) -> bool:
        return (
            self.issued_at <= now + timedelta(seconds=60)
            and self.available_at <= now + timedelta(seconds=120)
            and now - self.issued_at < MAX_FORECAST_AGE
            and self.current(now) is not None
        )

    @classmethod
    def parse(cls, raw: Any, location_id: str, now: datetime) -> Forecast:
        location = Location.parse(raw["location"])
        if location.id != location_id:
            raise ValueError("Forecast belongs to a different location")
        issued, available = _utc(raw["issued_at"]), _utc(raw["available_at"])
        if available < issued:
            raise ValueError("Availability precedes issue")
        source_url = _text(raw["source_url"])
        if urlparse(source_url).scheme != "https" or not urlparse(source_url).hostname:
            raise ValueError("Invalid source URL")
        rows_raw = raw["forecast"]
        if not isinstance(rows_raw, list) or len(rows_raw) not in SUPPORTED_QUARTER_COUNTS:
            raise ValueError("Expected exactly 16 or 96 quarters")
        rows = []
        expected_start = issued
        for item in rows_raw:
            start, end = _utc(item["start"]), _utc(item["end"])
            value = _number(item["irradiance_w_m2"])
            if (
                start != expected_start
                or end - start != QUARTER
                or start.minute % 15
                or start.second
                or start.microsecond
                or not 0 <= value <= 1500
            ):
                raise ValueError("Invalid/nonconsecutive quarter")
            rows.append(Quarter(start, end, value))
            expected_start = end
        result = cls(location, issued, available, _text(raw["source"]), source_url, tuple(rows))
        if not result.is_fresh(now):
            raise ValueError("Stale forecast or current quarter missing")
        return result


class CloudPredictionClient:
    """Reuse an HA-owned aiohttp session. No coordinates or credentials sent."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def _get(self, path: str, params: dict[str, str]) -> Any:
        try:
            async with asyncio.timeout(15):
                async with self._session.get(
                    f"{BASE_URL}{path}", params=params, allow_redirects=False
                ) as response:
                    if response.status != 200:
                        raise CloudPredictionError(f"CloudPrediction returned HTTP {response.status}")
                    # The expected response is small. A bounded body prevents resource abuse.
                    body = await response.content.read(256 * 1024 + 1)
                    if len(body) > 256 * 1024:
                        raise CloudPredictionError("Response exceeds size limit")
                    # aiohttp read(n) may return less than n before EOF; finish bounded.
                    while not response.content.at_eof():
                        chunk = await response.content.read(256 * 1024 + 1 - len(body))
                        if not chunk:
                            break
                        body += chunk
                        if len(body) > 256 * 1024:
                            raise CloudPredictionError("Response exceeds size limit")
                    return json.loads(body)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CloudPredictionError("CloudPrediction request failed") from err

    async def countries(self) -> tuple[Country, ...]:
        """Fetch current coverage without sending installation coordinates."""
        raw = await self._get("/api/v1/countries", {})
        try:
            rows = raw["countries"]
            if not isinstance(rows, list) or not 1 <= len(rows) <= 250:
                raise ValueError("Invalid country catalogue")
            countries = tuple(Country.parse(item) for item in rows)
            if len({item.code for item in countries}) != len(countries):
                raise ValueError("Duplicate country code")
            return countries
        except (KeyError, TypeError, ValueError) as err:
            raise CloudPredictionError("Invalid country response") from err

    async def locations(self, query: str, *, country: str | None = None) -> tuple[Location, ...]:
        """Find matching towns, optionally within one ISO 3166-1 alpha-2 country."""
        query = query.strip()
        if not 2 <= len(query) <= 100:
            raise CloudPredictionError("Enter a town name (2–100 characters)")
        params = {"q": query}
        if country is not None:
            if not re.fullmatch(r"[A-Z]{2}", country):
                raise CloudPredictionError("Invalid country code")
            params["country"] = country
        raw = await self._get("/api/v1/locations", params)
        try:
            raw_locations = raw["locations"]
            if not isinstance(raw_locations, list) or len(raw_locations) > 250:
                raise ValueError("Invalid location list")
            locations = tuple(Location.parse(item) for item in raw_locations)
            if len({item.id for item in locations}) != len(locations):
                raise ValueError("Duplicate location ID")
            return locations
        except (KeyError, TypeError, ValueError) as err:
            raise CloudPredictionError("Invalid location response") from err

    async def forecast(self, location_id: str, *, now: datetime | None = None) -> Forecast:
        """Fetch and validate a fresh forecast for the saved stable location ID."""
        raw = await self._get("/api/v1/solar/forecast", {"location_id": location_id})
        try:
            return Forecast.parse(raw, location_id, now or datetime.now(UTC))
        except (KeyError, TypeError, ValueError) as err:
            raise CloudPredictionError("Invalid or stale forecast") from err
