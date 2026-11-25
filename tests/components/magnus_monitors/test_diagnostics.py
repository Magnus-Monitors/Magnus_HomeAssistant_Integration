"""Diagnostics tests."""

from collections.abc import Callable

from syrupy.assertion import SnapshotAssertion
from syrupy.filters import props

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from . import setup_integration
from .conftest import ACCOUNT, TOKEN


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_api: Callable[..., None],
    config_entry: MockConfigEntry,
    snapshot: SnapshotAssertion,
) -> None:
    """Diagnostics hold Tank models only, with token and IDs redacted."""
    await setup_integration(hass, config_entry)
    result = await get_diagnostics_for_config_entry(hass, hass_client, config_entry)
    assert result == snapshot(exclude=props("entry_id", "created_at", "modified_at"))
    text = str(result)
    for secret in (TOKEN, ACCOUNT, "A1B2C3", "D4E5F6", "G7H8I9"):
        assert secret not in text
