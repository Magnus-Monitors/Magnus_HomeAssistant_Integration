"""The Magnus Monitors integration."""

from __future__ import annotations

from homeassistant.const import CONF_API_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import MagnusClient
from .const import DOMAIN
from .coordinator import MagnusConfigEntry, MagnusCoordinator
from .dashboard import async_create_dashboard
from .frontend import async_register_card

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.EVENT, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Make the Magnus Tank card available on every dashboard."""
    await async_register_card(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: MagnusConfigEntry) -> bool:
    """Set up Magnus Monitors from a config entry."""
    client = MagnusClient(async_get_clientsession(hass), entry.data[CONF_API_TOKEN])
    coordinator = MagnusCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    hass.async_create_task(async_create_dashboard(hass, entry))

    if "recorder" in hass.config.components:
        # Imported here so the recorder is only loaded when history is in use.
        from .history import MagnusHistoryImporter

        MagnusHistoryImporter(hass, entry, coordinator, client).async_start()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MagnusConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: MagnusConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow deleting a device only once its tank has left the account."""
    return not any(
        identifier[0] == DOMAIN and identifier[1] in entry.runtime_data.data
        for identifier in device.identifiers
    )
