"""Binary sensor for the Magnus low-level alert."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import MagnusConfigEntry
from .entity import MagnusEntity, add_entities_for_new_tanks

PARALLEL_UPDATES = 0

LOW_LEVEL = BinarySensorEntityDescription(key="low_level", translation_key="low_level")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MagnusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the low-level binary sensor for each tank."""
    coordinator = entry.runtime_data
    add_entities_for_new_tanks(
        coordinator,
        lambda tank_id, _tank: [MagnusLowLevelSensor(coordinator, tank_id, LOW_LEVEL)],
        async_add_entities,
    )


class MagnusLowLevelSensor(MagnusEntity, BinarySensorEntity):
    """On while Magnus has an open low-level alert for the tank."""

    @property
    def is_on(self) -> bool:
        """Return true if the account's low-level alert is active."""
        return self.tank.low_level_alert
