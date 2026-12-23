"""History import into the Level and Volume sensors' statistics."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
import logging
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
import pytest

from custom_components.magnus_monitors.api.const import API_BASE_URL, API_URL
from custom_components.magnus_monitors.history import QUANTITIES
from homeassistant.components.recorder import Recorder, get_instance
from homeassistant.components.recorder.statistics import get_metadata, statistics_during_period
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
    do_adhoc_statistics,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import setup_integration

LEVEL_A = "sensor.10w30_level"
VOLUME_A = "sensor.10w30_volume"
LEVEL_G = "sensor.garage_level"
VOLUME_G = "sensor.garage_volume"
SETUP = datetime(2026, 11, 13, 12, 30, tzinfo=dt_util.UTC)

# 10W30 (A1B2C3, capacity 4950 L): daily rows for three August days. The API's
# local days are in Europe/Dublin (UTC+1 in summer), so each row lands at 11:00 UTC.
HISTORY_A = {
    "tank_id": "A1B2C3",
    "timezone": "Europe/Dublin",
    "source": "daily",
    "days": [
        {"date": "2026-08-24", "end_pct": 60.0, "min_pct": 58.0, "max_pct": 62.0, "topup": False},
        {"date": "2026-08-25", "end_pct": 50.0, "topup": False},
        {"date": "2026-08-26", "end_pct": 40.0, "topup": False},
    ],
}
HISTORY_EMPTY = {"tank_id": "D4E5F6", "timezone": "Europe/Dublin", "source": "daily", "days": []}
# Garage (G7H8I9) has no capacity. Its November days are noon UTC (Dublin is on
# UTC in winter): 11-12 is before the sensor existed, 11-13 falls in the hour
# the sensor was created, which is the recorder's to compile.
HISTORY_G = {
    "tank_id": "G7H8I9",
    "timezone": "Europe/Dublin",
    "source": "daily",
    "days": [
        {"date": "2026-11-12", "end_pct": 47.0, "min_pct": 45.0, "max_pct": 50.0, "topup": False},
        {"date": "2026-11-13", "end_pct": 1.0, "topup": False},
    ],
}


def _url(tank_id: str) -> str:
    return f"{API_BASE_URL}/tanks/{tank_id}/history"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    recorder_mock: Recorder, enable_custom_integrations: None
) -> None:
    """Start the recorder before hass, then load custom_components/ (overrides conftest)."""


@pytest.fixture
def tanks_json(tanks_json: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """5W30: no Volume sensor. Garage: no capacity, so no volume history."""
    tanks_json[1]["volume_l"] = None
    tanks_json[2]["capacity_l"] = None
    return tanks_json


@pytest.fixture
def mock_history(
    aioclient_mock: AiohttpClientMocker, tanks_json: list[dict[str, Any]]
) -> Callable[..., None]:
    """Serve the tank list and per-tank history; call to change it."""

    def respond(
        tanks: list[dict[str, Any]] | None = None, *, history_a: Any = None, status: int = 200
    ) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.get(API_URL, json={"tanks": tanks_json if tanks is None else tanks})
        aioclient_mock.get(
            _url("A1B2C3"), json=HISTORY_A if history_a is None else history_a, status=status
        )
        aioclient_mock.get(_url("D4E5F6"), json=HISTORY_EMPTY)
        aioclient_mock.get(_url("G7H8I9"), json=HISTORY_G)

    respond()
    return respond


def _history_urls(aioclient_mock: AiohttpClientMocker) -> list[str]:
    return sorted(
        str(call[1].with_query(None))
        for call in aioclient_mock.mock_calls
        if "/history" in call[1].path
    )


def _warnings(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [
        r.getMessage()
        for r in caplog.records
        if r.levelno >= logging.WARNING and "history" in r.getMessage()
    ]


async def _settle(hass: HomeAssistant) -> None:
    await hass.async_block_till_done(wait_background_tasks=True)
    await async_wait_recording_done(hass)


async def _compile_hour(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, hour: datetime
) -> None:
    """Let the recorder compile the sensors' statistics for one hour."""
    freezer.move_to(hour + timedelta(hours=1, minutes=1))
    do_adhoc_statistics(hass, start=hour + timedelta(minutes=55))
    await async_wait_recording_done(hass)


