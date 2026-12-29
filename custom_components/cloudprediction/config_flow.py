"""Config flow with search followed by a disambiguated town dropdown."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.helpers.update_coordinator import UpdateFailed
from .roof_beta import CONF_ROOF_ID, CONF_ROOF_TOKEN, CONF_ROOF_NAME, EDITOR_URL, fetch_roof, pair_request

from homeassistant import config_entries
from homeassistant.core import callback
from uuid import uuid4
from .roof_site import CONF_ROOF_SITE, SUBENTRY_ROOF, MAX_ROOFS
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
        self._pair_code: str | None = None
        self._country: str | None = None
        self._site_name: str | None = None

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Select a country before showing its available forecast modes."""
        client = CloudPredictionClient(async_get_clientsession(self.hass))
        if self._countries is None:
            try:
                self._countries = await client.countries()
            except CloudPredictionError:
                self._countries = ()
        if not self._countries:
            # Older API: town search still works, but no beta offer without confirmed NL selection.
            return await self.async_step_search()
        errors = {}
        if user_input is not None:
            country = user_input.get(CONF_COUNTRY)
            if country in {item.code for item in self._countries}:
                self._country = country
                return await self.async_step_search()
            errors["base"] = "cannot_connect"
        default_country = next((item.code for item in self._countries if item.code == "NL"), self._countries[0].code)
        return self.async_show_form(step_id="user", data_schema=vol.Schema({
            vol.Required(CONF_COUNTRY, default=default_country): SelectSelector(SelectSelectorConfig(
                options=[SelectOptionDict(value=item.code, label=f"{item.name} ({item.code})") for item in sorted(self._countries,key=lambda item:item.name)],mode=SelectSelectorMode.DROPDOWN))}),errors=errors)

    async def async_step_search(self, user_input: dict[str, Any] | None = None):
        """Offer AHN roof mode only after Netherlands has been selected."""
        errors = {}
        if user_input is not None:
            if self._country == "NL" and user_input.get("roof_beta"):
                return await self.async_step_roof_site()
            query = user_input.get(CONF_QUERY, "").strip()
            if len(query) < 2:
                errors[CONF_QUERY] = "invalid_query"
            else:
                client = CloudPredictionClient(async_get_clientsession(self.hass))
                try:
                    self._locations = await client.locations(query,country=self._country)
                except CloudPredictionError:
                    errors["base"] = "cannot_connect"
                else:
                    if self._locations:
                        return await self.async_step_location()
                    errors["base"] = "no_locations"
        fields = {}
        if self._country == "NL":
            fields[vol.Optional(CONF_QUERY)] = vol.All(str,vol.Length(max=100))
            fields[vol.Optional("roof_beta",default=False)] = bool
        else:
            fields[vol.Required(CONF_QUERY)] = vol.All(str,vol.Length(min=2,max=100))
        return self.async_show_form(step_id="search",data_schema=vol.Schema(fields),errors=errors)

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Select exactly one stable location ID, even when names are duplicated."""
        errors: dict[str, str] = {}
        if not self._locations:
            return await self.async_step_search()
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

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry):
        return {SUBENTRY_ROOF: RoofSubentryFlow} if config_entry.data.get(CONF_ROOF_SITE) else {}

    def _existing_roofs(self):
        return {entry.entry_id: entry for entry in self.hass.config_entries.async_entries(DOMAIN)
                if CONF_ROOF_ID in entry.data and CONF_ROOF_TOKEN in entry.data}

    async def async_step_roof_site(self, user_input: dict[str, Any] | None = None):
        """One named site, optionally reuse existing beta registrations without deleting them."""
        existing = self._existing_roofs()
        errors = {}
        if user_input is not None:
            self._site_name = user_input["site_name"].strip()
            selected = user_input.get("existing_roofs", [])
            if not self._site_name:
                errors["site_name"] = "invalid_site_name"
            elif len(selected) != len(set(selected)) or len(selected) > MAX_ROOFS or any(key not in existing for key in selected):
                errors["base"] = "invalid_roof_selection"
            elif selected:
                roofs = [dict(existing[key].data) for key in selected]
                if len({r[CONF_ROOF_ID] for r in roofs}) != len(roofs):
                    errors["base"] = "invalid_roof_selection"
                else:
                    try:
                        for roof in roofs:
                            await fetch_roof(async_get_clientsession(self.hass), roof[CONF_ROOF_ID], roof[CONF_ROOF_TOKEN])
                    except UpdateFailed:
                        errors["base"] = "cannot_connect"
                    else:
                        return await self._create_site(roofs)
            else:
                return await self.async_step_roof_beta()
        fields = {vol.Required("site_name"): vol.All(str, vol.Length(min=1, max=80))}
        if existing:
            fields[vol.Optional("existing_roofs")] = SelectSelector(SelectSelectorConfig(
                options=[SelectOptionDict(value=key, label=entry.title) for key, entry in existing.items()],
                multiple=True, mode=SelectSelectorMode.LIST))
        return self.async_show_form(step_id="roof_site", data_schema=vol.Schema(fields), errors=errors)

    async def _create_site(self, roofs):
        await self.async_set_unique_id(f"site_{uuid4()}")
        return self.async_create_entry(title=self._site_name, data={CONF_ROOF_SITE: True},
            subentries=[{"title": r[CONF_ROOF_NAME], "subentry_type": SUBENTRY_ROOF,
                         "unique_id": str(r[CONF_ROOF_ID]), "data": r} for r in roofs])

    async def async_step_roof_beta(self, user_input: dict[str, Any] | None = None):
        """Create a private per-roof pairing; user draws a roof, no copied secret."""
        session = async_get_clientsession(self.hass)
        errors = {}
        if self._pair_code is None:
            try:
                self._pair_code = (await pair_request(session))["pair_code"]
            except UpdateFailed:
                return self.async_abort(reason="roof_beta_unavailable")
        elif user_input is not None:
            try:
                pair = await pair_request(session, self._pair_code)
                if pair["status"] == "pending":
                    errors["base"] = "roof_pending"
                else:
                    roof_id = pair["roof_id"]
                    data = await fetch_roof(session, roof_id, self._pair_code)
                    return await self._create_site([{CONF_ROOF_ID: roof_id, CONF_ROOF_TOKEN: self._pair_code, CONF_ROOF_NAME: data["name"]}])
            except UpdateFailed:
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="roof_beta", data_schema=vol.Schema({}), errors=errors,
            description_placeholders={"roof_editor":f"{EDITOR_URL}#pair={self._pair_code}"})


class RoofSubentryFlow(config_entries.ConfigSubentryFlow):
    """Add another independently paired roof to the same site."""

    def __init__(self):
        self._pair_code = None

    async def async_step_user(self, user_input=None):
        entry = self._get_entry()
        if len(entry.get_subentries_of_type(SUBENTRY_ROOF)) >= MAX_ROOFS:
            return self.async_abort(reason="too_many_roofs")
        session = async_get_clientsession(self.hass)
        errors = {}
        if self._pair_code is None:
            try:
                self._pair_code = (await pair_request(session))["pair_code"]
            except UpdateFailed:
                return self.async_abort(reason="roof_beta_unavailable")
        elif user_input is not None:
            try:
                pair = await pair_request(session, self._pair_code)
                if pair["status"] == "pending":
                    errors["base"] = "roof_pending"
                else:
                    roof_id = pair["roof_id"]
                    if any(s.data[CONF_ROOF_ID] == roof_id for s in entry.get_subentries_of_type(SUBENTRY_ROOF)):
                        return self.async_abort(reason="already_configured")
                    roof = await fetch_roof(session, roof_id, self._pair_code)
                    return self.async_create_entry(title=roof["name"], data={
                        CONF_ROOF_ID:roof_id, CONF_ROOF_TOKEN:self._pair_code, CONF_ROOF_NAME:roof["name"]},
                        unique_id=str(roof_id))
            except UpdateFailed:
                errors["base"] = "cannot_connect"
        return self.async_show_form(step_id="user", data_schema=vol.Schema({}), errors=errors,
            description_placeholders={"roof_editor":f"{EDITOR_URL}#pair={self._pair_code}"})
