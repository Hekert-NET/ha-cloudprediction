# CloudPrediction for Home Assistant

[![Open custom repository in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Hekert-NET&repository=ha-cloudprediction&category=integration)

CloudPrediction provides four-hour satellite-derived solar radiation nowcasts for Dutch BAG towns. It uses KNMI Meteosat observations and weather-derived forecasts via the centrally operated, read-only [CloudPrediction service](https://cloudprediction.hekert.net).

The API refreshes centrally; Home Assistant only requests a small JSON grid-point forecast. No local GRIB downloads, API keys, home address, precise home coordinates, or device data are required. The service receives the town search and selected public BAG ID, plus normal connection information such as IP address.

## Installation

Requires Home Assistant 2026.1 or later and HACS.

1. In HACS, open Custom repositories, add `Hekert-NET/ha-cloudprediction` as an Integration, then download CloudPrediction.
2. Restart Home Assistant, then open Settings → Devices & services → Add integration → CloudPrediction.
3. Enter a Dutch town name. Select the correct municipality from the dropdown; duplicate names are disambiguated by municipality and stable BAG ID.
4. The integration retries setup when the upstream forecast is temporarily unavailable. Each town may be added once.

The integration is read-only. It does not modify existing forecasts, energy dashboards, automation settings, devices, or schedules.

## Entity and data semantics

One irradiance sensor per selected town shows the predicted mean global horizontal solar irradiance for the current UTC 15-minute interval in W/m². **This is not PV power (W), energy (kWh), cloud percentage or a direct measurement.** Conversion to installation-specific output requires panel geometry, solar angle, temperature, inverter limits, calibration, and uncertainty. Use this forecast as an additional input in shadow mode and validate against local measured PV generation before controlling equipment.

The sensor's attributes are:
- `location_id`, `location`, `municipality`
- `source`, `source_url`, `attribution`
- `issued_at`: reference time of the source forecast in UTC
- `available_at`: time this issue became available in the service, in UTC
- `forecast`: exactly 16 consecutive rows, each with `start`, `end` (UTC ISO timestamps, end exclusive), and `irradiance_w_m2` (quarter-average W/m²)

Rows may include elapsed quarters from the issue's start; use only present/future rows. The integration requests new forecasts every 15 minutes, updates the current cached quarter on UTC quarter boundaries without additional network calls, and becomes unavailable on invalid responses, network failure or forecasts older than 60 minutes. A valid nighttime forecast may be 0; missing data is never substituted with 0. Automation templates should always check availability and freshness. No long-term statistics state class is assigned, because this is a forecast, not an actual measurement. Forecast attributes are compact and only contain local data, not continental files. Recorder storage is normally one tiny set of 16 rows per new issue plus state changes; if you don't need historical forecasts, exclude the entity in Recorder.

## Source and licenses

Forecast data: [KNMI surface_solar_irradiance v1.0](https://dataplatform.knmi.nl/dataset/surface-solar-irradiance-1-0), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original accumulated irradiance is converted to quarter mean irradiance by the CloudPrediction server. Location selection uses public town identifiers. CloudPrediction integration code and original brand icon are MIT licensed.

## Removal

Delete the integration instance via Settings → Devices & services. Then uninstall it in HACS and restart Home Assistant. The integration does not create helpers, services or automation changes.

## Development

The single CI workflow runs unit/API tests, Hassfest and HACS repository validation. The tests use synthetic fixtures only and do not call production. A live test is separate from tests with mocked data.

Report reproducible issues [here](https://github.com/Hekert-NET/ha-cloudprediction/issues). This independent community integration is not affiliated with KNMI or Home Assistant.
