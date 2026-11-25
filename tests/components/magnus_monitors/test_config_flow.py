"""Config flow tests."""

from collections.abc import Callable
from unittest.mock import patch

from aiohttp import ClientError
import pytest

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_API_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from .conftest import ACCOUNT, DOMAIN, TOKEN, make_token


@pytest.fixture(autouse=True)
def no_setup():
    """Do not set up the entry after the flow creates it."""
    with patch("custom_components.magnus_monitors.async_setup_entry", return_value=True):
        yield


async def test_user_flow(
    hass: HomeAssistant, mock_api: Callable[..., None], aioclient_mock: AiohttpClientMocker
) -> None:
    """A valid token, pasted with Bearer and line breaks, creates the entry."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}

    pasted = f"  Bearer {TOKEN[:20]}\n{TOKEN[20:]}  \n"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: pasted}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Magnus Monitors"
    assert result["data"] == {CONF_API_TOKEN: TOKEN}
    assert result["result"].unique_id == ACCOUNT
    assert aioclient_mock.mock_calls[-1][3]["Authorization"] == f"Bearer {TOKEN}"


@pytest.mark.parametrize(
    ("response", "error"),
    [
        ({"status": 401}, "invalid_auth"),
        ({"status": 403}, "invalid_auth"),
        ({"status": 500}, "cannot_connect"),
        ({"exc": ClientError()}, "cannot_connect"),
        ({"exc": TimeoutError()}, "cannot_connect"),
        ({"status": 404}, "unknown"),
        ({"json_data": {"not": "a list"}}, "unknown"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant, mock_api: Callable[..., None], response: dict, error: str
) -> None:
    """Errors show on the form and the user can retry."""
    mock_api(**response)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}

    mock_api()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: TOKEN}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_user_flow_blank_token(hass: HomeAssistant, mock_api: Callable[..., None]) -> None:
    """A token that is only 'Bearer' and whitespace is rejected without a call."""
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: " Bearer \n"}
    )
    assert result["errors"] == {"base": "invalid_auth"}


async def test_user_flow_unexpected_exception(
    hass: HomeAssistant, mock_api: Callable[..., None]
) -> None:
    """Any other exception maps to unknown."""
    with patch(
        "custom_components.magnus_monitors.api.client.MagnusClient.async_get_tanks",
        side_effect=RuntimeError,
    ):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_API_TOKEN: TOKEN}
        )
    assert result["errors"] == {"base": "unknown"}


async def test_duplicate_account(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """The same account cannot be added twice, even with a different token."""
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: f"{TOKEN}"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """Reauth accepts a new token for the same account."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    mock_api(status=401)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: "bad"}
    )
    assert result["errors"] == {"base": "invalid_auth"}

    mock_api()
    new_token = make_token(ACCOUNT) + "x"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: f"Bearer {new_token}"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_API_TOKEN] == new_token


async def test_reauth_wrong_account(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """Reauth with another account's token aborts and keeps the old token."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: make_token("OTHER1")}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert config_entry.data[CONF_API_TOKEN] == TOKEN


async def test_reconfigure(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """Reconfigure swaps the token for the same account."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"

    mock_api(status=503)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: TOKEN}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    mock_api()
    new_token = TOKEN + "y"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: new_token}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_API_TOKEN] == new_token


async def test_reconfigure_wrong_account(
    hass: HomeAssistant, mock_api: Callable[..., None], config_entry: MockConfigEntry
) -> None:
    """Reconfigure with another account's token aborts."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_API_TOKEN: make_token("OTHER1")}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_account"
    assert config_entry.data[CONF_API_TOKEN] == TOKEN
