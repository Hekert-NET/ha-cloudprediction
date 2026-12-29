# Changelog

## 0.4.0

- Select a country from the API’s current location catalogue before searching for a town, with query-only compatibility for older catalogues.
- Support international place identifiers without changing existing Dutch location identifiers, config entries, entity IDs or the forecast format.

## 0.3.0

- Switch the default API endpoint to `https://solar-irradiance.hekert.net`; the previous `https://cloudprediction.hekert.net` API remains available.
- Accept the new complete 96-quarter (24-hour) forecast by default, as well as the earlier 16-quarter (4-hour) response, without truncating the sensor's forecast attribute.
- Validate the entire window before publishing a state; invalid, missing, nonconsecutive or incorrect-length series are unavailable, including invalid data beyond the first four hours.
- Preserve the existing API paths and JSON fields, domain, unique IDs, entity IDs, timestamps, polling and stale handling.
- Add regression coverage for both window lengths and switching from KNMI to DWD and back.

## 0.2.0

- Rename the displayed HACS and Home Assistant integration to Solar Irradiance Forecast (formerly CloudPrediction). The technical domain, repository, API, device names and entity IDs remain unchanged.
- Show the actual upstream forecast source and dynamic attribution for DWD and KNMI.
- Compatible with the previous and new CloudPrediction API responses. No change to sensor identities, configuration entries, polling interval, availability checks or the 16-quarter data format.
- Document installation from the official HACS default catalog, upgrading, forecast window timing and the difference between global irradiance and measured PV power.
- Cover source/provider transitions in API and Home Assistant integration tests.

## 0.1.0

- Initial HACS release: Dutch BAG town selection, 16-quarter read-only irradiance sensor, input validation and stale/unavailable handling.
