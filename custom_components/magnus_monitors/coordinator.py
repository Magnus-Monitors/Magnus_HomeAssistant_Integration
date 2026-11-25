"""Data update coordinator for Magnus Monitors."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    MagnusAuthError,
    MagnusClient,
    MagnusConnectionError,
    MagnusError,
    Tank,
)
from .const import DOMAIN, LOGGER, SCAN_INTERVAL

type MagnusConfigEntry = ConfigEntry[MagnusCoordinator]


class MagnusCoordinator(DataUpdateCoordinator[dict[str, Tank]]):
    """Polls the account's tanks once an hour."""

    config_entry: MagnusConfigEntry

    def __init__(self, hass: HomeAssistant, entry: MagnusConfigEntry, client: MagnusClient) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> dict[str, Tank]:
        """Fetch tanks and drop devices for tanks that left the account."""
        try:
            tanks = await self.client.async_get_tanks()
        except MagnusAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except MagnusConnectionError as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="cannot_connect") from err
        except MagnusError as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="unknown") from err

        data = {tank.tank_id: tank for tank in tanks}
        self._remove_stale_devices(data)
        return data

    def _remove_stale_devices(self, data: dict[str, Tank]) -> None:
        device_registry = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(
            device_registry, self.config_entry.entry_id
        ):
            tank_ids = {i[1] for i in device.identifiers if i[0] == DOMAIN}
            if tank_ids and not tank_ids & data.keys():
                device_registry.async_update_device(
                    device.id, remove_config_entry_id=self.config_entry.entry_id
                )
