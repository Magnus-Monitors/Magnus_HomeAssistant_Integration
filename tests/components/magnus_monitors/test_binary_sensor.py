"""Binary sensor tests."""

from collections.abc import Callable

import pytest
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry, snapshot_platform

from . import setup_integration


@pytest.fixture
def platforms() -> list[Platform]:
    """Load only the binary sensor platform."""
    return [Platform.BINARY_SENSOR]


async def test_binary_sensors(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Snapshot the low-level sensors; 5W30 has an open Magnus alert."""
    await setup_integration(hass, config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, config_entry.entry_id)
    assert hass.states.get("binary_sensor.5w30_low_level").state == "on"
    assert hass.states.get("binary_sensor.10w30_low_level").state == "off"
    assert hass.states.get("binary_sensor.garage_low_level").state == "off"
