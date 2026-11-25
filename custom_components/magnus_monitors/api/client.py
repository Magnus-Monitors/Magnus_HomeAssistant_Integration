"""Async client for the Magnus Monitors customer API."""

from __future__ import annotations

from http import HTTPStatus
import logging
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import API_URL, RAW_READINGS_URL, REQUEST_TIMEOUT, SMOOTH_READINGS_URL
from .exceptions import MagnusAuthError, MagnusConnectionError, MagnusError
from .models import Reading, Tank
from .token import normalize_token

_LOGGER = logging.getLogger(__name__)


def parse_tanks(data: Any) -> list[Tank]:
    """Turn a decoded /mytanks response into Tank models, skipping bad items."""
    if not isinstance(data, list):
        raise MagnusError("Expected a list of tanks")
    tanks: list[Tank] = []
    for index, raw in enumerate(data):
        try:
            tanks.append(Tank.from_api(raw))
        except MagnusError:
            _LOGGER.debug("Skipping tank %s: no id", index)
    return tanks


def _sorted_readings(pairs: Any) -> list[Reading]:
    """Build Readings from (date, percent) pairs, skipping bad ones, oldest first."""
    readings: list[Reading] = []
    for date, percent in pairs:
        try:
            readings.append(Reading.from_api(date, percent))
        except MagnusError:
            continue
    return sorted(readings, key=lambda reading: reading.time)


def _split(value: Any) -> list[str]:
    return [part.strip() for part in value.split(",")] if isinstance(value, str) else []


def parse_smooth_readings(data: Any) -> list[Reading]:
    """Turn a decoded latestsmoothreadings response into Readings.

    The response is a list with one object whose `date` and `smoothVal` are
    comma-separated strings, paired by position, or null when there is no data.
    """
    if not isinstance(data, list):
        raise MagnusError("Expected a list of smoothed readings")
    if not data or not isinstance(data[0], dict):
        return []
    return _sorted_readings(
        zip(_split(data[0].get("date")), _split(data[0].get("smoothVal")), strict=False)
    )


def parse_raw_readings(data: Any) -> list[Reading]:
    """Turn a decoded latestreadings response into Readings.

    The response is an object of date -> percent, or [] when there is no data.
    """
    if data == []:
        return []
    if not isinstance(data, dict):
        raise MagnusError("Expected an object of readings")
    return _sorted_readings(data.items())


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

    async def async_get_history(self, tank: Tank) -> list[Reading]:
        """Fetch every past reading the API has for a tank, oldest first.

        Tanks with smoothing enabled use the smoothed readings and fall back to
        the raw readings when those are empty, like the Magnus app. Tanks with
        smoothing disabled use the raw readings.
        Raises MagnusAuthError, MagnusConnectionError or MagnusError.
        """
        if not tank.smoothing_disabled:
            url = SMOOTH_READINGS_URL.format(tank_id=quote(tank.tank_id, safe=""))
            if readings := parse_smooth_readings(await self._async_get_json(url)):
                return readings
        url = RAW_READINGS_URL.format(tank_id=quote(tank.tank_id, safe=""))
        return parse_raw_readings(await self._async_get_json(url))

    async def _async_get_json(self, url: str) -> Any:
        """GET a URL with the token and return decoded JSON. Bodies are never logged."""
        if not self._token:
            raise MagnusAuthError("Empty token")
        headers = {"Authorization": f"Bearer {self._token}", "Accept": "application/json"}
        try:
            async with self._session.get(
                url,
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
