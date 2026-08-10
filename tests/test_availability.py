"""How each entity behaves when the proxy stops answering mid-life.

The two entity families deliberately behave differently, and the difference is the
whole point of the health sensors.
"""

from __future__ import annotations

import aiohttp
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.youme.coordinator import UPDATE_INTERVAL

from .conftest import DOORS_PAYLOAD, PROXY_URL, STATUS_PAYLOAD


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, mock_proxy, mock_config_entry: MockConfigEntry
) -> MockConfigEntry:
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED
    return mock_config_entry


async def _advance_one_poll(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + UPDATE_INTERVAL)
    await hass.async_block_till_done()


async def test_button_goes_unavailable_when_the_proxy_dies(
    hass: HomeAssistant, mock_proxy, loaded_entry: MockConfigEntry
) -> None:
    """A press that cannot possibly reach the gate must not look pressable."""
    assert hass.states.get("button.youme_auto_swing_gate").state != STATE_UNAVAILABLE

    mock_proxy.clear_requests()
    mock_proxy.get(f"{PROXY_URL}/api/v1/doors", exc=aiohttp.ClientError)
    mock_proxy.get(f"{PROXY_URL}/api/v1/status", exc=aiohttp.ClientError)
    await _advance_one_poll(hass)

    assert hass.states.get("button.youme_auto_swing_gate").state == STATE_UNAVAILABLE


async def test_proxy_sensor_reports_off_rather_than_unavailable(
    hass: HomeAssistant, mock_proxy, loaded_entry: MockConfigEntry
) -> None:
    """The regression this guards against is subtle and total.

    If this sensor inherited CoordinatorEntity availability it would go
    unavailable at precisely the moment it is supposed to be reporting `off`,
    and any automation or alert watching for the outage would never fire.
    """
    assert hass.states.get("binary_sensor.youme_proxy").state == STATE_ON

    mock_proxy.clear_requests()
    mock_proxy.get(f"{PROXY_URL}/api/v1/doors", exc=aiohttp.ClientError)
    mock_proxy.get(f"{PROXY_URL}/api/v1/status", exc=aiohttp.ClientError)
    await _advance_one_poll(hass)

    assert hass.states.get("binary_sensor.youme_proxy").state == STATE_OFF


async def test_everything_recovers_without_a_manual_reload(
    hass: HomeAssistant, mock_proxy, loaded_entry: MockConfigEntry
) -> None:
    """The acceptance criterion for this whole change.

    Stop the proxy, watch the buttons go unavailable, start it again, and confirm
    they come back on their own. Previously a proxy outage at the wrong moment
    required someone to reload the integration by hand.
    """
    mock_proxy.clear_requests()
    mock_proxy.get(f"{PROXY_URL}/api/v1/doors", exc=aiohttp.ClientError)
    mock_proxy.get(f"{PROXY_URL}/api/v1/status", exc=aiohttp.ClientError)
    await _advance_one_poll(hass)
    assert hass.states.get("button.youme_auto_swing_gate").state == STATE_UNAVAILABLE

    mock_proxy.clear_requests()
    mock_proxy.get(f"{PROXY_URL}/api/v1/doors", json=DOORS_PAYLOAD)
    mock_proxy.get(f"{PROXY_URL}/api/v1/status", json=STATUS_PAYLOAD)
    await _advance_one_poll(hass)

    assert hass.states.get("button.youme_auto_swing_gate").state != STATE_UNAVAILABLE
    assert hass.states.get("binary_sensor.youme_proxy").state == STATE_ON


async def test_system_status_sensor_reports_off_when_upstream_is_unhealthy(
    hass: HomeAssistant, mock_proxy, loaded_entry: MockConfigEntry
) -> None:
    """A reachable proxy reporting an unhealthy upstream is off, not unavailable."""
    assert hass.states.get("binary_sensor.youme_system_status").state == STATE_ON

    mock_proxy.clear_requests()
    mock_proxy.get(f"{PROXY_URL}/api/v1/doors", json=[])
    mock_proxy.get(f"{PROXY_URL}/api/v1/status", json={**STATUS_PAYLOAD, "flag": False})
    await _advance_one_poll(hass)

    state = hass.states.get("binary_sensor.youme_system_status")
    assert state.state == STATE_OFF
