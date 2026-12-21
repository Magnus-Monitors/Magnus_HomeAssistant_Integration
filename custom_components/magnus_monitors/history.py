"""Import a tank's past readings into its Level and Volume sensors' statistics.

The readings go into the long-term statistics the recorder keeps for the
sensors themselves (hourly mean, min and max), so the History panel and the
sensors' graphs show them before the time the sensors were created.

Only hours before the sensor entity was created are written, so the import
never touches hours the recorder compiled. The sensor's existing statistics
metadata is reused, which keeps the recorder's unit and unit class; the import
therefore waits until the recorder has compiled the sensor's first hour.

The import runs once per tank: when the entry is set up, and later for tanks
that join the account. A sensor that already has statistics before its
creation hour counts as imported. A tank that is not ready yet, or whose
import fails, is tried again after the next tank update.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
import logging

from homeassistant.components.recorder.models import StatisticData, StatisticMetaData
from homeassistant.components.recorder.statistics import (
    UNIT_CLASS_TO_UNIT_CONVERTER,
    async_import_statistics,
    get_metadata,
    statistics_during_period,
)
from homeassistant.const import PERCENTAGE, Platform, UnitOfVolume
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.recorder import get_instance
from homeassistant.util import dt as dt_util

from .api import MagnusAuthError, MagnusClient, MagnusError, Reading, Tank
from .const import DOMAIN, LOGGER
from .coordinator import MagnusConfigEntry, MagnusCoordinator

EPOCH = datetime(1970, 1, 1, tzinfo=dt_util.UTC)


@dataclass(frozen=True, kw_only=True)
class HistoryQuantity:
    """One sensor whose statistics get the history."""

    key: str
    unit: str
    sensor_fn: Callable[[Tank], float | None]
    importable_fn: Callable[[Tank], bool] = lambda _tank: True
    value_fn: Callable[[Tank, float], float]


QUANTITIES: tuple[HistoryQuantity, ...] = (
    HistoryQuantity(
        key="level",
        unit=PERCENTAGE,
        sensor_fn=lambda tank: tank.level_percent,
        value_fn=lambda _tank, percent: percent,
    ),
    HistoryQuantity(
        key="volume",
        unit=UnitOfVolume.LITERS,
        sensor_fn=lambda tank: tank.volume_litres,
        importable_fn=lambda tank: tank.capacity_litres is not None,
        # The history has only percent. The tank's volume is percent x capacity,
        # so the same gives the volume here (importable_fn ensures a capacity).
        value_fn=lambda tank, percent: percent / 100 * (tank.capacity_litres or 0.0),
    ),
)


@dataclass(frozen=True, slots=True)
class _Target:
    """A sensor to import into: its statistic and the first hour not to write."""

    quantity: HistoryQuantity
    entity_id: str
    cutoff: datetime


def _hour(time: datetime) -> datetime:
    return dt_util.as_utc(time).replace(minute=0, second=0, microsecond=0)


def hourly_statistics(
    tank: Tank, readings: list[Reading], value_fn: Callable[[Tank, float], float]
) -> list[StatisticData]:
    """Group the daily readings into UTC hours with mean, min and max.

    Each reading is one day, so its mean is the closing level and its min and
    max are the day's lowest and highest.
    """
    buckets: dict[datetime, list[Reading]] = {}
    for reading in readings:
        buckets.setdefault(_hour(reading.time), []).append(reading)
    rows: list[StatisticData] = []
    for hour, group in sorted(buckets.items()):
        means = [value_fn(tank, reading.level_percent) for reading in group]
        lows = [value_fn(tank, reading.low_percent) for reading in group]
        highs = [value_fn(tank, reading.high_percent) for reading in group]
        rows.append(
            StatisticData(
                start=hour,
                mean=sum(means) / len(means),
                min=min(lows + means),
                max=max(highs + means),
            )
        )
    return rows


def _convert(
    statistics: list[StatisticData], metadata: StatisticMetaData, unit: str
) -> list[StatisticData] | None:
    """Convert statistics from unit to the metadata's unit, or None if impossible."""
    target = metadata["unit_of_measurement"]
    if target == unit:
        return statistics
    converter = UNIT_CLASS_TO_UNIT_CONVERTER.get(metadata["unit_class"])
    if converter is None or not {unit, target} <= converter.VALID_UNITS:
        return None
    convert = converter.converter_factory(unit, target)
    return [
        StatisticData(start=row["start"], mean=convert(mean), min=convert(low), max=convert(high))
        for row in statistics
        if (mean := row.get("mean")) is not None
        and (low := row.get("min")) is not None
        and (high := row.get("max")) is not None
    ]


