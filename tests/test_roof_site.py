from datetime import datetime, timedelta, UTC
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry
from custom_components.cloudprediction.const import DOMAIN
from custom_components.cloudprediction.api import Country
from custom_components.cloudprediction.roof_site import aggregate_roofs

CODE1 = "01234567-89ab-cdef-0123-456789abcdef"
CODE2 = "12345678-89ab-cdef-0123-456789abcdef"

def issue(roof_id, power, now):
    return {"roof_id": roof_id, "name": f"Roof {roof_id}", "status":"ready",
            "issued_at": now.isoformat(), "available_at": now.isoformat(),
            "forecast": [{"start": (now + timedelta(minutes=i*15)).isoformat(),
                          "end": (now + timedelta(minutes=(i+1)*15)).isoformat(),
                          "power_w": power, "energy_kwh": power/4000} for i in range(96)]}

def test_total_fails_closed():
    now=datetime(2026,1,1,12,tzinfo=UTC)
    a, b = issue(1,100,now), issue(2,200,now)
    total=aggregate_roofs({1:a,2:b}, [1,2], now)
    assert total["forecast"][0]["power_w"] == 300
    assert sum(r["energy_kwh"] for r in total["forecast"]) == pytest.approx(7.2)
    assert aggregate_roofs({1:a,2:None}, [1,2], now) is None
    assert aggregate_roofs({1:a,2:issue(2,200,now-timedelta(minutes=15))}, [1,2], now) is None
    assert aggregate_roofs({1:a,2:b}, [1,2], now+timedelta(hours=1)) is None

async def test_import_existing_roofs_into_one_site(hass):
    for roof_id, code in ((1,CODE1),(2,CODE2)):
        entry=MockConfigEntry(domain=DOMAIN,title=f"Original roof {roof_id}",unique_id=f"roof_{roof_id}",
             data={"roof_id":roof_id,"roof_beta_token":code,"roof_name":f"Roof {roof_id}"})
        entry.add_to_hass(hass)
    originals = hass.config_entries.async_entries(DOMAIN)
    now=datetime.now(UTC)
    async def fetch(session, roof_id, token):
        assert token == (CODE1 if roof_id == 1 else CODE2)
        return issue(roof_id, 100*roof_id, now)
    with (
        patch("custom_components.cloudprediction.config_flow.CloudPredictionClient.countries",
              new=AsyncMock(return_value=(Country("NL","Netherlands",2503),))),
        patch("custom_components.cloudprediction.config_flow.fetch_roof",new=fetch),
        patch("custom_components.cloudprediction.roof_site.fetch_roof",new=fetch),
    ):
        result=await hass.config_entries.flow.async_init(DOMAIN,context={"source":config_entries.SOURCE_USER})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{"country":"NL"})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{"roof_beta":True})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{
            "site_name":"Test house","existing_roofs":[e.entry_id for e in originals]})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert len(result["result"].subentries) == 2
        await hass.async_block_till_done()
        assert all(hass.config_entries.async_get_entry(e.entry_id) is not None for e in originals)
        sensors=hass.states.async_all("sensor")
        total=next(s for s in sensors if s.attributes.get("roof_count")==2 and s.attributes.get("forecast"))
        assert float(total.state)==300
        assert len(total.attributes["forecast"])==96
        assert len([s for s in sensors if s.attributes.get("roof_id") in (1,2)]) == 2
        await hass.config_entries.async_unload(result["result"].entry_id)
        await hass.async_block_till_done()


async def test_add_roof_subentry_and_reload(hass):
    now=datetime.now(UTC)
    async def fetch(session, roof_id, token):
        assert token == (CODE1 if roof_id == 1 else CODE2)
        return issue(roof_id, 100*roof_id, now)
    with (
        patch("custom_components.cloudprediction.config_flow.CloudPredictionClient.countries",
              new=AsyncMock(return_value=(Country("NL","Netherlands",2503),))),
        patch("custom_components.cloudprediction.config_flow.pair_request",
              new=AsyncMock(side_effect=[{"pair_code":CODE1},{"status":"registered","roof_id":1},
                                        {"pair_code":CODE2},{"status":"registered","roof_id":2}])),
        patch("custom_components.cloudprediction.config_flow.fetch_roof",new=fetch),
        patch("custom_components.cloudprediction.roof_site.fetch_roof",new=fetch),
    ):
        result=await hass.config_entries.flow.async_init(DOMAIN,context={"source":config_entries.SOURCE_USER})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{"country":"NL"})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{"roof_beta":True})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{"site_name":"Test house"})
        result=await hass.config_entries.flow.async_configure(result["flow_id"],{})
        entry=result["result"]
        await hass.async_block_till_done()
        assert len(entry.subentries)==1
        result=await hass.config_entries.subentries.async_init((entry.entry_id,"roof"),context={"source":"user"})
        assert result["description_placeholders"]["roof_editor"].endswith("#pair="+CODE2)
        result=await hass.config_entries.subentries.async_configure(result["flow_id"],{})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        assert len(entry.subentries)==2
        total=next(s for s in hass.states.async_all("sensor") if s.attributes.get("roof_count")==2 and s.attributes.get("forecast"))
        assert float(total.state)==300
        await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
