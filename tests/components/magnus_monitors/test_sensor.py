"""Sensor tests."""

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
    """Load only the sensor platform."""
    return [Platform.SENSOR]


async def test_sensors(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """Snapshot every sensor for the two 2G tanks and the HAWKi tank."""
    await setup_integration(hass, config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, config_entry.entry_id)


async def test_values(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """Spot-check derived values against the Magnus app."""
    await setup_integration(hass, config_entry)
    assert float(hass.states.get("sensor.5w30_days_to_empty").state) == pytest.approx(12.31, 0.01)
    assert float(hass.states.get("sensor.5w30_oil_to_fill").state) == pytest.approx(3803.58)
    assert hass.states.get("sensor.5w30_usage_rate").attributes["unit_of_measurement"] == "L/d"
    # 3.6 V on a 2G device is 81 %, not 360 %.
    assert float(hass.states.get("sensor.10w30_battery").state) == pytest.approx(81.1)
    # HAWKi reports a 0-1 fraction.
    assert float(hass.states.get("sensor.garage_battery").state) == pytest.approx(83.0)
    assert hass.states.get("sensor.10w30_last_reading").state == "2026-11-13T11:02:59+00:00"


async def test_missing_values_create_no_entity(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """A tank with no usage data gets no usage or days-to-empty sensor."""
    await setup_integration(hass, config_entry)
    assert hass.states.get("sensor.garage_level") is not None
    assert hass.states.get("sensor.garage_usage_rate") is None
    assert hass.states.get("sensor.garage_days_to_empty") is None


async def test_no_extra_attributes(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """Entities expose only Home Assistant's standard attributes."""
    await setup_integration(hass, config_entry)
    allowed = {
        "state_class",
        "unit_of_measurement",
        "device_class",
        "friendly_name",
        "icon",
    }
    for state in hass.states.async_all("sensor"):
        assert set(state.attributes) <= allowed, state.entity_id
