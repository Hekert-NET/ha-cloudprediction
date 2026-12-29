# Solar Irradiance Forecast for Home Assistant

[![Open Solar Irradiance Forecast in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Hekert-NET&repository=ha-cloudprediction&category=integration)

**Solar Irradiance Forecast** (formerly CloudPrediction) provides quarter-hour solar irradiance forecasts, supporting a 24-hour DWD window and the earlier four-hour KNMI window for Dutch BAG towns via the centrally operated, read-only [Solar Irradiance Forecast service](https://solar-irradiance.hekert.net). The new service uses [DWD ICON-D2-RUC](https://opendata.dwd.de/weather/nwp/v1/m/icon-d2-ruc/p/) as its primary forecast model. The former service uses the [KNMI satellite-based solar radiation nowcast](https://dataplatform.knmi.nl/dataset/surface-solar-irradiance-1-0). The integration displays the actual source returned by the service; the sensor IDs and forecast JSON schema remain compatible when switching providers. The old [CloudPrediction service](https://cloudprediction.hekert.net) remains available separately with its original four-hour KNMI response.

Home Assistant requests a small JSON grid-point forecast. No local GRIB downloads, API keys, home address, precise home coordinates, or device data are required. The service receives the town search and selected public BAG ID, plus normal connection information such as IP address.

## Installation from HACS

Requires Home Assistant 2026.1 or later and HACS. Solar Irradiance Forecast (formerly CloudPrediction) is listed in the [official HACS default catalog](https://github.com/hacs/default/pull/17430).

1. Open HACS and search for **Solar Irradiance Forecast**. If the catalog is still refreshing, search for **CloudPrediction** instead. Open the integration and download it.
2. Restart Home Assistant, then open Settings → Devices & services → Add integration → Solar Irradiance Forecast.
3. Enter a Dutch town name. Select the correct municipality from the dropdown; duplicate names are disambiguated by municipality and stable BAG ID.
4. The integration retries setup when the upstream forecast is temporarily unavailable. Each town may be added once.

If the catalog has not refreshed yet, refresh HACS or add `Hekert-NET/ha-cloudprediction` as a custom Integration repository.

### Upgrading

Update the existing CloudPrediction / Solar Irradiance Forecast integration through HACS and restart Home Assistant. The displayed integration name changes to Solar Irradiance Forecast, but the technical domain (`cloudprediction`), repository name, device names, town selections, configuration entries, unique IDs, entity IDs and automations remain unchanged. No reconfiguration is required. Version 0.3.0 automatically uses the new service URL, `https://solar-irradiance.hekert.net`, and the extended 96-quarter DWD window while remaining compatible with the earlier 16-quarter response. The legacy `https://cloudprediction.hekert.net` API remains available for existing clients; no update to an existing external API client is required. Version 0.2.0 introduced dynamic provider attribution.

The integration is read-only. It does not modify existing forecasts, energy dashboards, automation settings, devices, or schedules.

## Entity and data semantics

One irradiance sensor per selected town shows the predicted mean global horizontal solar irradiance (GHI) for the current UTC 15-minute interval, in W/m². **This is not PV power (W), energy (kWh), cloud percentage or a direct measurement.** GHI includes both the direct radiation reaching a horizontal surface and diffuse radiation from the sky, including scattered sunlight under cloud cover. The DWD weather model used by the server is a numerical weather forecast on a native grid of approximately 2 km, not a rooftop sensor. The backend combines the model's direct and diffuse radiation for the selected grid point. A zero may be physically valid at night; missing or invalid values must not be interpreted as zero.

Conversion to installation-specific output requires panel geometry, solar angle, temperature, inverter limits, calibration, shading and uncertainty. Use this forecast as an additional input in shadow mode and validate against local measured PV generation before controlling equipment.

The sensor's attributes are:
- `location_id`, `location`, `municipality`
- `source`, `source_url`, `attribution`: source identifier, information link and credit for the provider actually returned
- `issued_at`: reference time of the CloudPrediction forecast window in UTC (not necessarily the upstream model's initialization time)
- `available_at`: time this issue became available in the service, in UTC
- `forecast`: exactly 96 consecutive rows (24-hour DWD window) or 16 consecutive rows (legacy 4-hour window), each with `start`, `end` (UTC ISO timestamps, end exclusive), and `irradiance_w_m2` (quarter-average W/m²)

The integration uses the new DWD API and the full 96-quarter window by default; the legacy KNMI API returns 16 quarters. Both expose the same location and forecast fields. See the [new 24-hour response](https://solar-irradiance.hekert.net/api/v1/solar/forecast?location_id=1546) and [legacy four-hour response](https://cloudprediction.hekert.net/api/v1/solar/forecast?location_id=1546) for the public BAG town Dedemsvaart. The entire returned series is retained on the sensor, not truncated to four hours. Partial, missing, nonconsecutive or invalid quarters invalidate the whole response rather than silently filling gaps. Rows may include elapsed quarters from the issue's start; use only present/future rows. The integration requests new forecasts every 15 minutes, updates the current cached quarter on UTC quarter boundaries without additional network calls, and becomes unavailable on invalid responses, network failure or forecasts older than 60 minutes. The upstream DWD model run does not necessarily change every 15 minutes. Automation templates should always check availability and freshness. No long-term statistics state class is assigned, because this is a forecast, not an actual measurement. Forecast attributes contain only location-specific data, not continental files. Recorder storage includes the full forecast window (up to 96 rows) per new issue plus state changes; if you don't need historical forecasts, exclude the entity in Recorder.

## Source and licenses

- Direct and diffuse solar radiation forecasts: [Deutscher Wetterdienst (DWD) ICON-D2-RUC Open Data](https://opendata.dwd.de/weather/nwp/v1/m/icon-d2-ruc/p/), [DWD terms and attribution](https://www.dwd.de/copyright). Model data are processed into the 15-minute global irradiance forecast by CloudPrediction.
- Previous satellite-based model source: [KNMI surface_solar_irradiance v1.0](https://dataplatform.knmi.nl/dataset/surface-solar-irradiance-1-0), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The original accumulated irradiance is converted to quarter mean irradiance by the CloudPrediction server.
- Location selection uses public town identifiers from the Dutch BAG/PDOK catalog; no home addresses are sent.

The Solar Irradiance Forecast integration code and original brand icon are MIT licensed.

## Removal

Delete the integration instance via Settings → Devices & services. Then uninstall it in HACS and restart Home Assistant. The integration does not create helpers, services or automation changes.

## Development

The single CI workflow runs unit/API tests, Hassfest and HACS repository validation. The tests use synthetic fixtures only and do not call production. A live test is separate from tests with mocked data.

Report reproducible issues [here](https://github.com/Hekert-NET/ha-cloudprediction/issues). This independent community integration is not affiliated with DWD, KNMI or Home Assistant.
