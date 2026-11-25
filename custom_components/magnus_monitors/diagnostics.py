"""Diagnostics for Magnus Monitors: Tank models only, IDs and token redacted."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant

from .coordinator import MagnusConfigEntry

TO_REDACT = {CONF_API_TOKEN, "unique_id", "tank_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MagnusConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    tanks = [
        {
            **asdict(tank),
            "reading_time": tank.reading_time.isoformat() if tank.reading_time else None,
            "to_fill_litres": tank.to_fill_litres,
            "days_to_empty": tank.days_to_empty,
            "battery_percent": tank.battery_percent,
        }
        for tank in entry.runtime_data.data.values()
    ]
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "tanks": async_redact_data(tanks, TO_REDACT),
    }
