"""Fixtures for Magnus Monitors tests.

API calls go through the integration's own API client against Home
Assistant's aiohttp mocker, fed with a copy of a live response.
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Generator
import copy
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from syrupy.assertion import SnapshotAssertion

# Import before the hass fixture puts the plugin's own custom_components
# package on sys.path, so ours is the one cached in sys.modules.
import custom_components.magnus_monitors  # noqa: F401
from custom_components.magnus_monitors.api.const import API_URL
from homeassistant.const import CONF_API_TOKEN, Platform
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.syrupy import HomeAssistantSnapshotExtension
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

DOMAIN = "magnus_monitors"
ACCOUNT = "ADF072"


def make_token(sub: str = ACCOUNT) -> str:
    """Build an unsigned JWT-shaped token with the given `sub` (never a live token)."""
    claims = base64.urlsafe_b64encode(json.dumps({"sub": sub}).encode()).decode()
    return f"eyJ0eXAiOiJKV1QifQ.{claims.rstrip('=')}.c2ln"


TOKEN = make_token()

# A HAWKi-style tank: battery as a 0-1 fraction with no unit, no usage block,
# and no open events.
HAWKI_TANK: dict[str, Any] = {
    "id": "G7H8I9",
    "name": "Garage",
    "threshold": 20,
    "reading": {"percent": 63.5, "volume": 571.5, "reading_date": "2026-11-13 06:00:00"},
    "params": {"capacity": 900},
    "properties": {"content_type": "Heating Oil"},
    "device": {"battery": 0.83},
    "state": [],
    "usage": None,
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/ in every test."""


@pytest.fixture
def platforms() -> list[Platform]:
    """Platforms to load; snapshot tests narrow this to one."""
    return [Platform.BINARY_SENSOR, Platform.EVENT, Platform.SENSOR]


@pytest.fixture(autouse=True)
def mock_platforms(platforms: list[Platform]) -> Generator[None]:
    """Patch the platform list."""
    with patch("custom_components.magnus_monitors.PLATFORMS", platforms):
        yield


@pytest.fixture
def tanks_json() -> list[dict[str, Any]]:
    """Two live 2G tanks plus a HAWKi-style tank."""
    live = json.loads((Path(__file__).parent / "fixtures" / "mytanks.json").read_text())
    return [*copy.deepcopy(live), copy.deepcopy(HAWKI_TANK)]


@pytest.fixture
def mock_api(
    aioclient_mock: AiohttpClientMocker, tanks_json: list[dict[str, Any]]
) -> Callable[..., None]:
    """Serve tanks_json; call the returned function to change the response."""

    def respond(json_data: Any = None, *, status: int = 200, exc: Exception | None = None) -> None:
        aioclient_mock.clear_requests()
        aioclient_mock.get(
            API_URL,
            json=tanks_json if json_data is None and exc is None else json_data,
            status=status,
            exc=exc,
        )

    respond()
    return respond


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A configured Magnus Monitors account."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Magnus Monitors",
        data={CONF_API_TOKEN: TOKEN},
        unique_id=ACCOUNT,
    )


@pytest.fixture
def snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Serialize registry entries and states the way Home Assistant core does."""
    return snapshot.use_extension(HomeAssistantSnapshotExtension)
