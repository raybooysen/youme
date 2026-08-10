from __future__ import annotations

import logging

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import YouMeConfigEntry
from .const import DOMAIN, HUB_NAME, MANUFACTURER
from .coordinator import YouMeCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YouMeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        [
            YouMeProxyHealthSensor(coordinator),
            YouMeSystemStatusSensor(coordinator),
        ]
    )


class YouMeHubSensor(CoordinatorEntity[YouMeCoordinator], BinarySensorEntity):
    """Base for the two sensors that describe the service rather than a gate."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: YouMeCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.config_entry.entry_id)},
            name=HUB_NAME,
            manufacturer=MANUFACTURER,
        )

    @property
    def available(self) -> bool:
        """Always available. This is deliberate, and it is not a bug.

        CoordinatorEntity would make these sensors unavailable exactly when the
        coordinator cannot reach the proxy -- which is the moment they exist to
        report. An unavailable sensor carries no signal; `off` does. Reporting the
        outage IS the job of these two entities, so they must outlive it.

        Do not "fix" this to match the buttons, which correctly go unavailable.
        """
        return True


class YouMeProxyHealthSensor(YouMeHubSensor):
    """Whether the local youme-proxy is answering."""

    _attr_unique_id = "youme_proxy_health"
    _attr_translation_key = "proxy"

    @property
    def is_on(self) -> bool:
        return self.coordinator.last_update_success


class YouMeSystemStatusSensor(YouMeHubSensor):
    """Whether the upstream Eazable service reports itself healthy."""

    _attr_unique_id = "youme_system_status"
    _attr_translation_key = "system_status"

    @property
    def is_on(self) -> bool:
        if not self.coordinator.last_update_success or self.coordinator.data is None:
            return False
        return self.coordinator.data.status_flag
