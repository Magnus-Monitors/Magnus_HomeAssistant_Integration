"""The Tank model, built from one element of the /mytanks response."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from typing import Any

from .const import (
    BATTERY_VOLTS_EMPTY,
    BATTERY_VOLTS_FULL,
    READING_DATE_FORMAT,
    READING_TIMEZONE,
    SMOOTHING_DISABLED_TAG_ID,
)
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
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.strptime(value.strip(), READING_DATE_FORMAT)
    except ValueError:
        return None
    return parsed.replace(tzinfo=READING_TIMEZONE)


def _has_tag(tags: Any, tag_id: int) -> bool:
    """Whether a tags list holds tag_id, as a number, a string or an {"id": ...} item."""
    if not isinstance(tags, list):
        return False
    for tag in tags:
        value = _to_float(tag.get("id") if isinstance(tag, dict) else tag)
        if value == tag_id:
            return True
    return False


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
    battery_raw: float | None
    battery_unit: str | None
    content: str | None
    smoothing_disabled: bool = False

    @classmethod
    def from_api(cls, raw: Any) -> Tank:
        """Build a Tank from one element of the /mytanks list.

        Raises MagnusError if the element has no usable `id`.
        """
        tank_id = _to_str(_get(raw, "id"))
        if tank_id is None:
            raise MagnusError("Tank without an id")
        return cls(
            tank_id=tank_id,
            name=_to_str(_get(raw, "name")) or f"Tank {tank_id}",
            level_percent=_to_float(_get(raw, "reading", "percent")),
            volume_litres=_to_float(_get(raw, "reading", "volume")),
            reading_time=_to_datetime(_get(raw, "reading", "reading_date")),
            capacity_litres=_to_float(_get(raw, "params", "capacity")),
            threshold_percent=_to_float(_get(raw, "threshold")),
            # `state` is [] when no events are open, a dict otherwise.
            low_level_alert=_get(raw, "state", "SYS_EVENT_THRESHOLD_ALERT", "enabled") is True,
            usage_rate=_to_float(_get(raw, "usage", "usageRate")),
            battery_raw=_to_float(_get(raw, "device", "battery")),
            battery_unit=_to_str(_get(raw, "device", "version", "battery_unit")),
            content=_to_str(_get(raw, "properties", "content_type")),
            smoothing_disabled=(
                _has_tag(_get(raw, "tags"), SMOOTHING_DISABLED_TAG_ID)
                or _get(raw, "properties", "disable_smoothing") is True
            ),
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

    @property
    def battery_percent(self) -> float | None:
        """Battery as 0-100 %.

        Volts (2G devices) map linearly between BATTERY_VOLTS_EMPTY and
        BATTERY_VOLTS_FULL. With no unit, a 0-1 value is a fraction (HAWKi).
        Anything else is unknown and gives None rather than a wrong number.
        """
        value = self.battery_raw
        if value is None:
            return None
        unit = (self.battery_unit or "").upper()
        if unit == "V":
            span = BATTERY_VOLTS_FULL - BATTERY_VOLTS_EMPTY
            percent = (value - BATTERY_VOLTS_EMPTY) / span * 100
            return round(min(max(percent, 0.0), 100.0), 1)
        if unit == "%" and 0 <= value <= 100:
            return value
        if not unit and 0 <= value <= 1:
            return round(value * 100, 1)
        return None


@dataclass(frozen=True, slots=True)
class Reading:
    """One past level reading of a tank."""

    time: datetime
    level_percent: float

    @classmethod
    def from_api(cls, date: Any, percent: Any) -> Reading:
        """Build a Reading from a date string and a percent.

        Raises MagnusError if either is unusable.
        """
        time = _to_datetime(date)
        level = _to_float(percent)
        if time is None or level is None:
            raise MagnusError("Reading without a time or level")
        return cls(time=time, level_percent=level)
