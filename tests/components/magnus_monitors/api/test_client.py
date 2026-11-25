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
    Reading,
    Tank,
    parse_raw_readings,
    parse_smooth_readings,
)
from custom_components.magnus_monitors.api.const import API_URL


@pytest.fixture
def mock() -> Any:
    with aioresponses() as m:
        yield m


async def test_get_tanks(mock: Any, mytanks: list[dict[str, Any]], caplog: Any) -> None:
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


SMOOTH_URL = f"{API_URL}/A1/latestsmoothreadings"
RAW_URL = f"{API_URL}/A1/latestreadings"

SMOOTH = [
    {
        "date": "2026-08-25 00:00:00,2026-08-24 00:00:00,bad,2026-08-26 00:00:00",
        "smoothVal": "61.45,62.10,1,",
    }
]
SMOOTH_EMPTY = [{"date": None, "smoothVal": None}]
RAW = {
    "2026-11-24 06:12:00": 54,
    "2026-11-23 18:00:00": "55.5",
    "junk": 1,
    "2026-11-22 00:00:00": None,
}


def _levels(readings: list[Reading]) -> list[tuple[datetime, float]]:
    return [(r.time, r.level_percent) for r in readings]


def test_parse_smooth_readings() -> None:
    assert _levels(parse_smooth_readings(SMOOTH)) == [
        (datetime(2026, 8, 24, tzinfo=UTC), 62.1),
        (datetime(2026, 8, 25, tzinfo=UTC), 61.45),
    ]


@pytest.mark.parametrize("data", [SMOOTH_EMPTY, [], ["junk"], [{}]])
def test_parse_smooth_readings_empty(data: Any) -> None:
    assert parse_smooth_readings(data) == []


@pytest.mark.parametrize("data", [{}, None, "x"])
def test_parse_smooth_readings_not_a_list(data: Any) -> None:
    with pytest.raises(MagnusError):
        parse_smooth_readings(data)


def test_parse_raw_readings() -> None:
    assert _levels(parse_raw_readings(RAW)) == [
        (datetime(2026, 11, 23, 18, tzinfo=UTC), 55.5),
        (datetime(2026, 11, 24, 6, 12, tzinfo=UTC), 54.0),
    ]
    assert parse_raw_readings([]) == []
    assert parse_raw_readings({}) == []


@pytest.mark.parametrize("data", [[1], None, "x"])
def test_parse_raw_readings_not_an_object(data: Any) -> None:
    with pytest.raises(MagnusError):
        parse_raw_readings(data)


async def test_history_smoothed(mock: Any) -> None:
    mock.get(SMOOTH_URL, payload=SMOOTH)
    async with aiohttp.ClientSession() as session:
        readings = await MagnusClient(session, "tok").async_get_history(Tank.from_api({"id": "A1"}))
    assert [r.level_percent for r in readings] == [62.1, 61.45]
    (((_method, url), (request,)),) = mock.requests.items()
    assert str(url) == SMOOTH_URL
    assert request.kwargs["headers"]["Authorization"] == "Bearer tok"


async def test_history_falls_back_to_raw(mock: Any) -> None:
    mock.get(SMOOTH_URL, payload=SMOOTH_EMPTY)
    mock.get(RAW_URL, payload=RAW)
    async with aiohttp.ClientSession() as session:
        readings = await MagnusClient(session, "tok").async_get_history(Tank.from_api({"id": "A1"}))
    assert [r.level_percent for r in readings] == [55.5, 54.0]


@pytest.mark.parametrize(
    "raw",
    [
        {"id": "A1", "tags": [{"id": 3}]},
        {"id": "A1", "tags": [3]},
        {"id": "A1", "properties": {"disable_smoothing": True}},
    ],
)
async def test_history_smoothing_disabled(mock: Any, raw: dict[str, Any]) -> None:
    mock.get(RAW_URL, payload=RAW)
    async with aiohttp.ClientSession() as session:
        readings = await MagnusClient(session, "tok").async_get_history(Tank.from_api(raw))
    assert len(readings) == 2
    assert [str(url) for _method, url in mock.requests] == [RAW_URL]


async def test_history_quotes_tank_id(mock: Any) -> None:
    mock.get(f"{API_URL}/A%2F1/latestsmoothreadings", payload=SMOOTH)
    async with aiohttp.ClientSession() as session:
        readings = await MagnusClient(session, "tok").async_get_history(
            Tank.from_api({"id": "A/1"})
        )
    assert len(readings) == 2


async def test_history_auth_error(mock: Any) -> None:
    mock.get(SMOOTH_URL, status=401)
    async with aiohttp.ClientSession() as session:
        with pytest.raises(MagnusAuthError):
            await MagnusClient(session, "tok").async_get_history(Tank.from_api({"id": "A1"}))
