"""Refill event for Magnus Monitors tanks."""

from __future__ import annotations

from homeassistant.components.event import EventEntity, EventEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import REFILL_MIN_RISE
from .coordinator import MagnusConfigEntry, MagnusCoordinator
from .entity import MagnusEntity, add_entities_for_new_tanks

PARALLEL_UPDATES = 0

EVENT_REFILLED = "refilled"

REFILL = EventEntityDescription(
    key="refill", translation_key="refill", event_types=[EVENT_REFILLED]
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MagnusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the refill event for each tank that reports a level."""
    coordinator = entry.runtime_data
    add_entities_for_new_tanks(
        coordinator,
        lambda tank_id, tank: (
            [MagnusRefillEvent(coordinator, tank_id, REFILL)]
            if tank.level_percent is not None
            else []
        ),
        async_add_entities,
    )


class MagnusRefillEvent(MagnusEntity, EventEntity):
    """Fires `refilled` when the level rises by REFILL_MIN_RISE points or more."""

    def __init__(
        self,
        coordinator: MagnusCoordinator,
        tank_id: str,
        description: EventEntityDescription,
    ) -> None:
        """Initialize the event, using the current level as the baseline."""
        super().__init__(coordinator, tank_id, description)
        self._last_level = coordinator.data[tank_id].level_percent

    @callback
    def _handle_coordinator_update(self) -> None:
        tank = self.coordinator.data.get(self.tank_id)
        if tank is not None and tank.level_percent is not None:
            previous = self._last_level
            self._last_level = tank.level_percent
            if previous is not None and tank.level_percent - previous >= REFILL_MIN_RISE:
                self._trigger_event(
                    EVENT_REFILLED,
                    {"previous_level": previous, "new_level": tank.level_percent},
                )
        super()._handle_coordinator_update()
