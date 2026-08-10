"""Polling coordinator for the YouMe proxy."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_API_KEY, CONF_PROXY_URL, DOMAIN

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = timedelta(seconds=60)
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)


@dataclass(frozen=True)
class YouMeData:
    """Everything the entities need from one poll."""

    doors: list[dict[str, Any]] = field(default_factory=list)
    status_flag: bool = False


class YouMeCoordinator(DataUpdateCoordinator[YouMeData]):
    """Fetch the door list and upstream service status on one schedule."""

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=UPDATE_INTERVAL,
            # YouMeData is a frozen dataclass, so __eq__ lets the coordinator skip
            # dispatching an update when nothing actually changed.
            always_update=False,
        )
        self.proxy_url: str = config_entry.data[CONF_PROXY_URL]
        self.api_key: str = config_entry.data[CONF_API_KEY]
        # Never build a ClientSession inside an integration; HA owns this one and
        # closes it on shutdown.
        self._session = async_get_clientsession(hass)

    @property
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key}"}

    async def _async_update_data(self) -> YouMeData:
        """Poll the proxy.

        aiohttp.ClientError and TimeoutError are caught by DataUpdateCoordinator
        itself, so they do not need handling here.
        """
        doors = await self._get("/api/v1/doors")
        status = await self._get("/api/v1/status")
        return YouMeData(
            doors=list(doors) if isinstance(doors, list) else [],
            status_flag=isinstance(status, dict) and status.get("flag") is True,
        )

    async def _get(self, path: str) -> Any:
        async with self._session.get(
            f"{self.proxy_url}{path}", headers=self._headers, timeout=REQUEST_TIMEOUT
        ) as resp:
            if resp.status in (401, 403):
                # Cancels further polling and starts the reauth flow.
                raise ConfigEntryAuthFailed(
                    f"Proxy rejected the API key for {path} ({resp.status})"
                )
            if resp.status != 200:
                raise UpdateFailed(f"GET {path} returned HTTP {resp.status}")
            return await resp.json()

    async def async_unlock(self, door_id: int) -> None:
        """Unlock a door. Raises aiohttp/UpdateFailed style errors to the caller."""
        async with self._session.post(
            f"{self.proxy_url}/api/v1/doors/{door_id}/unlock",
            headers=self._headers,
            timeout=aiohttp.ClientTimeout(total=30),
        ) as resp:
            body = await resp.text()
            if resp.status != 200:
                raise UpdateFailed(
                    f"Unlock of door {door_id} returned HTTP {resp.status}: {body}"
                )
