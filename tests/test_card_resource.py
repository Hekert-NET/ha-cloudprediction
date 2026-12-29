"""Test the actual static Lovelace resource route, not a mock HTTP registration."""
from homeassistant.setup import async_setup_component

from custom_components.cloudprediction import CARD_URL
from custom_components.cloudprediction.const import DOMAIN


async def test_card_module_is_served_once(hass, hass_client):
    assert await async_setup_component(hass, "http", {})
    assert await async_setup_component(hass, DOMAIN, {})
    # Setting up the integration twice must not register the same route twice.
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_client()
    response = await client.get(CARD_URL)
    assert response.status == 200
    assert response.content_type in ("text/javascript", "application/javascript")
    body = await response.text()
    assert "solar-irradiance-forecast-card" in body
    assert "forecastView" in body
    # The static route exposes only the intended JS file, not package contents.
    response = await client.get("/cloudprediction/manifest.json")
    assert response.status == 404
