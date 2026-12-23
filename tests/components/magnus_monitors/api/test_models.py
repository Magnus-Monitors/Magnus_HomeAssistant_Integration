"""Parser tests."""

from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pytest

from custom_components.magnus_monitors.api import MagnusError, Reading, Tank, parse_tanks
from custom_components.magnus_monitors.api.models import zone_from_api


def test_live_fixture(mytanks: dict[str, Any]) -> None:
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
        battery_percent=81.1,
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
    assert tank.content is None
    assert tank.low_level_alert is False


@pytest.mark.parametrize("raw", [{}, {"id": None}, {"id": ""}, {"id": True}, [], "x", None])
def test_missing_id(raw: Any) -> None:
    with pytest.raises(MagnusError):
        Tank.from_api(raw)


def test_parse_skips_bad_items() -> None:
    tanks = parse_tanks({"tanks": [{"id": "A"}, {"name": "no id"}, "junk"]})
    assert [t.tank_id for t in tanks] == ["A"]


def test_parse_empty_account() -> None:
    assert parse_tanks({"tanks": []}) == []


@pytest.mark.parametrize("data", [[], [{"id": "A"}], {}, {"tanks": None}, {"tanks": {}}, "x", None])
def test_parse_rejects_wrong_shape(data: Any) -> None:
    with pytest.raises(MagnusError):
        parse_tanks(data)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, False),
        (False, False),
        ("true", False),
        (1, False),
        (True, True),
    ],
)
def test_low_level_alert(value: Any, expected: bool) -> None:
    assert Tank.from_api({"id": "A", "threshold_alert": value}).low_level_alert is expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, None),
        ("105.30", 105.3),
        (" 2 ", 2.0),
        (3, 3.0),
        ("n/a", None),
        ("nan", None),
        (True, None),
    ],
)
def test_usage_rate(value: Any, expected: float | None) -> None:
    assert Tank.from_api({"id": "A", "usage_l_per_day": value}).usage_rate == expected


def test_days_to_empty_needs_positive_usage() -> None:
    base = {"id": "A", "volume_l": 100}
    assert Tank.from_api({**base, "usage_l_per_day": 0}).days_to_empty is None
    assert Tank.from_api({**base, "usage_l_per_day": -4}).days_to_empty is None
    assert Tank.from_api({**base, "usage_l_per_day": 4}).days_to_empty == 25


def test_fractional_percent_not_rescaled() -> None:
    assert Tank.from_api({"id": "A", "level_pct": 0.5}).level_percent == 0.5
    assert Tank.from_api({"id": "A", "level_pct": 1}).level_percent == 1
    assert Tank.from_api({"id": "A", "level_pct": 49.85}).level_percent == 49.85


def test_to_fill_never_negative() -> None:
    tank = Tank.from_api({"id": "A", "capacity_l": 100, "volume_l": 120})
    assert tank.to_fill_litres == 0


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("2026-11-13T11:02:59Z", datetime(2026, 11, 13, 11, 2, 59, tzinfo=UTC)),
        ("2026-11-13T11:02:59+00:00", datetime(2026, 11, 13, 11, 2, 59, tzinfo=UTC)),
        ("2026-11-13T11:02:59.250Z", datetime(2026, 11, 13, 11, 2, 59, 250000, tzinfo=UTC)),
        # No zone: taken as UTC.
        ("2026-11-13T11:02:59", datetime(2026, 11, 13, 11, 2, 59, tzinfo=UTC)),
        # Another zone keeps its offset; it is the same instant.
        (
            "2026-11-13T12:02:59+01:00",
            datetime(2026, 11, 13, 12, 2, 59, tzinfo=timezone(timedelta(hours=1))),
        ),
    ],
)
def test_read_at(value: str, expected: datetime) -> None:
    reading_time = Tank.from_api({"id": "A", "read_at": value}).reading_time
    assert reading_time == expected
    assert reading_time is not None
    assert reading_time.utcoffset() is not None


@pytest.mark.parametrize("value", ["2026-13-01T00:00:00Z", "yesterday", "", 12345, None])
def test_unparseable_dates(value: Any) -> None:
    assert Tank.from_api({"id": "A", "read_at": value}).reading_time is None


@pytest.mark.parametrize(
    ("value", "unit", "expected"),
    [
        (3.6, "V", 81.1),
        (3.5, "V", 54.1),
        (3.30, "V", 0.0),
        (3.67, "V", 100.0),
        (3.0, "V", 0.0),
        (4.2, "V", 100.0),
        ("3.61", "v", 83.8),
        (81.5, "%", 81.5),
        (101, "%", None),
        (0.83, None, 83.0),
        (55, None, None),
        (3.6, "mAh", None),
        (None, "V", None),
        ("n/a", "V", None),
        (True, "V", None),
    ],
)
def test_battery_percent(value: Any, unit: Any, expected: float | None) -> None:
    tank = Tank.from_api({"id": "A", "battery": value, "battery_unit": unit})
    assert tank.battery_percent == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("Diesel", "Diesel"), (" 5W30 ", "5W30"), ("", None), (None, None), (5, "5")],
)
def test_content_type(value: Any, expected: str | None) -> None:
    assert Tank.from_api({"id": "A", "content_type": value}).content == expected


def test_reading_from_row() -> None:
    zone = ZoneInfo("Europe/Dublin")
    reading = Reading.from_api(
        {"date": "2026-07-01", "end_pct": 54.0, "min_pct": 53.0, "max_pct": 60.0, "topup": False},
        zone,
    )
    # Noon, Irish summer time (UTC+1).
    assert reading.time == datetime(2026, 7, 1, 11, 0, tzinfo=UTC)
    assert reading.level_percent == 54.0
    assert (reading.low_percent, reading.high_percent) == (53.0, 60.0)


def test_reading_without_range_uses_the_closing_level() -> None:
    reading = Reading.from_api({"date": "2026-12-01", "end_pct": 40}, ZoneInfo("UTC"))
    assert (reading.low_percent, reading.high_percent) == (40, 40)


@pytest.mark.parametrize(
    "row",
    [
        None,
        "x",
        {},
        {"date": "2026-12-01"},
        {"date": "2026-12-01", "end_pct": None},
        {"date": "2026-12-01", "end_pct": 120},
        {"date": "2026-12-01", "end_pct": "n/a"},
        {"date": "01/12/2026", "end_pct": 1},
        {"date": None, "end_pct": 1},
    ],
)
def test_reading_unusable(row: Any) -> None:
    with pytest.raises(MagnusError):
        Reading.from_api(row, ZoneInfo("UTC"))


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Europe/Dublin", "Europe/Dublin"),
        ("UTC", "UTC"),
        (None, "UTC"),
        ("", "UTC"),
        ("Not/AZone", "UTC"),
        (5, "UTC"),
    ],
)
def test_zone_from_api(name: Any, key: str) -> None:
    assert zone_from_api(name).key == key
