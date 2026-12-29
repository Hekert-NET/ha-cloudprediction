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
