# Solar Irradiance Forecast

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=Hekert-NET&repository=ha-cloudprediction&category=integration)
[![Latest release](https://img.shields.io/github/v/release/Hekert-NET/ha-cloudprediction)](https://github.com/Hekert-NET/ha-cloudprediction/releases)
[![License: MIT](https://img.shields.io/github/license/Hekert-NET/ha-cloudprediction)](LICENSE)

**Know when sunlight is expected, before it reaches your solar panels.**

Solar Irradiance Forecast is a custom Home Assistant integration that provides a location-specific forecast of incoming solar radiation. Use the forecast alongside your electricity meter, PV inverter, energy tariffs and home automations to decide when electricity-intensive activities are likely to be advantageous.

It is a radiation forecast, not an estimate of your solar installation's production. The integration does not control any devices on its own.

| Feature | Details |
| --- | --- |
| Forecast | Global horizontal irradiance (GHI), in W/m² |
| Resolution | 15-minute averages |
| Forecast window | 24 hours (96 quarters per issue) |
| Refresh | Every 15 minutes; the underlying DWD model typically runs hourly |
| Weather model | Deutscher Wetterdienst (DWD), ICON-D2-RUC, approximately 2 km grid |
| Coverage | 22 countries: 53,533 validated locations at the 29 December 2026 16:00 UTC DWD model |
| Installation | HACS / Marketplace, configuration through the UI |
| Authentication | No user API key or account required |

## Contents

- [Installation](#installation)
- [Configuration and coverage](#configuration-and-coverage)
- [How the forecast is produced](#how-the-forecast-is-produced)
- [Entities and attributes](#entities-and-attributes)
- [Optional forecast card](#optional-forecast-card)
- [Examples](#examples)
- [Limitations and troubleshooting](#limitations-and-troubleshooting)
- [Upgrading and removal](#upgrading-and-removal)
- [Privacy, sources and license](#privacy-sources-and-license)
- [Support and development](#support-and-development)

## Installation

**Requirements:** Home Assistant 2026.1.0 or later, an internet connection and [HACS](https://www.hacs.xyz/).

### Recommended: HACS / Marketplace

1. Open HACS / Marketplace and search for **Solar Irradiance Forecast**.
2. Select the integration, then download the latest release.
3. Restart Home Assistant.
4. Go to **Settings → Devices & services → Add integration**.
5. Search for **Solar Irradiance Forecast** and configure your town.

[![Add integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=cloudprediction)

This integration is included in the [official HACS default catalog](https://github.com/hacs/default/pull/17430). If it is not shown yet, refresh the catalog or search for the previous name **CloudPrediction**. As a fallback, add the GitHub repository `Hekert-NET/ha-cloudprediction` as a custom repository, category **Integration**.

### Manual installation

Download the desired [release](https://github.com/Hekert-NET/ha-cloudprediction/releases). Extract the folder `custom_components/cloudprediction` into your Home Assistant configuration directory so that `custom_components/cloudprediction/manifest.json` exists. Restart Home Assistant and add the integration as described above. HACS is recommended for updates.

## Configuration and coverage

When adding the integration:

1. Select the country from the live catalogue, then enter at least two characters of the town name.
2. Select the correct result. Towns with identical names are distinguished by municipality and stable location ID.
3. Repeat **Add integration** to monitor another town. Each location has its own sensor and can be added once.

No YAML, GPS coordinates, street address or API key is needed.

### Supported countries and places

The first live international catalogue (DWD model 29 December 2026 16:00 UTC) contains **53,533 locations in 22 countries**. Actual coverage can change as a fresh model is published; use the [live country catalogue](https://solar-irradiance.hekert.net/api/v1/countries) as the authoritative source. Coverage is geographically partial in some countries, not a promise of national coverage.

| Country | Locations at validation |
| --- | ---: |
| Austria (AT) | 3,073 |
| Belgium (BE) | 2,256 |
| Bosnia and Herzegovina (BA) | 111 |
| Croatia (HR) | 956 |
| Czechia (CZ) | 2,775 |
| Denmark (DK) | 522 |
| France (FR) | 12,810 |
| Germany (DE) | 12,056 |
| Hungary (HU) | 194 |
| Italy (IT) | 7,009 |
| Liechtenstein (LI) | 14 |
| Luxembourg (LU) | 235 |
| Monaco (MC) | 12 |
| Netherlands (NL) | 2,503 |
| Norway (NO) | 1 |
| Poland (PL) | 1,517 |
| San Marino (SM) | 15 |
| Slovakia (SK) | 424 |
| Slovenia (SI) | 602 |
| Sweden (SE) | 526 |
| Switzerland (CH) | 1,900 |
| United Kingdom (GB) | 4,022 |

Dutch IDs stay the same official BAG/PDOK towns and centroids (not individual addresses). International populated places use GeoNames cities500 (population over 500 or administrative seats through PPLA4), with stable namespaced GeoNames IDs and validated native DWD grid mapping. [Search Berlin](https://solar-irradiance.hekert.net/api/v1/locations?q=Berlin&country=DE) or [Amsterdam](https://solar-irradiance.hekert.net/api/v1/locations?q=Amsterdam&country=NL). GeoNames data is licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); see [GeoNames downloads](https://www.geonames.org/export/).

## Roof beta (pre-release, Netherlands only)

Install the `v0.6.0-beta.2` pre-release to test a named site with multiple roof planes. Existing town and standalone beta.1 entries are unchanged. In Add integration, select **Roof beta**, give the site a name (e.g. Home), then draw the first roof or select your existing beta.1 roof registrations to reuse their secure pairings. Add another roof from the site's **Add roof plane** subentry action; each plane uses its own secure map link. Per-plane status, power and energy plus a strictly complete site total are available. The total is unavailable when any required pane is missing a fresh matching forecast. No separate account, addon, shared token or manual roof code is needed. Old standalone roof registrations are kept intact; after checking the new site, you may disable the old entries if no dashboards or automations depend on them.

The server retrieves a small 0.5 m AHN DSM window around the roof (250 m margin), samples horizon angles and discards the raw file. The editor sends the roof polygon and configuration to the service; it stores the compact profile and coordinates, but not the entered street address. An automatically generated per-roof access capability prevents other clients from reading the roof. Roof forecasts use a nearest-town DWD weather grid, separate direct/diffuse components where available, solar position, horizon and panel settings. Until the first new DWD component run the diffuse split is explicitly estimated. Output remains an estimate, not actual PV production. No appliances are controlled. Processing status is visible before a forecast is available; allow up to an hour. The roof beta is experimental and may have queue/coverage limitations.

## How the forecast is produced

Home Assistant does not download the weather-model files or run a weather model. It contacts the centrally operated, read-only [Solar Irradiance Forecast service](https://solar-irradiance.hekert.net) over HTTPS.

1. The backend obtains native ICON-D2-RUC weather-model fields for **direct solar radiation on a horizontal surface** and **diffuse solar radiation**.
2. The model's accumulated time averages are converted to true averages for each 15-minute interval.
3. Direct and diffuse components are added to produce global horizontal irradiance (GHI). Even on an overcast day, diffuse radiation may be significant.
4. Each supported town is mapped to the nearest validated native model-grid point. The backend stores the processed numerical forecast in a central database and discards the raw weather files after processing.
5. Home Assistant retrieves a compact JSON forecast for the selected public town ID. It validates the location, timestamps, completeness and values, then exposes the current predicted quarter and the full forecast window.

A new service forecast can be issued every 15 minutes using the most recent complete model run. This does **not** mean DWD runs its model every quarter. The original model-run time is included in the source identifier.

### Irradiance vs. solar production

| Quantity | Unit | Meaning |
| --- | --- | --- |
| Irradiance (GHI) | W/m² | Mean incoming solar radiation on a horizontal surface |
| Irradiation | Wh/m² or kWh/m² | Radiation integrated over time |
| PV power | W or kW | Electrical power produced by your panels/inverter |
| PV energy | Wh or kWh | Electrical energy generated over time |

For example, a forecast of 400 W/m² for a full 15-minute interval corresponds to 100 Wh/m² of irradiation on a horizontal surface. It does **not** mean a 400 W solar panel produces 100 Wh.

To estimate installation-specific PV output, account for panel orientation, tilt, solar elevation and azimuth, shading, panel temperature, inverter limits, efficiency and local calibration. GHI is useful as an input to that model, or simply to rank expected sunny periods. It is not a substitute for measured PV generation.

## Entities and attributes

One sensor is created for each configured location, with the Home Assistant irradiance device class and unit `W/m²`.

The sensor's state is the predicted **mean irradiance for the current 15-minute interval**, not a live meter reading. The full forecast is available as an attribute.

| Attribute | Meaning |
| --- | --- |
| `location_id` | Stable public location identifier |
| `location` | Town name |
| `municipality` | Municipality of the selected town |
| `source` | Actual forecast provider and, for DWD, upstream model-run time |
| `source_url` | Link to the actual data source |
| `attribution` | Credit to the data provider and processing service |
| `issued_at` | Beginning of the service's forecast window (UTC) |
| `available_at` | When that forecast became available from the service (UTC) |
| `forecast` | List of 96 consecutive 15-minute forecast intervals (16 in the legacy format) |

Each `forecast` entry contains three fields:

```json
{
  "start": "2026-06-15T10:00:00+00:00",
  "end": "2026-06-15T10:15:00+00:00",
  "irradiance_w_m2": 425.5
}
```

This is an illustrative row, not a live prediction. Times are UTC; the start is inclusive and the end exclusive. The full window begins at `issued_at`, so some earliest rows may already have elapsed when Home Assistant receives it. Only use intervals overlapping the current time or the intended future period. Convert to local time when displaying or scheduling.

Explore the [live 24-hour API response](https://solar-irradiance.hekert.net/api/v1/solar/forecast?location_id=1546) (Dedemsvaart, public BAG location ID 1546). The separate [four-hour KNMI comparison response](https://cloudprediction.hekert.net/api/v1/solar/forecast-knmi?location_id=1546) remains available separately with the same JSON structure.

## Optional forecast card

Version 0.4.0 includes a native, theme-compatible Lovelace graph for the current and remaining quarter-hour forecast. It displays the current and peak predicted W/m², the local finish time, and individual quarters by pointing, tapping or using the keyboard. It uses the existing sensor attributes: no extra sensors, storage or API calls.

After installing/updating the integration and restarting Home Assistant, go to **Settings → Dashboards → ⋮ → Resources** as an administrator (enable Advanced mode in your profile if needed). Add a resource of type **JavaScript module** with URL:

`/cloudprediction/solar-irradiance-forecast-card.js`

Then add **Solar Irradiance Forecast** from the dashboard card picker, select your sensor, or add a Manual card:

```yaml
type: custom:solar-irradiance-forecast-card
entity: sensor.my_solar_irradiance_forecast
title: Solar irradiance
```

Replace the example entity ID with your actual installed forecast sensor ID. See [CARD.md](CARD.md) for YAML-managed resources and further details. The integration does not edit existing dashboards or add the resource automatically.

## Examples

The integration is intentionally read-only. You decide how it is used. Useful applications include:

- **Solar-aware energy planning:** identify favourable periods to charge an EV, heat water or run a dishwasher, and combine them with energy prices and deadlines.
- **Heat-pump planning:** use predicted solar radiation together with indoor temperature, heat demand, outdoor conditions and measured PV surplus.
- **Battery charging:** compare the forecast with expected household load and state of charge to decide whether to reserve storage capacity.
- **Shading and comfort:** anticipate brighter periods, while also checking the sun's position, indoor temperature and safety constraints.
- **Monitoring:** graph forecast irradiance alongside measured solar production, or compare successive forecasts against actual measurements.

All snippets below use the example entity ID `sensor.my_solar_irradiance_forecast`. Replace it with your own sensor's actual entity ID (find this under Settings → Devices & services → your configured location → Entities). Examples do not create or start any appliances.

### 1. Show the next quarters on a dashboard

Add a **[Markdown card](https://www.home-assistant.io/dashboards/markdown/)**, open its code editor and paste:

```yaml
type: markdown
title: Solar irradiance forecast
content: |
  {%- set entity = 'sensor.my_solar_irradiance_forecast' -%}
  {%- if has_value(entity) -%}
    {%- set ns = namespace(lines=[
      '**Current quarter:** ' ~ states(entity) ~ ' W/m²',
      '',
      '| Starts (local) | Forecast |',
      '| :--- | ---: |'
    ]) -%}
    {%- for row in state_attr(entity, 'forecast') or [] if as_timestamp(row.end) > as_timestamp(now()) -%}
      {%- if loop.index <= 12 -%}
        {%- set ns.lines = ns.lines + [
          '| ' ~ as_local(as_datetime(row.start)).strftime('%d %b %H:%M')
          ~ ' | ' ~ (row.irradiance_w_m2 | round(0)) ~ ' W/m² |'
        ] -%}
      {%- endif -%}
    {%- endfor -%}
    {{ ns.lines | join('\n') }}
  {%- else -%}
    Forecast temporarily unavailable.
  {%- endif -%}
```

The card shows the current forecast and up to 12 upcoming quarters (including the current one), in your configured local time zone. Unavailable data is displayed explicitly.

### 2. Calculate irradiation over the next two hours

Paste the following template into **Developer Tools / Tools → Template**. It integrates forecast radiation over the next two hours, including only the time remaining in the current quarter. The result is in Wh/m² and is `unknown` if any part of the window is missing or the entity is unavailable.

```jinja
{% set entity = 'sensor.my_solar_irradiance_forecast' %}
{% set t = as_timestamp(now()) %}
{% set stop = t + 7200 %}
{% set rows = state_attr(entity, 'forecast') or [] %}
{% set ns = namespace(energy=0, seconds=0) %}
{% if has_value(entity) %}
  {% for row in rows %}
    {% set lo = [as_timestamp(row.start), t] | max %}
    {% set hi = [as_timestamp(row.end), stop] | min %}
    {% if hi > lo %}
      {% set ns.seconds = ns.seconds + hi - lo %}
      {% set ns.energy = ns.energy + row.irradiance_w_m2 * (hi - lo) / 3600 %}
    {% endif %}
  {% endfor %}
{% endif %}
{{ ns.energy | round(1) if ns.seconds >= 7199.999 else 'unknown' }}
```

For example, 100 W/m² sustained for two hours equals 200 Wh/m². You can use this as a [Template Helper](https://www.home-assistant.io/integrations/template/) with unit `Wh/m²` or as a variable in your energy planner. It is a forecast, not a cumulative energy meter; do not assign a total-increasing state class or count it as measured PV energy.

### 3. Find the sunniest full hour within the next six hours

Paste this into the template editor to find four consecutive future quarters with the highest mean GHI:

```jinja
{% set entity = 'sensor.my_solar_irradiance_forecast' %}
{% set t = as_timestamp(now()) %}
{% set rows = state_attr(entity, 'forecast') or [] %}
{% set ns = namespace(start=none, mean=-1) %}
{% if has_value(entity) %}
  {% for i in range([0, (rows | length) - 3] | max) %}
    {% set start = as_timestamp(rows[i].start) %}
    {% set end = as_timestamp(rows[i+3].end) %}
    {% if start >= t and end <= t + 21600 %}
      {% set mean = (rows[i:i+4] | map(attribute='irradiance_w_m2') | sum) / 4 %}
      {% if mean > ns.mean %}
        {% set ns.start = start %}
        {% set ns.mean = mean %}
      {% endif %}
    {% endif %}
  {% endfor %}
{% endif %}
{% if ns.start is not none and ns.mean > 0 %}
  {{ ns.start | timestamp_custom('%d %b %H:%M', true) }}
  (mean {{ ns.mean | round(0) }} W/m²)
{% else %}
  No positive, complete forecast hour available in the next 6 hours.
{% endif %}
```

This ranks candidate times, but it does not guarantee that the brightest hour is the cheapest. An energy planner should compare tariffs, forecast PV output, existing household load, the appliance's energy profile and its latest acceptable finish time. Recalculate before starting, and avoid moving an already-running cycle.

### 4. Receive a solar advisory

Create an automation and use **Edit in YAML**. This example sends a persistent Home Assistant notification when the current-quarter forecast crosses 300 W/m² and remains above that level for five minutes. It does not switch equipment on.

```yaml
alias: Solar opportunity advisory
triggers:
  - trigger: numeric_state
    entity_id: sensor.my_solar_irradiance_forecast
    above: 300
    for: "00:05:00"
conditions:
  - condition: numeric_state
    entity_id: sensor.my_solar_irradiance_forecast
    above: 300
actions:
  - action: persistent_notification.create
    data:
      title: Solar opportunity
      message: >
        The predicted irradiance is
        {{ states('sensor.my_solar_irradiance_forecast') }} W/m².
        Check measured PV surplus before starting an appliance.
      notification_id: solar_opportunity
mode: single
```

The trigger responds to a crossing of the threshold, not every sunny reading. Adjust the threshold for your area and use case. For automatic equipment control, add actual meter readings, readiness checks, operating limits, deadlines, tariffs and fail-safe behaviour. Do not start a device solely because the forecast exceeds a threshold.

## Limitations and troubleshooting

- **Sensor reads 0 W/m²:** this is normal at night, and may also occur when the model predicts extremely low solar radiation. A forecast is not proof of actual sunlight; compare against real measurements.
- **Sensor is unavailable:** the service may be temporarily inaccessible, the response invalid, the current quarter missing, or the issue at least 60 minutes old. The integration does not turn missing data into zero. It retries on subsequent updates.
- **Only 16 quarters:** versions before 0.3.0 use the older KNMI dataset. Update via HACS and restart Home Assistant to use the 96-quarter DWD window. The integration still understands valid 16-quarter legacy responses.
- **My town is missing:** try another spelling or the municipality and consult the searchable catalogue. Only validated locations are selectable.
- **The forecast differs from my solar panels:** the model grid represents an area, not your exact roof. Nearby cloud changes, terrain, trees, buildings and panel geometry can produce significant differences. Validate against your own measurements before using this for automatic decisions.
- **Energy dashboard:** this integration provides irradiance in W/m², not a Home Assistant energy-production forecast provider or actual kWh meter. Use the sensor in dashboards, templates and automations; keep your regular measured-energy sensors.
- **Database storage:** the full forecast is stored as a sensor attribute. Recorder may retain each distinct issue and state change. If historical forecasts are not needed, consider [Recorder exclusions](https://www.home-assistant.io/integrations/recorder/) for this sensor only; it continues to work live. Exclusion also removes its future Recorder history, so keep it recorded if you want to measure forecast accuracy.

The sensor does not define a long-term statistics state class because it is a forecast rather than a measurement.

## Upgrading and removal

### Upgrading from CloudPrediction

This project was previously named CloudPrediction. Versions 0.2.0 and later display the new name; version 0.3.0 switches to the DWD-backed service and the 24-hour window.

Update the existing integration through HACS / Marketplace and restart Home Assistant. Existing configuration entries, unique IDs, sensor entity IDs, device names, dashboards and automation references are preserved. The technical domain `cloudprediction` remains unchanged. External clients of the original KNMI hostname may continue using it separately during the transition.

### Removing the integration

Remove the configured entries in Settings → Devices & services, uninstall via HACS, then restart Home Assistant. For manual installations remove only the integration's folder after removing its entries. No helpers or automations are created by the integration itself.

## Privacy, sources and license

The integration sends the town name you search for and the selected public location ID over HTTPS, along with ordinary connection metadata such as your IP address. It does not send your private Home Assistant address, GPS coordinates, entity states, device data, credentials or energy usage. The service uses public town centroids internally.

**Data attribution**

- [Deutscher Wetterdienst (DWD) ICON-D2-RUC Open Data](https://opendata.dwd.de/weather/nwp/v1/m/icon-d2-ruc/) — direct and diffuse radiation fields, processed into GHI by Solar Irradiance Forecast. [DWD terms and attribution](https://www.dwd.de/copyright).
- [KNMI surface_solar_irradiance 1.0](https://dataplatform.knmi.nl/dataset/surface-solar-irradiance-1-0) — legacy satellite-based forecast, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- [PDOK / BAG](https://www.pdok.nl/) — public Dutch town catalogue.

The integration source code and original brand icon are released under the [MIT license](LICENSE). Upstream data retain their own attribution and licensing terms.

## Support and development

This is an independent community integration by [Hekert-NET](https://github.com/Hekert-NET), not an official product of DWD, KNMI or Home Assistant.

- [Releases and changelog](https://github.com/Hekert-NET/ha-cloudprediction/releases)
- [Report an issue or request a feature](https://github.com/Hekert-NET/ha-cloudprediction/issues)

When reporting a problem, include the integration version, Home Assistant version, selected town, actual source, issue timestamp, observed behaviour and relevant redacted logs. Do not post private information.

Contributions are welcome. CI runs unit/API tests with synthetic fixtures, Hassfest and HACS validation. See [the workflow runs](https://github.com/Hekert-NET/ha-cloudprediction/actions). Live service checks are separate from CI.
