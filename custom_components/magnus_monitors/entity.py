"""Base entity for Magnus Monitors."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Tank
from .const import DOMAIN
from .coordinator import MagnusCoordinator


class MagnusEntity(CoordinatorEntity[MagnusCoordinator]):
    """An entity that belongs to one tank."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: MagnusCoordinator,
        tank_id: str,
        description: EntityDescription,
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self.tank_id = tank_id
        self._attr_unique_id = f"{tank_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, tank_id)},
            name=coordinator.data[tank_id].name,
            manufacturer="Magnus Monitors",
        )

    @property
    def available(self) -> bool:
        """Unavailable when the tank is no longer on the account."""
        return super().available and self.tank_id in self.coordinator.data

    @property
    def tank(self) -> Tank:
        """The tank's latest data."""
        return self.coordinator.data[self.tank_id]


def add_entities_for_new_tanks(
    coordinator: MagnusCoordinator,
    build: Callable[[str, Tank], list[Entity]],
    async_add_entities: Callable[[list[Entity]], None],
) -> None:
    """Add entities for current tanks now and for tanks that appear later."""
    known: set[str] = set()

    @callback
    def _check() -> None:
        new = coordinator.data.keys() - known
        if not new:
            return
        known.update(new)
        entities = [
            entity
            for tank_id in sorted(new)
            for entity in build(tank_id, coordinator.data[tank_id])
        ]
        if entities:
            async_add_entities(entities)

    _check()
    coordinator.config_entry.async_on_unload(coordinator.async_add_listener(_check))
