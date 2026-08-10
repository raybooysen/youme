from __future__ import annotations

import logging
import re
from typing import Any

import aiohttp
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity, UpdateFailed

from . import YouMeConfigEntry
from .const import DOMAIN, MANUFACTURER
from .coordinator import YouMeCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: YouMeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create one button per door.

    The door list comes from the coordinator's first refresh, which already ran in
    async_setup_entry. There is deliberately no HTTP call here: the previous
    unguarded fetch meant a proxy that was still starting took every gate button
    down with no retry.
    """
    coordinator = entry.runtime_data
    async_add_entities(
        YouMeDoorButton(coordinator, door) for door in coordinator.data.doors
    )


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


class YouMeDoorButton(CoordinatorEntity[YouMeCoordinator], ButtonEntity):
    """Unlock button for a single gate."""

    _attr_icon = "mdi:gate"
    _attr_has_entity_name = True
    # Device-name-only: the friendly name stays exactly the gate's displayName.
    # Setting this to anything else renames every dashboard card and voice phrase.
    _attr_name = None

    def __init__(self, coordinator: YouMeCoordinator, door: dict[str, Any]) -> None:
        super().__init__(coordinator)
        self._door_id: int = door["doorId"]
        self._door_name: str = door["displayName"]
        self._attr_unique_id = f"youme_{self._door_id}"
        # Only applied when the registry entry is first created. Kept so a fresh
        # install still gets the youme_ prefix documented in the README; existing
        # installs keep whatever the registry already holds.
        self.entity_id = f"button.youme_{_slugify(self._door_name)}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"door_{self._door_id}")},
            name=self._door_name,
            manufacturer=MANUFACTURER,
            via_device=(DOMAIN, coordinator.config_entry.entry_id),
        )

    async def async_press(self) -> None:
        _LOGGER.info("Unlocking door %s (%d)", self._door_name, self._door_id)
        try:
            await self.coordinator.async_unlock(self._door_id)
        except (aiohttp.ClientError, TimeoutError, UpdateFailed) as err:
            # Surface the failure in the UI. Logging alone made a failed unlock
            # look like it had worked.
            raise HomeAssistantError(
                f"Failed to unlock {self._door_name}: {err}"
            ) from err
        _LOGGER.info("Door %d unlocked successfully", self._door_id)
