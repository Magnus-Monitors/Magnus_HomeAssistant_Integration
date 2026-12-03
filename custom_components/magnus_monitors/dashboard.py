"""Auto-create a Magnus Monitors dashboard in Lovelace on first setup."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.storage import Store

from .const import DOMAIN, LOGGER
from .coordinator import MagnusConfigEntry

DASHBOARD_URL_PATH = "magnus-monitors"
# Deterministic ID: HA derives IDs from url_path by replacing hyphens with underscores.
_DASHBOARD_ID = "magnus_monitors"
_DASHBOARDS_STORE_KEY = "lovelace_dashboards"
_STORE_VERSION = 1
_STORE_MINOR_VERSION = 1

CARD_TYPE = "custom:magnus-tank-card"


async def async_create_dashboard(hass: HomeAssistant, entry: MagnusConfigEntry) -> None:
    """Create the Magnus Monitors Lovelace dashboard if it does not exist yet."""
    try:
        await _async_create_dashboard(hass, entry)
    except Exception:  # noqa: BLE001
        LOGGER.exception("Magnus dashboard: unhandled error")


async def _async_create_dashboard(hass: HomeAssistant, entry: MagnusConfigEntry) -> None:
    entity_reg = er.async_get(hass)
    level_entity_ids = sorted(
        e.entity_id
        for e in er.async_entries_for_config_entry(entity_reg, entry.entry_id)
        if e.translation_key == "level" and not e.disabled_by
    )
    if not level_entity_ids:
        LOGGER.debug("Magnus dashboard: no level entities found, skipping")
        return

    lovelace = hass.data.get("lovelace")

    if lovelace is not None:
        mode = lovelace.get("mode") if isinstance(lovelace, dict) else getattr(lovelace, "mode", None)

        if mode == "storage":
            dashboards = lovelace.get("dashboards") if isinstance(lovelace, dict) else getattr(lovelace, "dashboards", None)

            if dashboards is not None:
                try:
                    if hasattr(dashboards, "async_items"):
                        existing = dashboards.async_items()
                    elif hasattr(dashboards, "data"):
                        existing = list(dashboards.data.values())
                    else:
                        existing = []
                    if not any(d.get("url_path") == DASHBOARD_URL_PATH for d in existing):
                        await dashboards.async_create_item({
                            "id": _DASHBOARD_ID,
                            "url_path": DASHBOARD_URL_PATH,
                            "title": "Magnus Monitors",
                            "icon": "mdi:water",
                            "show_in_sidebar": True,
                            "require_admin": False,
                            "mode": "storage",
                        })
                        LOGGER.debug("Magnus dashboard: created via collection API")
                except Exception as exc:
                    LOGGER.debug("Magnus dashboard: collection API failed: %s", exc)
                await _ensure_dashboard_config(hass, level_entity_ids)
                return

    # Fallback: write directly to storage files.
    LOGGER.debug("Magnus dashboard: using Store fallback")
    await _ensure_dashboard_registered_via_store(hass)
    await _ensure_dashboard_config(hass, level_entity_ids)


async def _ensure_dashboard_registered_via_store(hass: HomeAssistant) -> None:
    store = Store(hass, _STORE_VERSION, _DASHBOARDS_STORE_KEY, minor_version=_STORE_MINOR_VERSION)
    data = await store.async_load() or {"items": []}
    items: list[dict] = data.setdefault("items", [])
    if not any(d.get("url_path") == DASHBOARD_URL_PATH for d in items):
        items.append({
            "id": _DASHBOARD_ID,
            "url_path": DASHBOARD_URL_PATH,
            "title": "Magnus Monitors",
            "icon": "mdi:water",
            "show_in_sidebar": True,
            "require_admin": False,
            "mode": "storage",
        })
        await store.async_save(data)
        LOGGER.debug("Magnus dashboard: wrote to lovelace_dashboards store")


async def _ensure_dashboard_config(
    hass: HomeAssistant, level_entity_ids: list[str]
) -> None:
    # Look up the actual dashboard ID HA assigned (may differ from _DASHBOARD_ID).
    # HA uses the store key format "lovelace.<id>", NOT "lovelace.dashboard_<id>".
    reg_store = Store(hass, _STORE_VERSION, _DASHBOARDS_STORE_KEY, minor_version=_STORE_MINOR_VERSION)
    reg_data = await reg_store.async_load() or {"items": []}
    dashboard_id = next(
        (d["id"] for d in reg_data.get("items", []) if d.get("url_path") == DASHBOARD_URL_PATH),
        None,
    )
    if dashboard_id is None:
        LOGGER.debug("Magnus dashboard: dashboard not in registry, skipping config write")
        return

    view_store = Store(hass, _STORE_VERSION, f"lovelace.{dashboard_id}", minor_version=_STORE_MINOR_VERSION)
    if await view_store.async_load() is not None:
        return  # Never overwrite user customisations
    config = {
        "views": [{
            "title": "Tanks",
            "type": "masonry",
            "cards": [{"type": CARD_TYPE, "entity": eid} for eid in level_entity_ids],
        }]
    }
    await view_store.async_save({"config": config})
    LOGGER.debug("Magnus dashboard: wrote config with %d card(s)", len(level_entity_ids))
