from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import CONF_API_KEY, CONF_PROXY_URL, DOMAIN

HEALTH_TIMEOUT = aiohttp.ClientTimeout(total=10)
AUTH_TIMEOUT = aiohttp.ClientTimeout(total=15)

_API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PROXY_URL): str,
        vol.Required(CONF_API_KEY): _API_KEY_SELECTOR,
    }
)

STEP_REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_API_KEY): _API_KEY_SELECTOR})


class YouMeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _async_validate(self, proxy_url: str, api_key: str) -> dict[str, str]:
        """Check connectivity, then auth. Returns form errors, empty if fine."""
        session = async_get_clientsession(self.hass)
        try:
            async with session.get(
                f"{proxy_url}/healthz", timeout=HEALTH_TIMEOUT
            ) as resp:
                if resp.status != 200:
                    return {"base": "cannot_connect"}

            async with session.get(
                f"{proxy_url}/api/v1/doors",
                headers={"Authorization": f"Bearer {api_key}"},
                timeout=AUTH_TIMEOUT,
            ) as resp:
                if resp.status in (401, 403):
                    return {"base": "invalid_auth"}
                if resp.status != 200:
                    return {"base": "cannot_connect"}
        except (aiohttp.ClientError, TimeoutError):
            return {"base": "cannot_connect"}
        return {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            proxy_url = user_input[CONF_PROXY_URL].rstrip("/")
            api_key = user_input[CONF_API_KEY]
            errors = await self._async_validate(proxy_url, api_key)

            if not errors:
                await self.async_set_unique_id(proxy_url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="YouMe",
                    data={CONF_PROXY_URL: proxy_url, CONF_API_KEY: api_key},
                )

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Triggered by ConfigEntryAuthFailed when the proxy rejects the key."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            errors = await self._async_validate(
                entry.data[CONF_PROXY_URL], user_input[CONF_API_KEY]
            )
            if not errors:
                # Updates the existing entry in place. Deleting and re-adding
                # would regenerate all six entities and break the automations
                # that reference them.
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_API_KEY: user_input[CONF_API_KEY]}
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_REAUTH_SCHEMA,
            description_placeholders={"proxy_url": entry.data[CONF_PROXY_URL]},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Move the proxy or rotate the key without recreating the entry."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            proxy_url = user_input[CONF_PROXY_URL].rstrip("/")
            api_key = user_input[CONF_API_KEY]
            errors = await self._async_validate(proxy_url, api_key)

            if not errors:
                # The unique_id is the proxy URL, so it has to move with it.
                await self.async_set_unique_id(proxy_url)
                self._abort_if_unique_id_configured()
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=proxy_url,
                    data_updates={
                        CONF_PROXY_URL: proxy_url,
                        CONF_API_KEY: api_key,
                    },
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_SCHEMA, {CONF_PROXY_URL: entry.data[CONF_PROXY_URL]}
            ),
            errors=errors,
        )
