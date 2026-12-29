from datetime import datetime, timedelta, UTC
import pytest
from custom_components.cloudprediction.roof_beta import parse_roof

def test_pending_and_failed_have_no_fake_forecast():
    for state in ('pending','processing','failed','ready'):
        raw={'roof_id':20,'name':'Roof','status':state,'forecast':None}
        assert parse_roof(raw,20)==raw
    with pytest.raises(ValueError):
        parse_roof(raw,21)

def test_full_forecast_and_invalid_quarter():
    now=datetime(2026,1,1,12,tzinfo=UTC)
    rows=[{'start':(now+timedelta(minutes=i*15)).isoformat(),'end':(now+timedelta(minutes=(i+1)*15)).isoformat(),'power_w':100.,'energy_kwh':0.025} for i in range(96)]
    raw={'roof_id':20,'name':'Roof','status':'ready','forecast':rows,'issued_at':now.isoformat(),'available_at':now.isoformat()}
    assert len(parse_roof(raw,20)['forecast'])==96
    rows[0]['power_w']=-1
    with pytest.raises(ValueError):
        parse_roof(raw,20)

async def test_pair_request_creates_opaque_code_and_polls_without_query():
    import json
    from unittest.mock import AsyncMock, MagicMock
    from custom_components.cloudprediction.roof_beta import pair_request
    code="01234567-89ab-cdef-0123-456789abcdef"
    def context(data):
        response=MagicMock()
        response.status=200
        async def chunks(size):
            yield json.dumps(data).encode()
        response.content.iter_chunked=chunks
        ctxt=MagicMock()
        ctxt.__aenter__=AsyncMock(return_value=response)
        ctxt.__aexit__=AsyncMock(return_value=False)
        return ctxt
    session=MagicMock()
    session.post.return_value=context({"pair_code":code})
    session.get.return_value=context({"roof_id":20,"name":"Roof","status":"registered"})
    assert (await pair_request(session))["pair_code"]==code
    assert (await pair_request(session,code))["roof_id"]==20
    assert session.get.call_args.kwargs["headers"]=={"Authorization":"Bearer "+code}
    assert session.get.call_args.kwargs["allow_redirects"] is False
    assert code not in session.get.call_args.args[0]

async def test_roof_option_only_after_netherlands_is_selected(hass, monkeypatch):
    from custom_components.cloudprediction import config_flow
    from custom_components.cloudprediction.api import Country
    monkeypatch.setattr(config_flow, "async_get_clientsession", lambda hass: None)
    for code, expected in (("NL", True), ("DE", False)):
        flow = config_flow.CloudPredictionConfigFlow()
        flow.hass = hass
        flow._countries = (Country("NL", "Netherlands", 2503), Country("DE", "Germany", 12056))
        result = await flow.async_step_user({"country": code})
        assert result["step_id"] == "search"
        fields = {str(key) for key in result["data_schema"].schema}
        assert ("roof_beta" in fields) is expected
