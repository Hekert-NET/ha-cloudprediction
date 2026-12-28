"""Exercise Home Assistant config entry, config flow, state and unload."""

from datetime import datetime, UTC
from unittest.mock import AsyncMock, patch

import pytest

from homeassistant import config_entries
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.cloudprediction.api import CloudPredictionError, Forecast, Location
from custom_components.cloudprediction.const import (
    CONF_LOCATION_ID,
    CONF_LOCATION_NAME,
    CONF_MUNICIPALITY,
    CONF_QUERY,
    DOMAIN,
)

from .fixtures import LOCATION, payload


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
        assert result["step_id"] == "user"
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
        fetch.side_effect = CloudPredictionError("HTTP 503")
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
        fetch.side_effect = None
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert hass.states.get(entity_id).state != STATE_UNAVAILABLE
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
