"""Synthetic API payloads; not meteorological data."""

from datetime import datetime, timedelta, UTC

LOCATION = {
    "id": "test-001",
    "name": "Example Town",
    "municipality": "Example Municipality",
    "latitude": 52.6,
    "longitude": 6.45,
}


def payload(now: datetime | None = None, *, quarters: int = 16) -> dict:
    now = now or datetime.now(UTC)
    start = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0) - timedelta(minutes=15)
    return {
        "location": LOCATION.copy(),
        "issued_at": start.isoformat(),
        "available_at": (start + timedelta(minutes=2)).isoformat(),
        "source": "KNMI surface_solar_irradiance 1.0",
        "source_url": "https://dataplatform.knmi.nl/dataset/surface-solar-irradiance-1-0",
        "forecast": [
            {
                "start": (start + timedelta(minutes=i * 15)).isoformat(),
                "end": (start + timedelta(minutes=(i + 1) * 15)).isoformat(),
                "irradiance_w_m2": i * 10.1,
            }
            for i in range(quarters)
        ],
    }
