"""History import stays off without the recorder."""

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from . import setup_integration


async def test_no_history_without_recorder(
    hass: HomeAssistant,
    mock_api: None,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """Without the recorder no history is requested."""
    await setup_integration(hass, config_entry)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert all("/history" not in str(call[1]) for call in aioclient_mock.mock_calls)
