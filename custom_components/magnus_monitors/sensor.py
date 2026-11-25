"""Sensors for Magnus Monitors tanks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import Tank
from .coordinator import MagnusConfigEntry
from .entity import MagnusEntity, add_entities_for_new_tanks

PARALLEL_UPDATES = 0

# Home Assistant has no litres-per-day unit in UnitOfVolumeFlowRate, so the
# usage rate uses a plain unit string and no device class.
LITERS_PER_DAY = "L/d"


@dataclass(frozen=True, kw_only=True)
class MagnusSensorEntityDescription(SensorEntityDescription):
    """Describes a Magnus sensor."""

    value_fn: Callable[[Tank], float | str | datetime | None]


SENSORS: tuple[MagnusSensorEntityDescription, ...] = (
    MagnusSensorEntityDescription(
        key="level",
        translation_key="level",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda tank: tank.level_percent,
    ),
    MagnusSensorEntityDescription(
        key="volume",
        translation_key="volume",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda tank: tank.volume_litres,
    ),
    MagnusSensorEntityDescription(
        key="to_fill",
        translation_key="to_fill",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda tank: tank.to_fill_litres,
    ),
    MagnusSensorEntityDescription(
        key="usage_rate",
        translation_key="usage_rate",
        native_unit_of_measurement=LITERS_PER_DAY,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda tank: tank.usage_rate,
    ),
    MagnusSensorEntityDescription(
        key="days_to_empty",
        translation_key="days_to_empty",
        native_unit_of_measurement=UnitOfTime.DAYS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda tank: tank.days_to_empty,
    ),
    MagnusSensorEntityDescription(
        key="capacity",
        translation_key="capacity",
        native_unit_of_measurement=UnitOfVolume.LITERS,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda tank: tank.capacity_litres,
    ),
    MagnusSensorEntityDescription(
        key="threshold",
        translation_key="threshold",
        native_unit_of_measurement=PERCENTAGE,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda tank: tank.threshold_percent,
    ),
    MagnusSensorEntityDescription(
        key="content",
        translation_key="content",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda tank: tank.content,
    ),
    MagnusSensorEntityDescription(
        key="last_reading",
        translation_key="last_reading",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda tank: tank.reading_time,
    ),
    MagnusSensorEntityDescription(
        key="battery",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        suggested_display_precision=0,
        value_fn=lambda tank: tank.battery_percent,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: MagnusConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors, including for tanks added later."""
    coordinator = entry.runtime_data
    add_entities_for_new_tanks(
        coordinator,
        lambda tank_id, tank: [
            MagnusSensor(coordinator, tank_id, description)
            for description in SENSORS
            if description.value_fn(tank) is not None
        ],
        async_add_entities,
    )


class MagnusSensor(MagnusEntity, SensorEntity):
    """A tank sensor."""

    entity_description: MagnusSensorEntityDescription

    @property
    def native_value(self) -> float | str | datetime | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.tank)
