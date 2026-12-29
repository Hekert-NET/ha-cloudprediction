"""Test payload integrity and mocked asynchronous HTTP responses."""

from datetime import UTC, datetime, timedelta
import json
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from custom_components.cloudprediction.api import CloudPredictionClient, CloudPredictionError, Forecast

from .fixtures import LOCATION, payload

NOW = datetime(2026, 1, 1, 12, 1, tzinfo=UTC)


def response_session(body, status=200):
    response = MagicMock()
    response.status = status
    response.content.read = AsyncMock(return_value=json.dumps(body).encode())
    response.content.at_eof.return_value = True
    context = MagicMock()
    context.__aenter__ = AsyncMock(return_value=response)
    context.__aexit__ = AsyncMock(return_value=False)
    session = MagicMock()
    session.get.return_value = context
    return session


async def test_valid_forecast_and_location_id():
    session = response_session(payload(NOW))
    result = await CloudPredictionClient(session).forecast(LOCATION["id"], now=NOW)
    assert len(result.forecast) == 16
    assert result.current(NOW).irradiance_w_m2 == 10.1
    assert session.get.call_args.kwargs["params"] == {"location_id": LOCATION["id"]}
    assert session.get.call_args.kwargs["allow_redirects"] is False
    assert session.get.call_args.args[0] == "https://solar-irradiance.hekert.net/api/v1/solar/forecast"
    assert result.forecast[0].as_dict()["start"].endswith("+00:00")


@pytest.mark.parametrize("status", [400, 404, 409, 429, 503])
async def test_bad_status_does_not_generate_zero(status):
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(response_session({}, status)).forecast(
            LOCATION["id"], now=NOW
        )


async def test_network_failure():
    session = MagicMock()
    session.get.side_effect = aiohttp.ClientConnectionError("offline")
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(session).forecast(LOCATION["id"], now=NOW)


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data.update(issued_at="2025-01-01T10:00:00+00:00"),
        lambda data: data.update(available_at="2030-01-01T10:00:00+00:00"),
        lambda data: data.update(available_at="2025-01-01T10:00:00+00:00"),
        lambda data: data["location"].update(id="wrong-town"),
        lambda data: data["forecast"].pop(),
        lambda data: data["forecast"][2].update(irradiance_w_m2=-1),
        lambda data: data["forecast"][2].update(irradiance_w_m2=float("nan")),
        lambda data: data["forecast"][2].update(irradiance_w_m2=True),
        lambda data: data["forecast"][2].update(irradiance_w_m2=None),
        lambda data: data["forecast"][2].update(start=data["forecast"][1]["start"]),
        lambda data: data["forecast"][2].update(end=data["forecast"][1]["end"]),
        lambda data: data.update(source_url="http://example.test"),
    ],
)
async def test_bad_payload_fails_closed(change):
    data = payload(NOW)
    change(data)
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(response_session(data)).forecast(LOCATION["id"], now=NOW)


def test_age_and_legitimate_zero():
    data = payload(NOW)
    data["forecast"][1]["irradiance_w_m2"] = 0
    run = Forecast.parse(data, LOCATION["id"], NOW)
    assert run.current(NOW).irradiance_w_m2 == 0
    assert not run.is_fresh(run.issued_at + timedelta(minutes=60))


async def test_duplicate_town_names_are_disambiguated():
    other = {**LOCATION, "id": "test-002", "municipality": "Other Municipality"}
    session = response_session({"locations": [LOCATION, other]})
    choices = await CloudPredictionClient(session).locations("Example Town")
    assert len(choices) == 2
    assert choices[0].label != choices[1].label
    assert choices[0].id != choices[1].id
    assert session.get.call_args.kwargs["params"] == {"q": "Example Town"}


async def test_bad_location_response():
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(response_session({"locations": [LOCATION, LOCATION]})).locations("Example Town")


@pytest.mark.parametrize(
    ("source", "url", "expected"),
    [
        ("DWD ICON-D2-RUC", "https://opendata.dwd.de/weather/nwp/", "Deutscher Wetterdienst (DWD)"),
        ("KNMI surface_solar_irradiance 1.0", "https://dataplatform.knmi.nl/dataset/surface-solar-irradiance-1-0", "KNMI, CC BY 4.0"),
        ("Other weather service", "https://example.test/forecast", "Other weather service"),
        ("DWD ICON-D2-RUC", "https://dwd.de.example.test/forecast", "DWD ICON-D2-RUC"),
    ],
)
async def test_current_source_and_attribution(source, url, expected):
    data = payload(NOW)
    data.update(source=source, source_url=url)
    run = await CloudPredictionClient(response_session(data)).forecast(LOCATION["id"], now=NOW)
    assert run.source == source
    assert run.source_url == url
    assert expected in run.attribution
    assert "processed by CloudPrediction" in run.attribution
    assert len(run.forecast) == 16
    assert run.current(NOW).irradiance_w_m2 == 10.1


