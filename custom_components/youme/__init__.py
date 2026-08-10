from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN, HUB_NAME, MANUFACTURER
from .coordinator import YouMeCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON]

type YouMeConfigEntry = ConfigEntry[YouMeCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: YouMeConfigEntry) -> bool:
    coordinator = YouMeCoordinator(hass, entry)
    # Raises ConfigEntryNotReady if the proxy is not answering yet, so HA retries
    # with backoff instead of leaving the entry loaded but empty.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # Register the hub up front rather than relying on the binary_sensor platform
    # winning the race against the button platform. Each gate declares via_device
    # against this, and a via_device pointing at a device that does not exist yet
    # is silently dropped.
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        name=HUB_NAME,
        manufacturer=MANUFACTURER,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: YouMeConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
