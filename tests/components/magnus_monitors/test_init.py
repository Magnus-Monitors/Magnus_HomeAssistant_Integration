"""Setup, unload, polling and device lifecycle tests."""

from collections.abc import Callable
from typing import Any

from aiohttp import ClientError
from freezegun.api import FrozenDateTimeFactory
import pytest

from custom_components.magnus_monitors.const import SCAN_INTERVAL
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from . import setup_integration
from .conftest import DOMAIN


async def test_setup_and_unload(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """The entry loads, creates one device per tank, and unloads."""
    await setup_integration(hass, config_entry)
    assert config_entry.state is ConfigEntryState.LOADED
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), config_entry.entry_id)
    assert sorted(d.name for d in devices) == ["10W30", "5W30", "Garage"]
    assert all(d.manufacturer == "Magnus Monitors" for d in devices)
    assert all(d.model is None and d.serial_number is None for d in devices)

    await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    "response",
    [{"status": 500}, {"exc": ClientError()}, {"status": 404}],
)
async def test_first_refresh_failure(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    response: dict[str, Any],
) -> None:
    """A failed first refresh retries setup later (ConfigEntryNotReady)."""
    mock_api(**response)
    await setup_integration(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_auth_failure_at_setup_starts_reauth(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """A 401 during setup fails the entry and starts reauth."""
    mock_api(status=401)
    await setup_integration(hass, config_entry)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


async def test_auth_failure_while_polling_starts_reauth(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A 401 on a later poll starts reauth."""
    await setup_integration(hass, config_entry)
    mock_api(status=403)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


async def test_unavailable_and_recovery(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Entities go unavailable on a failed poll and come back after."""
    await setup_integration(hass, config_entry)
    assert hass.states.get("sensor.10w30_level").state == "49.85"

    mock_api(status=502)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.10w30_level").state == STATE_UNAVAILABLE

    mock_api()
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.10w30_level").state == "49.85"


async def test_new_tank_added_without_reload(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    tanks_json: list[dict[str, Any]],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A tank that appears on the account gets entities on the next poll."""
    mock_api(tanks_json[:1])
    await setup_integration(hass, config_entry)
    assert hass.states.get("sensor.5w30_level") is None

    mock_api(tanks_json)
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.5w30_level").state == "25.42"
    assert hass.states.get("binary_sensor.5w30_low_level").state == "on"
    assert config_entry.state is ConfigEntryState.LOADED


async def test_removed_tank_device_deleted(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    tanks_json: list[dict[str, Any]],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A tank that leaves the account loses its device and entities."""
    await setup_integration(hass, config_entry)
    device_registry = dr.async_get(hass)
    assert device_registry.async_get_device({(DOMAIN, "D4E5F6")})

    mock_api([t for t in tanks_json if t["id"] != "D4E5F6"])
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert device_registry.async_get_device({(DOMAIN, "D4E5F6")}) is None
    assert hass.states.get("sensor.5w30_level") is None
    assert device_registry.async_get_device({(DOMAIN, "A1B2C3")})


async def test_remove_device_only_when_stale(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
) -> None:
    """Users can delete a device by hand only if its tank is gone."""
    assert await async_setup_component(hass, "config", {})
    await setup_integration(hass, config_entry)
    device_registry = dr.async_get(hass)
    live = device_registry.async_get_device({(DOMAIN, "A1B2C3")})
    stale = device_registry.async_get_or_create(
        config_entry_id=config_entry.entry_id, identifiers={(DOMAIN, "ZZZZZZ")}
    )
    client = await hass_ws_client(hass)
    for device, expected in ((live, False), (stale, True)):
        response = await client.remove_device(device.id, config_entry.entry_id)
        assert response["success"] is expected
