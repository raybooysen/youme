"""Shared fixtures for the YouMe integration tests."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.youme.const import CONF_API_KEY, CONF_PROXY_URL, DOMAIN

pytest_plugins = "pytest_homeassistant_custom_component"

PROXY_URL = "http://proxy.test:7777"
API_KEY = "test-api-key"

# Mirrors the live payload from GET /api/v1/doors on stack-zero, including the
# real doorIds the production entity registry is keyed on.
DOORS_PAYLOAD = [
    {"doorId": 30052, "displayName": "Side Gate", "doorType": 2},
    {"doorId": 30053, "displayName": "Auto Swing Gate", "doorType": 2},
    {"doorId": 30287, "displayName": "Left Side Gate", "doorType": 3},
    {"doorId": 30288, "displayName": "Right Side Gate", "doorType": 3},
]

STATUS_PAYLOAD = {"code": 0, "flag": True, "msg": "Success"}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/youme for every test."""
    yield


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """A config entry matching the shape created by the config flow."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="YouMe",
        unique_id=PROXY_URL,
        data={CONF_PROXY_URL: PROXY_URL, CONF_API_KEY: API_KEY},
    )


@pytest.fixture
def mock_proxy(aioclient_mock):
    """A healthy proxy answering both polled endpoints."""
    aioclient_mock.get(f"{PROXY_URL}/api/v1/doors", json=DOORS_PAYLOAD)
    aioclient_mock.get(f"{PROXY_URL}/api/v1/status", json=STATUS_PAYLOAD)
    return aioclient_mock
