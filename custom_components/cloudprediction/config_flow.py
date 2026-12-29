"""Config flow with search followed by a disambiguated town dropdown."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import CloudPredictionClient, CloudPredictionError, Country, Location
from .const import CONF_COUNTRY, CONF_LOCATION_ID, CONF_LOCATION_NAME, CONF_MUNICIPALITY, CONF_QUERY, DOMAIN


class CloudPredictionConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Do not use the installation's home coordinates; search a town explicitly."""

    VERSION = 1

    def __init__(self) -> None:
        self._locations: tuple[Location, ...] = ()
        self._countries: tuple[Country, ...] | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Search for towns using the server's actual country catalogue."""
        errors: dict[str, str] = {}
        client = CloudPredictionClient(async_get_clientsession(self.hass))
        if self._countries is None:
            try:
                self._countries = await client.countries()
            except CloudPredictionError:
                # Older servers have no countries endpoint. The original
                # query-only setup remains usable in that case.
                self._countries = ()
        if user_input is not None:
            query = user_input[CONF_QUERY].strip()
            if len(query) < 2:
                errors[CONF_QUERY] = "invalid_query"
            else:
                country = user_input.get(CONF_COUNTRY)
                try:
                    if self._countries and country not in {item.code for item in self._countries}:
                        raise CloudPredictionError("Country not in catalogue")
                    self._locations = await client.locations(query, country=country or None)
                except CloudPredictionError:
                    errors["base"] = "cannot_connect"
                else:
                    if self._locations:
                        return await self.async_step_location()
                    errors["base"] = "no_locations"
        fields: dict[Any, Any] = {}
        if self._countries:
            default_country = next(
                (item.code for item in self._countries if item.code == "NL"),
                self._countries[0].code,
            )
            fields[vol.Required(CONF_COUNTRY, default=default_country)] = SelectSelector(
                SelectSelectorConfig(
                    options=[
                        SelectOptionDict(value=item.code, label=f"{item.name} ({item.code})")
                        for item in sorted(self._countries, key=lambda country: country.name)
                    ],
                    mode=SelectSelectorMode.DROPDOWN,
                )
            )
        fields[vol.Required(CONF_QUERY)] = vol.All(str, vol.Length(min=2, max=100))
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(fields),
            errors=errors,
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Select exactly one stable location ID, even when names are duplicated."""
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
