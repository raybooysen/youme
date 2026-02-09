from __future__ import annotations

import logging
import re

import aiohttp

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_API_KEY, CONF_PROXY_URL, DOMAIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    config = hass.data[DOMAIN][entry.entry_id]
    proxy_url = config[CONF_PROXY_URL]
    api_key = config[CONF_API_KEY]

    async with aiohttp.ClientSession() as session:
        async with session.get(
            f"{proxy_url}/api/v1/doors",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=aiohttp.ClientTimeout(total=15),
        ) as resp:
            doors = await resp.json()

    entities = [
        YouMeDoorButton(proxy_url, api_key, door, entry.entry_id) for door in doors
    ]
    async_add_entities(entities)


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


class YouMeDoorButton(ButtonEntity):
    _attr_icon = "mdi:gate"

    def __init__(
        self, proxy_url: str, api_key: str, door: dict, entry_id: str
    ) -> None:
        self._proxy_url = proxy_url
        self._api_key = api_key
        self._door_id = door["doorId"]
        self._attr_name = door["displayName"]
        self._attr_unique_id = f"youme_{self._door_id}"
        self.entity_id = f"button.youme_{_slugify(door['displayName'])}"

    async def async_press(self) -> None:
        _LOGGER.info("Unlocking door %s (%d)", self._attr_name, self._door_id)
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{self._proxy_url}/api/v1/doors/{self._door_id}/unlock",
                headers={"Authorization": f"Bearer {self._api_key}"},
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                result = await resp.json()
                if resp.status != 200:
                    _LOGGER.error(
                        "Failed to unlock door %d: %s", self._door_id, result
                    )
                else:
                    _LOGGER.info("Door %d unlocked successfully", self._door_id)
