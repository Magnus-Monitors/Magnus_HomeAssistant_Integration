"""Config flow for Magnus Monitors: one field, the API token."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    MagnusAuthError,
    MagnusClient,
    MagnusConnectionError,
    MagnusError,
    account_id,
    normalize_token,
)
from .const import DOMAIN, LOGGER

TITLE = "Magnus Monitors"

SCHEMA = vol.Schema(
    {vol.Required(CONF_API_TOKEN): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))}
)


class MagnusConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Magnus Monitors."""

    VERSION = 1

    async def _async_check_token(self, token: str) -> dict[str, str]:
        """Call the API once; return form errors, empty when the token works."""
        if not token:
            return {"base": "invalid_auth"}
        client = MagnusClient(async_get_clientsession(self.hass), token)
        try:
            await client.async_get_tanks()
        except MagnusAuthError:
            return {"base": "invalid_auth"}
        except MagnusConnectionError:
            return {"base": "cannot_connect"}
        except MagnusError:
            LOGGER.exception("Unexpected response from Magnus Monitors")
            return {"base": "unknown"}
        except Exception:
            LOGGER.exception("Unexpected error while checking the token")
            return {"base": "unknown"}
        return {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the API token."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token = normalize_token(user_input[CONF_API_TOKEN])
            if not (errors := await self._async_check_token(token)):
                await self.async_set_unique_id(account_id(token))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=TITLE, data={CONF_API_TOKEN: token})
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Start reauthentication after the API rejected the token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new token for the same account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token = normalize_token(user_input[CONF_API_TOKEN])
            if not (errors := await self._async_check_token(token)):
                await self.async_set_unique_id(account_id(token))
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    self._get_reauth_entry(), data_updates={CONF_API_TOKEN: token}
                )
        return self.async_show_form(step_id="reauth_confirm", data_schema=SCHEMA, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Swap the token for another one on the same account."""
        errors: dict[str, str] = {}
        if user_input is not None:
            token = normalize_token(user_input[CONF_API_TOKEN])
            if not (errors := await self._async_check_token(token)):
                await self.async_set_unique_id(account_id(token))
                self._abort_if_unique_id_mismatch(reason="wrong_account")
                return self.async_update_reload_and_abort(
                    self._get_reconfigure_entry(), data_updates={CONF_API_TOKEN: token}
                )
        return self.async_show_form(step_id="reconfigure", data_schema=SCHEMA, errors=errors)
