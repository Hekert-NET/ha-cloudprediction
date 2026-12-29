# Optional Lovelace forecast card

The card is shipped with Solar Irradiance Forecast and reads the existing sensor's attributes. It does not create another sensor, call the network, or record extra data. You may configure one card per town.

1. Install/update Solar Irradiance Forecast via HACS and restart Home Assistant as usual for an integration update. Configure the integration for your town.
2. As a Home Assistant administrator, open **Settings → Dashboards → ⋮ → Resources** (Advanced mode must be enabled in your user profile). Add **JavaScript module** with URL:

   `/cloudprediction/solar-irradiance-forecast-card.js`

   This URL is served by the integration, not copied into `/config/www`. The module is optional; the integration does not add resources or edit dashboards automatically.
3. Edit a dashboard, add a card and search for **Solar Irradiance Forecast**. Select the corresponding forecast sensor, or add a Manual card:

   ```yaml
   type: custom:solar-irradiance-forecast-card
   entity: sensor.my_solar_irradiance_forecast
   title: Solar irradiance
   ```

Replace the example entity ID with your actual installed forecast sensor ID (the entity picker lists available irradiance forecast sensors). For YAML-managed resources use:

```yaml
lovelace:
  resources:
    - url: /cloudprediction/solar-irradiance-forecast-card.js
      type: module
```

The chart plots only the remaining/current 15-minute intervals of a complete 96-quarter or older 16-quarter forecast; the first quarter starts at the current time in the display. Move over or tap the graph, or use the keyboard-accessible slider, to inspect each quarter. Times follow Home Assistant's configured time zone, including daylight saving time. The issued timestamp and source identify the forecast issue. A value of 0 W/m² is valid (e.g. at night); unavailable, stale or invalid results display an explanatory message rather than a false zero. The chart estimates global horizontal solar irradiation intensity, not actual PV output or power.
