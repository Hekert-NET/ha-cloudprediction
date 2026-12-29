"""Exercise Home Assistant config entry, config flow, state and unload."""

from datetime import datetime, UTC
from unittest.mock import AsyncMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.const import ATTR_ATTRIBUTION, STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.cloudprediction.api import CloudPredictionError, Country, Forecast, Location
from custom_components.cloudprediction.const import (
    CONF_COUNTRY,
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_MUNICIPALITY,
    CONF_QUERY,
    DOMAIN,
)

from .fixtures import LOCATION, payload


@pytest.fixture(autouse=True)
def mock_legacy_catalogue():
    """No network calls from the config-flow tests."""
    with patch(
        "custom_components.cloudprediction.config_flow.CloudPredictionClient.countries",
        new=AsyncMock(side_effect=CloudPredictionError("HTTP 404")),
    ):
        yield


@pytest.fixture
def forecast():
    now = datetime.now(UTC)
    return Forecast.parse(payload(now), LOCATION["id"], now)


async def test_flow_chooses_id_then_creates_entry(hass, forecast):
    other = Location.parse({**LOCATION, "id": "test-002", "municipality": "Other"})
    with (
        patch("custom_components.cloudprediction.config_flow.CloudPredictionClient.locations",
              new=AsyncMock(return_value=(Location.parse(LOCATION), other))),
        patch("custom_components.cloudprediction.coordinator.CloudPredictionClient.forecast",
              new=AsyncMock(return_value=forecast)),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "search"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_QUERY: "Example Town"}
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "location"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_LOCATION_ID: LOCATION["id"]}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"][CONF_LOCATION_ID] == LOCATION["id"]
        assert result["data"][CONF_MUNICIPALITY] == LOCATION["municipality"]
        assert "latitude" not in result["data"]
        await hass.async_block_till_done()


async def test_flow_no_locations(hass):
    with patch("custom_components.cloudprediction.config_flow.CloudPredictionClient.locations",
               new=AsyncMock(return_value=())):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_QUERY: "Nowhere"})
        assert result["errors"] == {"base": "no_locations"}


async def test_sensor_setup_unavailability_recovery_unload(hass, forecast):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Example Town",
        unique_id=LOCATION["id"],
        data={
            CONF_LOCATION_ID: LOCATION["id"],
            CONF_LOCATION_NAME: LOCATION["name"],
            CONF_MUNICIPALITY: LOCATION["municipality"],
        },
    )
    entry.add_to_hass(hass)
    with patch(
        "custom_components.cloudprediction.coordinator.CloudPredictionClient.forecast",
        new=AsyncMock(return_value=forecast),
    ) as fetch:
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        sensors = hass.states.async_all("sensor")
        state = next(s for s in sensors if s.attributes.get("location_id") == LOCATION["id"])
        entity_id = state.entity_id
        assert float(state.state) == forecast.current(datetime.now(UTC)).irradiance_w_m2
        assert len(state.attributes["forecast"]) == 16
        assert "KNMI, CC BY 4.0" in state.attributes[ATTR_ATTRIBUTION]
        # Switch upstream provider during an ordinary polling cycle, without
        # creating a new config entry or changing the existing sensor identity.
        now = datetime.now(UTC)
        data = payload(now, quarters=96)
        data.update(
            source="DWD ICON-D2-RUC",
            source_url="https://opendata.dwd.de/weather/nwp/",
        )
        fetch.return_value = Forecast.parse(data, LOCATION["id"], now)
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        state = hass.states.get(entity_id)
        assert state.attributes["source"] == "DWD ICON-D2-RUC"
        assert state.attributes["source_url"] == data["source_url"]
        assert "Deutscher Wetterdienst (DWD)" in state.attributes[ATTR_ATTRIBUTION]
        assert "KNMI" not in state.attributes[ATTR_ATTRIBUTION]
        assert len(state.attributes["forecast"]) == 96
        assert state.attributes["forecast"][-1]["end"] == fetch.return_value.forecast[-1].end.isoformat()
        assert len([s for s in hass.states.async_all("sensor") if s.attributes.get("location_id") == LOCATION["id"]]) == 1
        fetch.side_effect = CloudPredictionError("HTTP 503")
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
        fetch.side_effect = None
        # A temporary fallback to the legacy 4-hour source remains compatible.
        fetch.return_value = forecast
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state != STATE_UNAVAILABLE
        assert "KNMI" in hass.states.get(entity_id).attributes["source"]
        assert len(hass.states.get(entity_id).attributes["forecast"]) == 16
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()


