"""Refill event tests."""

from collections.abc import Callable
import copy
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from syrupy.assertion import SnapshotAssertion

from custom_components.magnus_monitors.const import SCAN_INTERVAL
from homeassistant.const import STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    snapshot_platform,
)

from . import setup_integration

ENTITY = "event.10w30_refill"


@pytest.fixture
def platforms() -> list[Platform]:
    """Load only the event platform."""
    return [Platform.EVENT]


def _with_level(tanks: list[dict[str, Any]], level: float) -> list[dict[str, Any]]:
    tanks = copy.deepcopy(tanks)
    tanks[0]["reading"]["percent"] = level
    return tanks


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_event_entities(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
) -> None:
    """One refill event per tank, idle at start."""
    await setup_integration(hass, config_entry)
    await snapshot_platform(hass, entity_registry, snapshot, config_entry.entry_id)


@pytest.mark.parametrize(
    ("new_level", "fires"),
    [(59.85, True), (95.0, True), (59.0, False), (49.85, False), (30.0, False)],
)
async def test_refill(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    tanks_json: list[dict[str, Any]],
    freezer: FrozenDateTimeFactory,
    new_level: float,
    fires: bool,
) -> None:
    """Fires on a rise of 10 points or more from 49.85 %, not on smaller rises or drops."""
    await setup_integration(hass, config_entry)
    assert hass.states.get(ENTITY).state == STATE_UNKNOWN

    mock_api(_with_level(tanks_json, new_level))
    await _poll(hass, freezer)
    state = hass.states.get(ENTITY)
    if fires:
        assert state.state != STATE_UNKNOWN
        assert state.attributes["event_type"] == "refilled"
        assert state.attributes["previous_level"] == 49.85
        assert state.attributes["new_level"] == new_level
    else:
        assert state.state == STATE_UNKNOWN


async def test_refill_compares_consecutive_readings(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    tanks_json: list[dict[str, Any]],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A drop then a rise compares with the reading just before the rise."""
    await setup_integration(hass, config_entry)
    mock_api(_with_level(tanks_json, 20))
    await _poll(hass, freezer)
    mock_api(_with_level(tanks_json, 45))
    await _poll(hass, freezer)
    state = hass.states.get(ENTITY)
    assert state.attributes["previous_level"] == 20
    assert state.attributes["new_level"] == 45
