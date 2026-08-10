"""Setup and teardown behaviour for the YouMe config entry."""

from __future__ import annotations

import aiohttp
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.youme.const import DOMAIN
from custom_components.youme.coordinator import YouMeCoordinator

from .conftest import PROXY_URL


async def test_setup_retries_when_proxy_is_unreachable(
    hass: HomeAssistant, aioclient_mock, mock_config_entry: MockConfigEntry
) -> None:
    """A proxy that is not up yet must leave the entry retrying, not failed.

    This is the startup race: the proxy container and the HA container have no
    ordering between them, so HA can boot first. If setup gives up here, all four
    gate buttons vanish until someone reloads the integration by hand, taking both
    arrival automations with them.
    """
    aioclient_mock.get(f"{PROXY_URL}/api/v1/doors", exc=aiohttp.ClientError)
    aioclient_mock.get(f"{PROXY_URL}/api/v1/status", exc=aiohttp.ClientError)
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_stores_the_coordinator_on_the_entry(
    hass: HomeAssistant, mock_proxy, mock_config_entry: MockConfigEntry
) -> None:
    """Runtime state belongs on the entry, not in a hass.data side table."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert isinstance(mock_config_entry.runtime_data, YouMeCoordinator)
    assert DOMAIN not in hass.data


async def test_unload_removes_every_entity(
    hass: HomeAssistant, mock_proxy, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("button.youme_auto_swing_gate") is not None

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED
    # HA keeps a restored placeholder for registered entities after unload; what
    # matters is that the live entity is gone.
    state = hass.states.get("button.youme_auto_swing_gate")
    assert state.state == STATE_UNAVAILABLE
    assert state.attributes["restored"] is True


async def test_one_poll_serves_every_entity(
    hass: HomeAssistant, mock_proxy, mock_config_entry: MockConfigEntry
) -> None:
    """Six entities, two requests -- not one request per entity per poll.

    Each sensor used to build its own ClientSession on every poll, roughly 2,900
    throwaway sessions a day.
    """
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert len(mock_proxy.mock_calls) == 2
