"""Config, reauth and reconfigure flows."""

from __future__ import annotations

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.youme.const import CONF_API_KEY, CONF_PROXY_URL, DOMAIN

from .conftest import API_KEY, DOORS_PAYLOAD, PROXY_URL, STATUS_PAYLOAD


@pytest.fixture
def healthy_proxy(aioclient_mock):
    aioclient_mock.get(f"{PROXY_URL}/healthz", text="ok")
    aioclient_mock.get(f"{PROXY_URL}/api/v1/doors", json=DOORS_PAYLOAD)
    aioclient_mock.get(f"{PROXY_URL}/api/v1/status", json=STATUS_PAYLOAD)
    return aioclient_mock


async def test_user_flow_creates_the_entry(
    hass: HomeAssistant, healthy_proxy
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PROXY_URL: PROXY_URL, CONF_API_KEY: API_KEY},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_PROXY_URL: PROXY_URL, CONF_API_KEY: API_KEY}


async def test_user_flow_reports_invalid_auth(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(f"{PROXY_URL}/healthz", text="ok")
    aioclient_mock.get(f"{PROXY_URL}/api/v1/doors", status=401)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PROXY_URL: PROXY_URL, CONF_API_KEY: "wrong"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_reports_cannot_connect(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(f"{PROXY_URL}/healthz", exc=aiohttp.ClientError)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PROXY_URL: PROXY_URL, CONF_API_KEY: API_KEY}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_reauth_updates_the_key_without_recreating_the_entry(
    hass: HomeAssistant, healthy_proxy, mock_config_entry: MockConfigEntry
) -> None:
    """A rotated API key must not cost the six entity registry entries.

    Deleting and re-adding the integration would regenerate every entity and
    break both arrival automations, so reauth has to edit the existing entry in
    place.
    """
    mock_config_entry.add_to_hass(hass)
    entry_id = mock_config_entry.entry_id

    result = await mock_config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_KEY: "rotated-key"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert mock_config_entry.entry_id == entry_id
    assert mock_config_entry.data[CONF_API_KEY] == "rotated-key"
    assert mock_config_entry.data[CONF_PROXY_URL] == PROXY_URL


async def test_reconfigure_updates_the_proxy_url_in_place(
    hass: HomeAssistant, aioclient_mock, mock_config_entry: MockConfigEntry
) -> None:
    """Moving the proxy must not orphan the entities either."""
    moved = "http://proxy-two.test:7777"
    aioclient_mock.get(f"{moved}/healthz", text="ok")
    aioclient_mock.get(f"{moved}/api/v1/doors", json=DOORS_PAYLOAD)
    aioclient_mock.get(f"{moved}/api/v1/status", json=STATUS_PAYLOAD)

    mock_config_entry.add_to_hass(hass)
    entry_id = mock_config_entry.entry_id

    result = await mock_config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PROXY_URL: moved, CONF_API_KEY: API_KEY}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.entry_id == entry_id
    assert mock_config_entry.data[CONF_PROXY_URL] == moved


async def test_duplicate_proxy_is_rejected(
    hass: HomeAssistant, healthy_proxy, mock_config_entry: MockConfigEntry
) -> None:
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PROXY_URL: PROXY_URL, CONF_API_KEY: API_KEY}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_auth_failure_during_polling_starts_a_reauth_flow(
    hass: HomeAssistant, aioclient_mock, mock_config_entry: MockConfigEntry
) -> None:
    """A 401 from the proxy should ask the user for a new key, not just retry."""
    aioclient_mock.get(f"{PROXY_URL}/api/v1/doors", status=401)
    aioclient_mock.get(f"{PROXY_URL}/api/v1/status", status=401)
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [config_entries.SOURCE_REAUTH]
