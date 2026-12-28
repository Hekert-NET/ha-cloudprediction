"""Constants for CloudPrediction."""

from datetime import timedelta

DOMAIN = "cloudprediction"
BASE_URL = "https://cloudprediction.hekert.net"
CONF_QUERY = "query"
CONF_LOCATION_ID = "location_id"
CONF_LOCATION_NAME = "location_name"
CONF_MUNICIPALITY = "municipality"
UPDATE_INTERVAL = timedelta(minutes=15)
MAX_FORECAST_AGE = timedelta(minutes=60)
ATTRIBUTION = "Solar radiation nowcast: KNMI, CC BY 4.0"
