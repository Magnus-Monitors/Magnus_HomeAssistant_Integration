"""Parser tests."""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from typing import Any

import pytest

from custom_components.magnus_monitors.api import MagnusError, Reading, Tank, parse_tanks


def test_live_fixture(mytanks: list[dict[str, Any]]) -> None:
    first, second = parse_tanks(mytanks)
    assert first == Tank(
        tank_id="A1B2C3",
        name="10W30",
        level_percent=49.85,
        volume_litres=2467.58,
        reading_time=datetime(2026, 11, 13, 11, 2, 59, tzinfo=UTC),
        capacity_litres=4950,
        threshold_percent=30,
        low_level_alert=False,
        usage_rate=0.44,
        battery_raw=3.6,
        battery_unit="V",
        content="10W30",
    )
    assert second.low_level_alert is True
    assert second.usage_rate == 105.3
    # 5W30: 1,296.42 L / 105.3 L/day = 12.3 days, matching the Magnus app.
    assert round(second.days_to_empty or 0, 1) == 12.3
    assert second.to_fill_litres == pytest.approx(5100 - 1296.42)


def test_model_is_frozen_and_slotted() -> None:
    tank = Tank.from_api({"id": "X"})
    with pytest.raises(FrozenInstanceError):
        tank.name = "y"  # type: ignore[misc]
    assert not hasattr(tank, "__dict__")


def test_minimal_tank() -> None:
    tank = Tank.from_api({"id": "X1"})
    assert tank.name == "Tank X1"
    assert tank.level_percent is None
    assert tank.to_fill_litres is None
    assert tank.days_to_empty is None
    assert tank.battery_percent is None
    assert tank.low_level_alert is False


@pytest.mark.parametrize("raw", [{}, {"id": None}, {"id": ""}, {"id": True}, [], "x", None])
def test_missing_id(raw: Any) -> None:
    with pytest.raises(MagnusError):
        Tank.from_api(raw)


def test_parse_skips_bad_items() -> None:
    tanks = parse_tanks([{"id": "A"}, {"name": "no id"}, "junk"])
    assert [t.tank_id for t in tanks] == ["A"]


def test_parse_rejects_non_list() -> None:
    with pytest.raises(MagnusError):
        parse_tanks({"tanks": []})


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ([], False),
        ({}, False),
        (None, False),
        ({"SYS_EVENT_THRESHOLD_ALERT": {"enabled": False}}, False),
        ({"SYS_EVENT_THRESHOLD_ALERT": {"enabled": "true"}}, False),
        ({"SYS_EVENT_THRESHOLD_ALERT": {"enabled": 1}}, False),
        ({"SYS_EVENT_THRESHOLD_ALERT": {"enabled": True}}, True),
    ],
)
def test_low_level_alert(state: Any, expected: bool) -> None:
    assert Tank.from_api({"id": "A", "state": state}).low_level_alert is expected


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        (None, None),
        ({"usageRate": None}, None),
        ({"usageRate": "105.30"}, 105.3),
        ({"usageRate": " 2 "}, 2.0),
        ({"usageRate": 3}, 3.0),
        ({"usageRate": "n/a"}, None),
        ({"usageRate": "nan"}, None),
    ],
)
def test_usage_rate(usage: Any, expected: float | None) -> None:
    assert Tank.from_api({"id": "A", "usage": usage}).usage_rate == expected


def test_days_to_empty_needs_positive_usage() -> None:
    base = {"id": "A", "reading": {"volume": 100}}
    assert Tank.from_api({**base, "usage": {"usageRate": "0"}}).days_to_empty is None
    assert Tank.from_api({**base, "usage": {"usageRate": "-4"}}).days_to_empty is None
    assert Tank.from_api({**base, "usage": {"usageRate": "4"}}).days_to_empty == 25


def test_fractional_percent_not_rescaled() -> None:
    assert Tank.from_api({"id": "A", "reading": {"percent": 0.5}}).level_percent == 0.5
    assert Tank.from_api({"id": "A", "reading": {"percent": 1}}).level_percent == 1
    assert Tank.from_api({"id": "A", "reading": {"percent": 49.85}}).level_percent == 49.85


def test_to_fill_never_negative() -> None:
    tank = Tank.from_api({"id": "A", "params": {"capacity": 100}, "reading": {"volume": 120}})
    assert tank.to_fill_litres == 0


@pytest.mark.parametrize("value", ["2026-13-01 00:00:00", "yesterday", "", 12345, None])
def test_unparseable_dates(value: Any) -> None:
    assert Tank.from_api({"id": "A", "reading": {"reading_date": value}}).reading_time is None


@pytest.mark.parametrize(
    ("battery", "unit", "expected"),
    [
        (3.62, "V", 86.5),
        (3.30, "V", 0.0),
        (3.67, "V", 100.0),
        (3.10, "V", 0.0),
        (4.20, "V", 100.0),
        (3.6, "v", 81.1),
        (0.83, None, 83.0),
        (1, None, 100.0),
        (0, None, 0.0),
        (3.6, None, None),
        (55, "%", 55),
        (50, "mA", None),
    ],
)
def test_battery_percent(battery: float, unit: str | None, expected: float | None) -> None:
    device: dict[str, Any] = {"battery": battery}
    if unit is not None:
        device["version"] = {"battery_unit": unit}
    assert Tank.from_api({"id": "A", "device": device}).battery_percent == expected


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({}, False),
        ({"tags": None}, False),
        ({"tags": "3"}, False),
        ({"tags": [1, {"id": "2"}, {"name": "x"}, None]}, False),
        ({"properties": {"disable_smoothing": "true"}}, False),
        ({"tags": [1, 3]}, True),
        ({"tags": ["3"]}, True),
        ({"tags": [{"id": 3, "name": "No smoothing"}]}, True),
        ({"properties": {"disable_smoothing": True}}, True),
    ],
)
def test_smoothing_disabled(extra: dict[str, Any], expected: bool) -> None:
    assert Tank.from_api({"id": "X", **extra}).smoothing_disabled is expected


@pytest.mark.parametrize(
    ("date", "percent"),
    [(None, 1), ("2026-11-24", 1), ("2026-11-24 06:12:00", None), ("2026-11-24 06:12:00", [1])],
)
def test_reading_unusable(date: Any, percent: Any) -> None:
    with pytest.raises(MagnusError):
        Reading.from_api(date, percent)
