"""Unlock behaviour.

These tests exercise the proxy mock only. No test in this suite is capable of
reaching the real proxy, which is the point: a real press opens a real gate.
"""

from __future__ import annotations

import aiohttp
import pytest
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import API_KEY, PROXY_URL

GATE = "button.youme_auto_swing_gate"
UNLOCK_URL = f"{PROXY_URL}/api/v1/doors/30053/unlock"


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, mock_proxy, mock_config_entry: MockConfigEntry
) -> MockConfigEntry:
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED
    return mock_config_entry


async def _press(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: GATE}, blocking=True
    )


async def test_press_posts_once_to_the_door_specific_unlock_endpoint(
    hass: HomeAssistant, mock_proxy, loaded_entry: MockConfigEntry
) -> None:
    mock_proxy.post(UNLOCK_URL, json={"code": 0, "msg": "Success"})

    await _press(hass)

    posts = [c for c in mock_proxy.mock_calls if c[0] == "POST"]
    assert len(posts) == 1
    assert str(posts[0][1]) == UNLOCK_URL
    assert posts[0][3]["Authorization"] == f"Bearer {API_KEY}"


async def test_press_raises_when_the_proxy_rejects_the_unlock(
    hass: HomeAssistant, mock_proxy, loaded_entry: MockConfigEntry
) -> None:
    """A gate that did not open must not report success.

    Previously this path only wrote a log line, so the UI showed the press as
    having worked while the gate stayed shut.
    """
    mock_proxy.post(UNLOCK_URL, status=502, text="upstream down")

    with pytest.raises(HomeAssistantError, match="Auto Swing Gate"):
        await _press(hass)


async def test_press_raises_when_the_proxy_is_unreachable(
    hass: HomeAssistant, mock_proxy, loaded_entry: MockConfigEntry
) -> None:
    """The transport error was previously not caught at all."""
    mock_proxy.post(UNLOCK_URL, exc=aiohttp.ClientError)

    with pytest.raises(HomeAssistantError, match="Auto Swing Gate"):
        await _press(hass)
