# Changelog

## 0.2.0

- Rename the displayed HACS and Home Assistant integration to Solar Irradiance Forecast (formerly CloudPrediction). The technical domain, repository, API, device names and entity IDs remain unchanged.
- Show the actual upstream forecast source and dynamic attribution for DWD and KNMI.
- Compatible with the previous and new CloudPrediction API responses. No change to sensor identities, configuration entries, polling interval, availability checks or the 16-quarter data format.
- Document installation from the official HACS default catalog, upgrading, forecast window timing and the difference between global irradiance and measured PV power.
- Cover source/provider transitions in API and Home Assistant integration tests.

## 0.1.0

- Initial HACS release: Dutch BAG town selection, 16-quarter read-only irradiance sensor, input validation and stale/unavailable handling.