async def _update(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await entry.runtime_data.async_refresh()
    await _settle(hass)


async def _stats(hass: HomeAssistant, *ids: str) -> dict[str, list[tuple[str, float, ...]]]:
    await async_wait_recording_done(hass)
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        datetime(2026, 1, 1, tzinfo=dt_util.UTC),
        None,
        set(ids),
        "hour",
        None,
        {"mean", "min", "max"},
    )
    return {
        stat_id: [
            (
                dt_util.utc_from_timestamp(r["start"]).strftime("%m-%d %H"),
                round(r["mean"], 2),
                round(r["min"], 2),
                round(r["max"], 2),
            )
            for r in rows.get(stat_id, [])
        ]
        for stat_id in ids
    }


@pytest.fixture
async def imported(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_history: Callable[..., None],
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> AiohttpClientMocker:
    """Set up, let the recorder compile the first hour, and import."""
    freezer.move_to(SETUP)
    await setup_integration(hass, config_entry)
    await _settle(hass)
    assert _history_urls(aioclient_mock) == []  # no sensor statistics yet

    await _compile_hour(hass, freezer, SETUP.replace(minute=0))
    mock_history()
    await _update(hass, config_entry)
    return aioclient_mock


async def test_import(hass: HomeAssistant, imported: AiohttpClientMocker) -> None:
    """Each tank is imported into its sensors' statistics before their first hour."""
    assert _history_urls(imported) == [_url("A1B2C3"), _url("D4E5F6"), _url("G7H8I9")]
    assert await _stats(hass, LEVEL_A, VOLUME_A, LEVEL_G, VOLUME_G) == {
        LEVEL_A: [
            ("08-24 11", 60.0, 58.0, 62.0),  # the day's closing, lowest and highest level
            ("08-25 11", 50.0, 50.0, 50.0),  # no range given: the closing level
            ("08-26 11", 40.0, 40.0, 40.0),
            ("11-13 12", 49.85, 49.85, 49.85),  # compiled by the recorder
        ],
        VOLUME_A: [
            ("08-24 11", 2970.0, 2871.0, 3069.0),
            ("08-25 11", 2475.0, 2475.0, 2475.0),
            ("08-26 11", 1980.0, 1980.0, 1980.0),
            ("11-13 12", 2467.58, 2467.58, 2467.58),
        ],
        LEVEL_G: [
            ("11-12 12", 47.0, 45.0, 50.0),
            ("11-13 12", 63.5, 63.5, 63.5),  # the 11-13 row is not imported
        ],
        VOLUME_G: [("11-13 12", 571.5, 571.5, 571.5)],  # no capacity, no volume history
    }


async def test_import_runs_once_per_tank(
    hass: HomeAssistant,
    imported: AiohttpClientMocker,
    mock_history: Callable[..., None],
    config_entry: MockConfigEntry,
) -> None:
    """Tank updates and restarts do not import imported tanks again."""
    mock_history()
    await _update(hass, config_entry)
    assert _history_urls(imported) == []

    mock_history()
    await hass.config_entries.async_reload(config_entry.entry_id)
    await _settle(hass)
    # Sensors with statistics before their first hour are skipped; D4E5F6 had none.
    assert _history_urls(imported) == [_url("D4E5F6")]


async def test_tank_added_later(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_history: Callable[..., None],
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    tanks_json: list[dict[str, Any]],
) -> None:
    """A tank that joins the account is imported once its sensors have statistics."""
    freezer.move_to(SETUP)
    mock_history(tanks_json[1:])
    await setup_integration(hass, config_entry)
    await _compile_hour(hass, freezer, SETUP.replace(minute=0))
    mock_history(tanks_json[1:])
    await _update(hass, config_entry)

    mock_history()
    await _update(hass, config_entry)  # 13:01: 10W30 joins
    assert _history_urls(aioclient_mock) == []

    await _compile_hour(hass, freezer, SETUP.replace(hour=13, minute=0))
    mock_history()
    await _update(hass, config_entry)
    assert _history_urls(aioclient_mock) == [_url("A1B2C3")]
    assert [row[0] for row in (await _stats(hass, LEVEL_A))[LEVEL_A]] == [
        "08-24 11",
        "08-25 11",
        "08-26 11",
        "11-13 13",
    ]


async def test_waits_for_a_removed_sensor(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_history: Callable[..., None],
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A tank whose Level sensor is missing from the registry is not imported yet."""
    freezer.move_to(SETUP)
    await setup_integration(hass, config_entry)
    await _compile_hour(hass, freezer, SETUP.replace(minute=0))
    er.async_get(hass).async_remove(LEVEL_A)
    mock_history()
    await _update(hass, config_entry)
    assert _url("A1B2C3") not in _history_urls(aioclient_mock)


async def test_converts_to_the_sensor_unit(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_history: Callable[..., None],
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Volume history is converted to the unit the sensor's statistics are kept in."""
    freezer.move_to(SETUP)
    registry = er.async_get(hass)
    entry = registry.async_get_or_create(
        "sensor", "magnus_monitors", "A1B2C3_volume", suggested_object_id="10w30_volume"
    )
    registry.async_update_entity_options(entry.entity_id, "sensor", {"unit_of_measurement": "m³"})
    await setup_integration(hass, config_entry)
    await _settle(hass)
    await _compile_hour(hass, freezer, SETUP.replace(minute=0))
    await _update(hass, config_entry)
    metadata = await get_instance(hass).async_add_executor_job(
        lambda: get_metadata(hass, statistic_ids={VOLUME_A})
    )
    assert metadata[VOLUME_A][1]["unit_of_measurement"] == "m³"
    assert [row[1] for row in (await _stats(hass, VOLUME_A))[VOLUME_A]] == [
        2.97,
        2.48,
        1.98,
        2.47,
    ]


async def test_skips_unconvertible_unit(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_history: Callable[..., None],
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A sensor whose statistics use a unit the history cannot convert to is left alone."""
    freezer.move_to(SETUP)
    await setup_integration(hass, config_entry)
    await _compile_hour(hass, freezer, SETUP.replace(minute=0))
    level = replace(QUANTITIES[0], unit="gal")  # % cannot become gal
    with patch("custom_components.magnus_monitors.history.QUANTITIES", (level,)):
        await _update(hass, config_entry)
    assert len((await _stats(hass, LEVEL_A))[LEVEL_A]) == 1


async def test_auth_error_starts_reauth(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_history: Callable[..., None],
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A rejected token during history import starts reauth."""
    freezer.move_to(SETUP)
    await setup_integration(hass, config_entry)
    await _compile_hour(hass, freezer, SETUP.replace(minute=0))
    mock_history(status=401)
    await _update(hass, config_entry)
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [SOURCE_REAUTH]


async def test_error_is_logged_and_retried(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    mock_history: Callable[..., None],
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failing history endpoint logs one warning and is retried on the next update."""
    freezer.move_to(SETUP)
    await setup_integration(hass, config_entry)
    await _compile_hour(hass, freezer, SETUP.replace(minute=0))
    mock_history(status=503)
    await _update(hass, config_entry)
    assert _warnings(caplog) == ["Could not import history for 10W30: Server error (HTTP 503)"]
    assert hass.states.get(LEVEL_A).state == "49.85"

    caplog.clear()
    mock_history(status=503)
    await _update(hass, config_entry)
    assert _warnings(caplog) == []
    assert _history_urls(aioclient_mock) == [_url("A1B2C3")]

    mock_history()
    await _update(hass, config_entry)
    assert len((await _stats(hass, LEVEL_A))[LEVEL_A]) == 4