@pytest.mark.parametrize("quarters", [16, 96])
async def test_supported_complete_forecast_windows(quarters):
    data = payload(NOW, quarters=quarters)
    if quarters == 96:
        data.update(
            source="DWD ICON-D2-RUC",
            source_url="https://opendata.dwd.de/weather/nwp/",
        )
    session = response_session(data)
    run = await CloudPredictionClient(session).forecast(LOCATION["id"], now=NOW)
    assert len(run.forecast) == quarters
    assert run.forecast[0].start == run.issued_at
    assert run.forecast[-1].end == run.issued_at + timedelta(minutes=15 * quarters)
    assert run.current(NOW).irradiance_w_m2 == 10.1
    assert run.forecast[-1].irradiance_w_m2 == (quarters - 1) * 10.1
    assert not run.is_fresh(run.issued_at + timedelta(minutes=60))
    assert session.get.call_args.kwargs["params"] == {"location_id": LOCATION["id"]}


@pytest.mark.parametrize("quarters", [0, 15, 17, 95, 97])
async def test_incomplete_or_unsupported_window_length(quarters):
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(response_session(payload(NOW, quarters=quarters))).forecast(
            LOCATION["id"], now=NOW
        )


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data["forecast"][65].update(start=data["forecast"][64]["start"]),
        lambda data: data["forecast"][65].update(start=data["forecast"][66]["start"]),
        lambda data: data["forecast"][95].update(end=data["forecast"][94]["end"]),
        lambda data: data["forecast"][95].update(irradiance_w_m2=None),
        lambda data: data["forecast"][95].update(irradiance_w_m2=-1),
        lambda data: data["forecast"][95].update(irradiance_w_m2=float("nan")),
        lambda data: data["forecast"][95].update(irradiance_w_m2=1501),
    ],
)
async def test_invalid_late_quarter_rejects_entire_long_window(change):
    data = payload(NOW, quarters=96)
    change(data)
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(response_session(data)).forecast(LOCATION["id"], now=NOW)


async def test_countries_and_country_filtered_search():
    countries = {"countries": [
        {"code": "NL", "name": "Netherlands", "locations": 2503},
        {"code": "DE", "name": "Germany", "locations": 12056},
    ]}
    session = response_session(countries)
    result = await CloudPredictionClient(session).countries()
    assert [country.code for country in result] == ["NL", "DE"]
    assert session.get.call_args.args[0].endswith("/api/v1/countries")
    assert session.get.call_args.kwargs["params"] == {}
    foreign = {**LOCATION, "id": "geo-DE-2950159", "name": "Berlin", "municipality": "Germany (DE) · Berlin"}
    session = response_session({"locations": [foreign]})
    choices = await CloudPredictionClient(session).locations("Berlin", country="DE")
    assert choices[0].id == foreign["id"]
    assert "Germany (DE)" in choices[0].label
    assert session.get.call_args.kwargs["params"] == {"q": "Berlin", "country": "DE"}


@pytest.mark.parametrize("rows", [
    [], [{"code": "DE", "name": "Germany", "locations": 0}],
    [{"code": "de", "name": "Germany", "locations": 1}],
    [{"code": "DE", "name": "Germany", "locations": True}],
    [{"code": "DE", "name": "Germany", "locations": 1}] * 2,
])
async def test_invalid_country_catalogue(rows):
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(response_session({"countries": rows})).countries()


async def test_invalid_country_search_never_contacts_service():
    session = MagicMock()
    with pytest.raises(CloudPredictionError):
        await CloudPredictionClient(session).locations("Berlin", country="Germany")
    session.get.assert_not_called()


async def test_foreign_forecast_string_id():
    data = payload(NOW, quarters=96)
    data["location"] = {**LOCATION, "id": "geo-DE-2950159", "municipality": "Germany (DE) · Berlin"}
    result = await CloudPredictionClient(response_session(data)).forecast("geo-DE-2950159", now=NOW)
    assert result.location.id == "geo-DE-2950159"
    assert len(result.forecast) == 96
