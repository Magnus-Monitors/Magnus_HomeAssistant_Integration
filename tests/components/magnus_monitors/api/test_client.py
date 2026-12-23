"""Client tests."""

from datetime import UTC, datetime
import logging
from typing import Any

import aiohttp
from aioresponses import aioresponses
import pytest

from custom_components.magnus_monitors.api import (
    MagnusAuthError,
    MagnusClient,
    MagnusConnectionError,
    MagnusError,
    Tank,
    parse_history,
    parse_tanks,
)
from custom_components.magnus_monitors.api.const import API_BASE_URL, API_URL, HISTORY_DAYS


@pytest.fixture
def mock() -> Any:
    with aioresponses() as m:
        yield m


async def test_get_tanks(mock: Any, mytanks: dict[str, Any], caplog: Any) -> None:
    caplog.set_level(logging.DEBUG)
    mock.get(API_URL, payload=mytanks)
    async with aiohttp.ClientSession() as session:
        tanks = await MagnusClient(session, "Bearer tok\n").async_get_tanks()
    assert [t.tank_id for t in tanks] == ["A1B2C3", "D4E5F6"]
    request = next(iter(mock.requests.values()))[0]
    assert request.kwargs["headers"]["Authorization"] == "Bearer tok"
    assert request.kwargs["timeout"].total == 30


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, MagnusAuthError),
        (403, MagnusAuthError),
        (500, MagnusConnectionError),
        (503, MagnusConnectionError),
        (404, MagnusError),
    ],
)
async def test_http_errors(mock: Any, status: int, error: type[Exception]) -> None:
    mock.get(API_URL, status=status, body="error page text")
    async with aiohttp.ClientSession() as session:
        with pytest.raises(error) as info:
            await MagnusClient(session, "tok").async_get_tanks()
    assert "error page text" not in str(info.value)


async def test_timeout(mock: Any) -> None:
    mock.get(API_URL, exception=TimeoutError())
    async with aiohttp.ClientSession() as session:
        with pytest.raises(MagnusConnectionError):
            await MagnusClient(session, "tok").async_get_tanks()


async def test_network_error(mock: Any) -> None:
    mock.get(API_URL, exception=aiohttp.ClientConnectionError("down"))
    async with aiohttp.ClientSession() as session:
        with pytest.raises(MagnusConnectionError):
            await MagnusClient(session, "tok").async_get_tanks()


async def test_not_json(mock: Any) -> None:
    mock.get(API_URL, body="<html>", content_type="text/html")
    async with aiohttp.ClientSession() as session:
        with pytest.raises(MagnusError):
            await MagnusClient(session, "tok").async_get_tanks()


async def test_empty_token_never_calls_api(mock: Any) -> None:
    async with aiohttp.ClientSession() as session:
        with pytest.raises(MagnusAuthError):
            await MagnusClient(session, "  Bearer  ").async_get_tanks()
    assert not mock.requests


HISTORY_URL = f"{API_BASE_URL}/tanks/A1/history"

HISTORY = {
    "tank_id": "A1",
    "timezone": "Europe/Dublin",
    "source": "daily",
    "days": [
        {"date": "2026-11-24", "end_pct": 54.0, "min_pct": 53.0, "max_pct": 61.0, "topup": False},
        {"date": "2026-11-23", "end_pct": 62.5, "min_pct": 62.5, "max_pct": 63.0, "topup": False},
        {"date": "not-a-date", "end_pct": 1},
        {"date": "2026-11-22", "end_pct": None},
        "junk",
    ],
}


def test_endpoints_live_under_the_integration_base() -> None:
    assert f"{API_BASE_URL}/mytanks" == API_URL


def test_parse_tanks_from_fixture(mytanks: dict[str, Any]) -> None:
    assert [t.tank_id for t in parse_tanks(mytanks)] == ["A1B2C3", "D4E5F6"]


def test_parse_history() -> None:
    readings = parse_history(HISTORY)
    # Oldest first; bad rows dropped; local noon in Europe/Dublin (UTC in November).
    assert [(r.time, r.level_percent) for r in readings] == [
        (datetime(2026, 11, 23, 12, tzinfo=UTC), 62.5),
        (datetime(2026, 11, 24, 12, tzinfo=UTC), 54.0),
    ]
    assert (readings[1].low_percent, readings[1].high_percent) == (53.0, 61.0)


@pytest.mark.parametrize("data", [{"days": []}, {"days": ["junk"], "timezone": "Not/AZone"}])
def test_parse_history_empty(data: Any) -> None:
    assert parse_history(data) == []


@pytest.mark.parametrize("data", [[], {}, {"days": None}, {"days": {}}, None, "x"])
def test_parse_history_wrong_shape(data: Any) -> None:
    with pytest.raises(MagnusError):
        parse_history(data)


async def test_history(mock: Any) -> None:
    mock.get(f"{HISTORY_URL}?days={HISTORY_DAYS}", payload=HISTORY)
    async with aiohttp.ClientSession() as session:
        readings = await MagnusClient(session, "tok").async_get_history(Tank.from_api({"id": "A1"}))
    assert [r.level_percent for r in readings] == [62.5, 54.0]
    (((_method, url), (request,)),) = mock.requests.items()
    assert url.path.endswith("/tanks/A1/history")
    assert url.query["days"] == str(HISTORY_DAYS)
    assert request.kwargs["headers"]["Authorization"] == "Bearer tok"


async def test_history_days_argument(mock: Any) -> None:
    mock.get(f"{HISTORY_URL}?days=7", payload=HISTORY)
    async with aiohttp.ClientSession() as session:
        await MagnusClient(session, "tok").async_get_history(Tank.from_api({"id": "A1"}), days=7)
    (((_method, url), _),) = mock.requests.items()
    assert url.query["days"] == "7"


async def test_history_quotes_tank_id(mock: Any) -> None:
    mock.get(f"{API_BASE_URL}/tanks/A%2F1/history?days={HISTORY_DAYS}", payload=HISTORY)
    async with aiohttp.ClientSession() as session:
        readings = await MagnusClient(session, "tok").async_get_history(
            Tank.from_api({"id": "A/1"})
        )
    assert len(readings) == 2


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, MagnusAuthError),
        (404, MagnusError),
        (422, MagnusError),
        (500, MagnusConnectionError),
    ],
)
async def test_history_errors(mock: Any, status: int, error: type[Exception]) -> None:
    mock.get(f"{HISTORY_URL}?days={HISTORY_DAYS}", status=status)
    async with aiohttp.ClientSession() as session:
        with pytest.raises(error):
            await MagnusClient(session, "tok").async_get_history(Tank.from_api({"id": "A1"}))