class MagnusHistoryImporter:
    """Imports the history of every tank on one account once."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: MagnusConfigEntry,
        coordinator: MagnusCoordinator,
        client: MagnusClient,
    ) -> None:
        """Initialize the importer."""
        self.hass = hass
        self.entry = entry
        self.coordinator = coordinator
        self.client = client
        self._lock = asyncio.Lock()
        self._done: set[str] = set()
        self._warned: set[str] = set()

    @callback
    def async_start(self) -> None:
        """Import tanks now in the background, and tanks that appear later."""
        self._async_schedule_import()
        self.entry.async_on_unload(self.coordinator.async_add_listener(self._async_schedule_import))

    @callback
    def _async_schedule_import(self) -> None:
        if self.coordinator.data.keys() - self._done:
            self.entry.async_create_background_task(
                self.hass, self.async_import_new_tanks(), f"{DOMAIN} history import"
            )

    async def async_import_new_tanks(self) -> None:
        """Import history for every tank not handled yet. Never raises."""
        async with self._lock:
            for tank_id in sorted(self.coordinator.data.keys() - self._done):
                tank = self.coordinator.data[tank_id]
                try:
                    done = await self._async_import_tank(tank)
                except MagnusAuthError:
                    self.entry.async_start_reauth(self.hass)
                    return
                except MagnusError as err:
                    # Retried after the next tank update; warn only once per tank.
                    level = logging.DEBUG if tank_id in self._warned else logging.WARNING
                    self._warned.add(tank_id)
                    LOGGER.log(level, "Could not import history for %s: %s", tank.name, err)
                    continue
                if done:
                    self._done.add(tank_id)

    async def _async_import_tank(self, tank: Tank) -> bool:
        """Import one tank. Returns False when its sensors are not ready yet."""
        targets = self._targets(tank)
        if targets is None:
            return False
        recorder = get_instance(self.hass)
        ids = {target.entity_id for target in targets}
        metadata = await recorder.async_add_executor_job(
            lambda: get_metadata(self.hass, statistic_ids=ids)
        )
        if any(target.entity_id not in metadata for target in targets):
            LOGGER.debug("Waiting for the first statistics of %s", tank.name)
            return False
        targets = [
            target
            for target in targets
            if not await recorder.async_add_executor_job(self._has_statistics_before, target)
        ]
        if not targets:
            return True

        readings = await self.client.async_get_history(tank)
        LOGGER.debug("Importing %s past readings for %s", len(readings), tank.name)
        for target in targets:
            meta = metadata[target.entity_id][1]
            statistics = _convert(
                [
                    row
                    for row in hourly_statistics(tank, readings, target.quantity.value_fn)
                    if row["start"] < target.cutoff
                ],
                meta,
                target.quantity.unit,
            )
            if statistics is None:
                LOGGER.debug(
                    "Not importing %s: unit %s", target.entity_id, meta["unit_of_measurement"]
                )
            elif statistics:
                async_import_statistics(self.hass, meta, statistics)
        return True

    def _targets(self, tank: Tank) -> list[_Target] | None:
        """Return the tank's sensors to import into, or None if one is not created yet."""
        registry = er.async_get(self.hass)
        targets: list[_Target] = []
        for quantity in QUANTITIES:
            if not quantity.importable_fn(tank):
                continue
            entity_id = registry.async_get_entity_id(
                Platform.SENSOR, DOMAIN, f"{tank.tank_id}_{quantity.key}"
            )
            if entity_id is None or (entry := registry.async_get(entity_id)) is None:
                if quantity.sensor_fn(tank) is None:
                    continue  # this tank has no such sensor
                return None
            targets.append(_Target(quantity, entity_id, _hour(entry.created_at)))
        return targets

    def _has_statistics_before(self, target: _Target) -> bool:
        """Whether the sensor has statistics before its creation hour (imported before)."""
        rows = statistics_during_period(
            self.hass, EPOCH, target.cutoff, {target.entity_id}, "hour", None, {"mean"}
        )
        return bool(rows.get(target.entity_id))
