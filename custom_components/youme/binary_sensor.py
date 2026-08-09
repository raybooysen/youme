from __future__ import annotations

import logging
from datetime import timedelta

import aiohttp

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_API_KEY, CONF_PROXY_URL, DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=60)


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    config = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            YouMeProxyHealthSensor(config[CONF_PROXY_URL], config[CONF_API_KEY]),
            YouMeSystemStatusSensor(config[CONF_PROXY_URL], config[CONF_API_KEY]),
        ]
    )


class YouMeProxyHealthSensor(BinarySensorEntity):
    _attr_name = "YouMe Proxy"
    _attr_unique_id = "youme_proxy_health"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, proxy_url: str, api_key: str) -> None:
        self._proxy_url = proxy_url
        self._api_key = api_key
        self._attr_is_on = None

    async def async_update(self) -> None:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._proxy_url}/api/v1/doors",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    self._attr_is_on = resp.status == 200
        except (aiohttp.ClientError, TimeoutError):
            self._attr_is_on = False


class YouMeSystemStatusSensor(BinarySensorEntity):
    _attr_name = "YouMe System Status"
    _attr_unique_id = "youme_system_status"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, proxy_url: str, api_key: str) -> None:
        self._proxy_url = proxy_url
        self._api_key = api_key
        self._attr_is_on = None

    async def async_update(self) -> None:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self._proxy_url}/api/v1/status",
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    timeout=aiohttp.ClientTimeout(total=15),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        self._attr_is_on = data.get("flag", False) is True
                    else:
                        self._attr_is_on = False
        except (aiohttp.ClientError, TimeoutError):
            self._attr_is_on = False
