"""The Tank model, built from one element of the /integration/mytanks response."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time
import math
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .const import BATTERY_VOLTS_EMPTY, BATTERY_VOLTS_FULL, READING_TIMEZONE
from .exceptions import MagnusError


def _get(raw: Any, *path: str) -> Any:
    """Return raw[path[0]][path[1]]..., or None if any step is not a dict key."""
    node = raw
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _to_float(value: Any) -> float | None:
    """Coerce an int, float or numeric string to a finite float; else None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int | float):
        result = float(value)
    elif isinstance(value, str):
        try:
            result = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    return result if math.isfinite(result) else None


def _to_str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return None


def _to_datetime(value: Any) -> datetime | None:
    """Parse an ISO 8601 timestamp; one with no zone is taken as UTC."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip())
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=READING_TIMEZONE)
    return parsed


def _to_percent(value: Any) -> float | None:
    """Coerce to a float in 0-100, or None."""
    result = _to_float(value)
    return result if result is not None and 0 <= result <= 100 else None


def _battery_percent(value: Any, unit: Any) -> float | None:
    """Battery as 0-100 %, from the reading and its unit.

    Volts map linearly between BATTERY_VOLTS_EMPTY and BATTERY_VOLTS_FULL. With
    "%" the value is used as it is; with no unit, a 0-1 value is a fraction.
    Anything else is unknown and gives None rather than a wrong number.
    """
    reading = _to_float(value)
    if reading is None:
        return None
    unit_name = (_to_str(unit) or "").upper()
    if unit_name == "V":
        span = BATTERY_VOLTS_FULL - BATTERY_VOLTS_EMPTY
        percent = (reading - BATTERY_VOLTS_EMPTY) / span * 100
        return round(min(max(percent, 0.0), 100.0), 1)
    if unit_name == "%" and 0 <= reading <= 100:
        return reading
    if not unit_name and 0 <= reading <= 1:
        return round(reading * 100, 1)
    return None


@dataclass(frozen=True, slots=True)
class Tank:
    """One tank, reduced to the fields Home Assistant needs."""

    tank_id: str
    name: str
    level_percent: float | None
    volume_litres: float | None
    reading_time: datetime | None
    capacity_litres: float | None
    threshold_percent: float | None
    low_level_alert: bool
    usage_rate: float | None
    battery_percent: float | None
    content: str | None

    @classmethod
    def from_api(cls, raw: Any) -> Tank:
        """Build a Tank from one element of the `tanks` list.

        Only `id` is required; every other field may be missing or null.
        Raises MagnusError if the element has no usable `id`.
        """
        tank_id = _to_str(_get(raw, "id"))
        if tank_id is None:
            raise MagnusError("Tank without an id")
        return cls(
            tank_id=tank_id,
            name=_to_str(_get(raw, "name")) or f"Tank {tank_id}",
            level_percent=_to_float(_get(raw, "level_pct")),
            volume_litres=_to_float(_get(raw, "volume_l")),
            reading_time=_to_datetime(_get(raw, "read_at")),
            capacity_litres=_to_float(_get(raw, "capacity_l")),
            threshold_percent=_to_float(_get(raw, "threshold_pct")),
            low_level_alert=_get(raw, "threshold_alert") is True,
            usage_rate=_to_float(_get(raw, "usage_l_per_day")),
            battery_percent=_battery_percent(_get(raw, "battery"), _get(raw, "battery_unit")),
            content=_to_str(_get(raw, "content_type")),
        )

    @property
    def to_fill_litres(self) -> float | None:
        """Litres needed to fill the tank, never negative."""
        if self.capacity_litres is None or self.volume_litres is None:
            return None
        return max(self.capacity_litres - self.volume_litres, 0.0)

    @property
    def days_to_empty(self) -> float | None:
        """Days until empty at the current usage rate, or None if not using oil."""
        if self.volume_litres is None or self.usage_rate is None or self.usage_rate <= 0:
            return None
        return self.volume_litres / self.usage_rate


@dataclass(frozen=True, slots=True)
class Reading:
    """One past day of a tank: its closing level and the day's lowest and highest.

    `time` is noon of the local day, which keeps the day in one UTC hour and
    away from daylight-saving changes at midnight.
    """

    time: datetime
    level_percent: float
    min_percent: float | None = None
    max_percent: float | None = None

    @property
    def low_percent(self) -> float:
        """The day's lowest level; the closing level when the API gave no range."""
        return self.level_percent if self.min_percent is None else self.min_percent

    @property
    def high_percent(self) -> float:
        """The day's highest level; the closing level when the API gave no range."""
        return self.level_percent if self.max_percent is None else self.max_percent

    @classmethod
    def from_api(cls, row: Any, zone: ZoneInfo) -> Reading:
        """Build a Reading from one `days` row, a local date in `zone`.

        Raises MagnusError if the row has no usable date or end_pct.
        """
        try:
            day = datetime.strptime(str(_get(row, "date")), "%Y-%m-%d").date()
        except ValueError as err:
            raise MagnusError("History row without a date") from err
        level = _to_percent(_get(row, "end_pct"))
        if level is None:
            raise MagnusError("History row without a level")
        return cls(
            time=datetime.combine(day, time(12), tzinfo=zone),
            level_percent=level,
            min_percent=_to_percent(_get(row, "min_pct")),
            max_percent=_to_percent(_get(row, "max_pct")),
        )


def zone_from_api(name: Any) -> ZoneInfo:
    """Return the history's timezone, or UTC if it is missing or unknown."""
    try:
        return ZoneInfo(name) if isinstance(name, str) and name else ZoneInfo("UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")
