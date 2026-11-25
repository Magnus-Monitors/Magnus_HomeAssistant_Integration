"""The bundled automation blueprint loads and fires as described."""

from collections.abc import Callable
import copy
from pathlib import Path
import shutil
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest

from custom_components.magnus_monitors.const import SCAN_INTERVAL
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from . import setup_integration

BLUEPRINT = (
    Path(__file__).parents[3] / "blueprints/automation/magnus_monitors/tank_level_alert.yaml"
)


async def _poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def _setup_automation(hass: HomeAssistant, include_alert: bool) -> list[ServiceCall]:
    dest = Path(hass.config.path("blueprints/automation/magnus_monitors"))
    await hass.async_add_executor_job(lambda: dest.mkdir(parents=True, exist_ok=True))
    await hass.async_add_executor_job(shutil.copy, BLUEPRINT, dest)
    calls = async_mock_service(hass, "test", "notify")
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {
                    "path": "magnus_monitors/tank_level_alert.yaml",
                    "input": {
                        "level_sensor": "sensor.10w30_level",
                        "threshold": 40,
                        "include_magnus_alert": include_alert,
                        "alert_actions": [
                            {
                                "action": "test.notify",
                                "data": {
                                    "message": "{{ tank_name }} {{ tank_level }} {{ reason }}"
                                },
                            }
                        ],
                    },
                }
            }
        },
    )
    await hass.async_block_till_done()
    return calls


def _tank0(tanks: list[dict[str, Any]], level: float, alert: bool) -> list[dict[str, Any]]:
    tanks = copy.deepcopy(tanks)
    tanks[0]["reading"]["percent"] = level
    tanks[0]["state"] = {"SYS_EVENT_THRESHOLD_ALERT": {"enabled": alert}} if alert else []
    return tanks


async def test_fires_once_below_threshold(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    tanks_json: list[dict[str, Any]],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Crossing below the threshold fires once; further drops do not."""
    await setup_integration(hass, config_entry)
    calls = await _setup_automation(hass, include_alert=False)

    mock_api(_tank0(tanks_json, 35, alert=False))
    await _poll(hass, freezer)
    assert [c.data["message"] for c in calls] == ["10W30 35.0 threshold"]

    mock_api(_tank0(tanks_json, 30, alert=True))
    await _poll(hass, freezer)
    assert len(calls) == 1


@pytest.mark.parametrize(("include_alert", "expected"), [(True, 1), (False, 0)])
async def test_magnus_alert(
    hass: HomeAssistant,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    tanks_json: list[dict[str, Any]],
    freezer: FrozenDateTimeFactory,
    include_alert: bool,
    expected: int,
) -> None:
    """The Magnus low-level alert fires only when enabled."""
    await setup_integration(hass, config_entry)
    calls = await _setup_automation(hass, include_alert=include_alert)

    mock_api(_tank0(tanks_json, 45, alert=True))
    await _poll(hass, freezer)
    assert len(calls) == expected
    if expected:
        assert calls[0].data["message"] == "10W30 45.0 magnus_alert"
