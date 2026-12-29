"""Config flow with search followed by a disambiguated town dropdown."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.helpers.update_coordinator import UpdateFailed
from .roof_beta import CONF_ROOF_ID, CONF_ROOF_TOKEN, CONF_ROOF_NAME, fetch_roof

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import CloudPredictionClient, CloudPredictionError, Location
from .const import CONF_LOCATION_ID, CONF_LOCATION_NAME, CONF_MUNICIPALITY, CONF_QUERY, DOMAIN


class CloudPredictionConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Do not use the installation's home coordinates; search a town explicitly."""

    VERSION = 1

    def __init__(self) -> None:
        self._locations: tuple[Location, ...] = ()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Search for Dutch towns."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("roof_beta"):
                return await self.async_step_roof_beta()
            query = user_input.get(CONF_QUERY, "").strip()
            if len(query) < 2:
                errors[CONF_QUERY] = "invalid_query"
            else:
                client = CloudPredictionClient(async_get_clientsession(self.hass))
                try:
                    self._locations = await client.locations(query)
                except CloudPredictionError:
                    errors["base"] = "cannot_connect"
                else:
                    if self._locations:
                        return await self.async_step_location()
                    errors["base"] = "no_locations"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Optional(CONF_QUERY): vol.All(str, vol.Length(max=100)), vol.Optional("roof_beta", default=False): bool}),
            errors=errors,
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Select exactly one stable BAG location, even when names are duplicated."""
        errors: dict[str, str] = {}
        if not self._locations:
            return await self.async_step_user()
        if user_input is not None:
            location = next(
                (loc for loc in self._locations if loc.id == user_input[CONF_LOCATION_ID]),
                None,
            )
            if location is None:
                errors[CONF_LOCATION_ID] = "invalid_location"
            else:
                await self.async_set_unique_id(location.id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"{location.name} ({location.municipality})",
                    data={
                        CONF_LOCATION_ID: location.id,
                        CONF_LOCATION_NAME: location.name,
                        CONF_MUNICIPALITY: location.municipality,
                    },
                )
        return self.async_show_form(
            step_id="location",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCATION_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=loc.id, label=loc.label)
                                for loc in self._locations
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_roof_beta(self, user_input: dict[str, Any] | None = None):
        """Use a roof ID created in the private server-side map editor."""
        errors = {}
        if user_input is not None:
            try:
                roof_id = int(user_input[CONF_ROOF_ID])
                token = user_input[CONF_ROOF_TOKEN].strip()
                data = await fetch_roof(async_get_clientsession(self.hass), roof_id, token)
            except (ValueError, UpdateFailed):
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"roof_{roof_id}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=data["name"], data={CONF_ROOF_ID:roof_id,CONF_ROOF_TOKEN:token,CONF_ROOF_NAME:data["name"]})
        from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
        return self.async_show_form(step_id="roof_beta", data_schema=vol.Schema({
            vol.Required(CONF_ROOF_ID):vol.All(vol.Coerce(int),vol.Range(min=1)),
            vol.Required(CONF_ROOF_TOKEN):TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}),errors=errors)
