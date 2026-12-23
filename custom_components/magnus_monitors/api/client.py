"""Async client for the Magnus Monitors integration API."""

from __future__ import annotations

from http import HTTPStatus
import logging
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import API_URL, HISTORY_DAYS, HISTORY_URL, REQUEST_TIMEOUT
from .exceptions import MagnusAuthError, MagnusConnectionError, MagnusError
from .models import Reading, Tank, zone_from_api
from .token import normalize_token

_LOGGER = logging.getLogger(__name__)


def parse_tanks(data: Any) -> list[Tank]:
    """Turn a decoded /integration/mytanks response into Tank models, skipping bad items."""
    tanks_data = data.get("tanks") if isinstance(data, dict) else None
    if not isinstance(tanks_data, list):
        raise MagnusError("Expected an object with a list of tanks")
    tanks: list[Tank] = []
    for index, raw in enumerate(tanks_data):
        try:
            tanks.append(Tank.from_api(raw))
        except MagnusError:
            _LOGGER.debug("Skipping tank %s: no id", index)
    return tanks


def parse_history(data: Any) -> list[Reading]:
    """Turn a decoded /integration/tanks/{id}/history response into Readings.

    `days` holds one row per local day, in the response's `timezone`. Rows with
    no usable date or end_pct are skipped. The result is oldest first.
    """
    if not isinstance(data, dict) or not isinstance(data.get("days"), list):
        raise MagnusError("Expected an object with a list of days")
    zone = zone_from_api(data.get("timezone"))
    readings: list[Reading] = []
    for row in data["days"]:
        try:
            readings.append(Reading.from_api(row, zone))
        except MagnusError:
            continue
    return sorted(readings, key=lambda reading: reading.time)


class MagnusClient:
    """Reads the tanks on one Magnus Monitors account. One token covers every tank."""

    def __init__(self, session: aiohttp.ClientSession, token: str, *, url: str = API_URL) -> None:
        """Create a client."""
        self._session = session
        self._token = normalize_token(token)
        self._url = url

    async def async_get_tanks(self) -> list[Tank]:
        """Fetch every tank on the account.

        Raises MagnusAuthError, MagnusConnectionError or MagnusError.
        """
        return parse_tanks(await self._async_get_json(self._url))

    async def async_get_history(self, tank: Tank, days: int = HISTORY_DAYS) -> list[Reading]:
        """Fetch a tank's daily levels for the last `days` days, oldest first.

        Raises MagnusAuthError, MagnusConnectionError or MagnusError.
        """
        url = HISTORY_URL.format(tank_id=quote(tank.tank_id, safe=""))
        return parse_history(await self._async_get_json(url, {"days": days}))

    async def _async_get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        """GET a URL with the token and return decoded JSON. Bodies are never logged."""
        if not self._token:
            raise MagnusAuthError("Empty token")
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        try:
            async with self._session.get(
                url,
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as resp:
                if resp.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
                    raise MagnusAuthError(f"Token rejected (HTTP {resp.status})")
                if resp.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
                    raise MagnusConnectionError(f"Server error (HTTP {resp.status})")
                if resp.status != HTTPStatus.OK:
                    raise MagnusError(f"Unexpected response (HTTP {resp.status})")
                try:
                    return await resp.json(content_type=None)
                except ValueError as err:
                    raise MagnusError("Response is not JSON") from err
        except TimeoutError as err:
            raise MagnusConnectionError("Request timed out") from err
        except aiohttp.ClientError as err:
            raise MagnusConnectionError(f"Cannot connect: {type(err).__name__}") from err
