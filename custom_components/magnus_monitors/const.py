"""Constants for the Magnus Monitors integration."""

from datetime import timedelta
import logging

DOMAIN = "magnus_monitors"
LOGGER = logging.getLogger(__package__)

# Tanks report a few times a day; hourly polling is plenty.
SCAN_INTERVAL = timedelta(hours=1)

# A rise of at least this many percentage points between two readings is a refill.
REFILL_MIN_RISE = 10.0