async def test_flow_country_catalogue_and_foreign_id(hass):
    foreign = {
        **LOCATION, "id": "geo-DE-2950159", "name": "Berlin",
        "municipality": "Germany (DE) · Berlin", "latitude": 52.52, "longitude": 13.405,
    }
    now = datetime.now(UTC)
    data = payload(now, quarters=96)
    data.update(location=foreign, source="DWD ICON-D2-RUC",
                source_url="https://opendata.dwd.de/weather/nwp/")
    run = Forecast.parse(data, foreign["id"], now)
    with (
        patch("custom_components.cloudprediction.config_flow.CloudPredictionClient.countries",
              new=AsyncMock(return_value=(Country("NL", "Netherlands", 2503),
                                          Country("DE", "Germany", 12056)))),
        patch("custom_components.cloudprediction.config_flow.CloudPredictionClient.locations",
              new=AsyncMock(return_value=(Location.parse(foreign),))) as search,
        patch("custom_components.cloudprediction.coordinator.CloudPredictionClient.forecast",
              new=AsyncMock(return_value=run)),
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert result["step_id"] == "user"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_COUNTRY: "DE"}
        )
        assert result["step_id"] == "search"
        assert "roof_beta" not in {str(k) for k in result["data_schema"].schema}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_QUERY: "Berlin"})
        search.assert_awaited_once_with("Berlin", country="DE")
        assert result["step_id"] == "location"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_LOCATION_ID: foreign["id"]}
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["result"].unique_id == foreign["id"]
        assert result["data"] == {
            CONF_LOCATION_ID: foreign["id"],
            CONF_LOCATION_NAME: foreign["name"],
            CONF_MUNICIPALITY: foreign["municipality"],
        }
        await hass.async_block_till_done()
        state = next(s for s in hass.states.async_all("sensor") if s.attributes.get("location_id") == foreign["id"])
        assert len(state.attributes["forecast"]) == 96
        assert state.attributes["source"] == "DWD ICON-D2-RUC"

async def test_nl_roof_automatic_pairing_and_pending_sensors(hass):
    code = "01234567-89ab-cdef-0123-456789abcdef"
    pending = {"roof_id": 20, "name": "Test roof", "status": "pending", "forecast": None}
    with (
        patch("custom_components.cloudprediction.config_flow.CloudPredictionClient.countries",
              new=AsyncMock(return_value=(Country("NL", "Netherlands", 2503),))),
        patch("custom_components.cloudprediction.config_flow.pair_request",
              new=AsyncMock(side_effect=[{"pair_code": code}, {"status": "pending", "roof_id": None}, {"status": "registered", "roof_id": 20}])),
        patch("custom_components.cloudprediction.config_flow.fetch_roof", new=AsyncMock(return_value=pending)),
        patch("custom_components.cloudprediction.roof_site.fetch_roof", new=AsyncMock(return_value=pending)),
    ):
        result=await hass.config_entries.flow.async_init(DOMAIN,context={"source":config_entries.SOURCE_USER})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{CONF_COUNTRY:"NL"})
        assert result["step_id"]=="search"
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{"roof_beta":True})
        assert result["step_id"]=="roof_site"
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{"site_name":"Home"})
        assert result["step_id"]=="roof_beta"
        assert result["description_placeholders"]["roof_editor"].endswith("#pair="+code)
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{})
        assert result["errors"]=={"base":"roof_pending"}
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"] == {"roof_site": True}
        entry = result["result"]
        roof = next(iter(entry.subentries.values()))
        assert roof.data["roof_id"] == 20
        assert roof.data["roof_beta_token"] == code
        await hass.async_block_till_done()
        sensors=hass.states.async_all("sensor")
        state=next(s for s in sensors if s.attributes.get("roof_id")==20)
        assert state.state=="pending"
        assert any(s.state==STATE_UNAVAILABLE for s in sensors)
