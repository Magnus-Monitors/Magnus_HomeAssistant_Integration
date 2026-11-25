"""Client for the Magnus Monitors API."""

from .client import MagnusClient, parse_raw_readings, parse_smooth_readings, parse_tanks
from .exceptions import MagnusAuthError, MagnusConnectionError, MagnusError
from .models import Reading, Tank
from .token import account_id, normalize_token

__all__ = [
    "MagnusAuthError",
    "MagnusClient",
    "MagnusConnectionError",
    "MagnusError",
    "Reading",
    "Tank",
    "account_id",
    "normalize_token",
    "parse_raw_readings",
    "parse_smooth_readings",
    "parse_tanks",
]
