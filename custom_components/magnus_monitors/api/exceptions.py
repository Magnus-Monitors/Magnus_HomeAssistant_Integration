"""Errors raised by the Magnus Monitors API client."""


class MagnusError(Exception):
    """Base error: the API answered with something unusable."""


class MagnusAuthError(MagnusError):
    """The token was rejected (HTTP 401 or 403)."""


class MagnusConnectionError(MagnusError):
    """The API could not be reached: network error, timeout or HTTP 5xx."""
