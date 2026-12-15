"""Config flow for Mill Gen 3 Local."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MillAuthError, MillConnectionError, MillError, MillLocalApi
from .const import CONF_API_KEY, DOMAIN

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Optional(CONF_API_KEY, default=""): str,
    }
)


class MillGen3ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow."""

    VERSION = 1

    async def _validate(self, host: str, api_key: str | None) -> dict[str, Any]:
        api = MillLocalApi(host, async_get_clientsession(self.hass, verify_ssl=False), api_key)
        return await api.get_status()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            api_key = user_input.get(CONF_API_KEY) or None
            try:
                status = await self._validate(host, api_key)
            except MillAuthError:
                errors["base"] = "invalid_auth"
            except MillConnectionError:
                errors["base"] = "cannot_connect"
            except MillError:
                errors["base"] = "unknown"
            else:
                mac = (status.get("mac_address") or host).lower()
                await self.async_set_unique_id(mac)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                title = status.get("custom_name") or status.get("name") or host
                return self.async_create_entry(
                    title=title, data={CONF_HOST: host, CONF_API_KEY: api_key}
                )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            api_key = user_input.get(CONF_API_KEY) or None
            try:
                await self._validate(entry.data[CONF_HOST], api_key)
            except MillAuthError:
                errors["base"] = "invalid_auth"
            except MillError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: api_key}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Optional(CONF_API_KEY, default=""): str}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            api_key = user_input.get(CONF_API_KEY) or None
            try:
                await self._validate(host, api_key)
            except MillAuthError:
                errors["base"] = "invalid_auth"
            except MillError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host, CONF_API_KEY: api_key}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                SCHEMA, user_input or {CONF_HOST: entry.data[CONF_HOST]}
            ),
            errors=errors,
        )
