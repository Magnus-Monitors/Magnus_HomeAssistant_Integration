"""The bundled card is served and loaded on every dashboard."""

from collections.abc import Callable
import json
from pathlib import Path
import re

from custom_components.magnus_monitors.frontend import async_register_card
from homeassistant.components.frontend import DATA_EXTRA_MODULE_URL
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from . import setup_integration
from .conftest import DOMAIN, make_token

COMPONENT = Path(__file__).parents[3] / "custom_components" / DOMAIN
CARD_URL = "/magnus_monitors_static/magnus-tank-card.js?v=0.4.1"


async def test_card_registered_once(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """The card URL is added once, even with two accounts."""
    await setup_integration(hass, config_entry)
    second = MockConfigEntry(
        domain=DOMAIN, data={CONF_API_TOKEN: make_token("OTHER1")}, unique_id="OTHER1"
    )
    await setup_integration(hass, second)
    await async_register_card(hass)
    urls = [url for url in hass.data[DATA_EXTRA_MODULE_URL].urls if "magnus" in url]
    assert urls == [CARD_URL]


async def test_card_files_served(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
) -> None:
    """The card and its logo are served from the integration."""
    await setup_integration(hass, config_entry)
    client = await hass_client()
    resp = await client.get(CARD_URL)
    assert resp.status == 200
    assert 'customElements.define("magnus-tank-card"' in await resp.text()
    resp = await client.get("/magnus_monitors_static/magnus-logo.png")
    assert resp.status == 200
    assert (await resp.read())[:4] == b"\x89PNG"


def test_card_version_matches_manifest() -> None:
    """CARD_VERSION in the card equals the manifest version."""
    manifest = json.loads((COMPONENT / "manifest.json").read_text())
    card = (COMPONENT / "www" / "magnus-tank-card.js").read_text()
    match = re.search(r'const CARD_VERSION = "([^"]+)"', card)
    assert match
    assert match.group(1) == manifest["version"]


def test_brand_images() -> None:
    """The integration ships its own icon in both sizes."""
    for name, size in (("icon.png", 256), ("icon@2x.png", 512)):
        data = (COMPONENT / "brand" / name).read_bytes()
        assert data[:4] == b"\x89PNG"
        assert int.from_bytes(data[16:20], "big") == size
        assert int.from_bytes(data[20:24], "big") == size
