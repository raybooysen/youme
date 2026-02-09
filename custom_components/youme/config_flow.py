from __future__ import annotations

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import CONF_API_KEY, CONF_PROXY_URL, DOMAIN


class YouMeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(
        self, user_input: dict | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            proxy_url = user_input[CONF_PROXY_URL].rstrip("/")
            api_key = user_input[CONF_API_KEY]

            try:
                async with aiohttp.ClientSession() as session:
                    # Test connectivity.
                    async with session.get(
                        f"{proxy_url}/healthz", timeout=aiohttp.ClientTimeout(total=10)
                    ) as resp:
                        if resp.status != 200:
                            errors["base"] = "cannot_connect"

                    if not errors:
                        # Test auth.
                        async with session.get(
                            f"{proxy_url}/api/v1/doors",
                            headers={"Authorization": f"Bearer {api_key}"},
                            timeout=aiohttp.ClientTimeout(total=15),
                        ) as resp:
                            if resp.status == 401 or resp.status == 403:
                                errors["base"] = "invalid_auth"
                            elif resp.status != 200:
                                errors["base"] = "cannot_connect"
            except (aiohttp.ClientError, TimeoutError):
                errors["base"] = "cannot_connect"

            if not errors:
                await self.async_set_unique_id(proxy_url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title="YouMe",
                    data={CONF_PROXY_URL: proxy_url, CONF_API_KEY: api_key},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PROXY_URL): str,
                    vol.Required(CONF_API_KEY): str,
                }
            ),
            errors=errors,
        )
