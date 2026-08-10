"""The frozen identifiers that live automations depend on.

Two automations on stack-zero press `button.youme_auto_swing_gate` to open a real
gate. Changing a unique_id orphans its registry entry and creates a replacement
with a `_2` suffix, which breaks those automations silently. These tests exist to
make that failure loud.
"""

from __future__ import annotations

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.youme.const import DOMAIN

# entity_id -> unique_id, exactly as recorded in core.entity_registry on stack-zero.
FROZEN_ENTITIES = {
    "button.youme_side_gate": "youme_30052",
    "button.youme_auto_swing_gate": "youme_30053",
    "button.youme_left_side_gate": "youme_30287",
    "button.youme_right_side_gate": "youme_30288",
    "binary_sensor.youme_proxy": "youme_proxy_health",
    "binary_sensor.youme_system_status": "youme_system_status",
}


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant, mock_proxy, mock_config_entry: MockConfigEntry
) -> MockConfigEntry:
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.LOADED
    return mock_config_entry


async def test_all_six_entities_keep_their_identifiers(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    registry = er.async_get(hass)
    entries = er.async_entries_for_config_entry(registry, loaded_entry.entry_id)

    assert {e.entity_id: e.unique_id for e in entries} == FROZEN_ENTITIES


async def test_no_entity_id_gained_a_dedup_suffix(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    registry = er.async_get(hass)
    entries = er.async_entries_for_config_entry(registry, loaded_entry.entry_id)

    assert len(entries) == len(FROZEN_ENTITIES)
    assert [e.entity_id for e in entries if e.entity_id.endswith("_2")] == []


async def test_every_entity_is_attached_to_a_device(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Previously all six had device_id: null, so none could be given an area."""
    registry = er.async_get(hass)
    entries = er.async_entries_for_config_entry(registry, loaded_entry.entry_id)

    assert entries
    assert all(e.device_id is not None for e in entries)


async def test_each_gate_is_its_own_device_linked_to_the_hub(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    devices = dr.async_entries_for_config_entry(
        dr.async_get(hass), loaded_entry.entry_id
    )
    by_name = {d.name: d for d in devices}

    hub = by_name["YouMe"]
    assert hub.identifiers == {(DOMAIN, loaded_entry.entry_id)}

    gates = ["Side Gate", "Auto Swing Gate", "Left Side Gate", "Right Side Gate"]
    assert set(gates) <= set(by_name)
    for gate in gates:
        assert by_name[gate].via_device_id == hub.id


async def test_gate_friendly_names_are_unchanged_by_has_entity_name(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Device-name-only buttons must render exactly as they did before.

    Setting _attr_name to anything other than None here would silently rewrite
    every dashboard card and voice phrase.
    """
    state = hass.states.get("button.youme_auto_swing_gate")

    assert state is not None
    assert state.attributes["friendly_name"] == "Auto Swing Gate"


async def test_hub_sensor_names_resolve_through_translations(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    """Device name + translated entity name.

    "System status" is sentence case per HA convention -- a deliberate one-character
    change from the old "System Status". If a translation key ever fails to resolve
    the name silently becomes None, so assert on it.
    """
    assert (
        hass.states.get("binary_sensor.youme_proxy").attributes["friendly_name"]
        == "YouMe Proxy"
    )
    assert (
        hass.states.get("binary_sensor.youme_system_status").attributes["friendly_name"]
        == "YouMe System status"
    )
