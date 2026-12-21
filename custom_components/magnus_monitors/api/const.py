"""Facts about the Magnus Monitors API that the parser depends on."""

from datetime import UTC

# The integration API: a small, flat API built for Home Assistant. The customer
# comes from the token alone, and only active tanks are returned.
API_BASE_URL = "https://prod.magnusmonitors.com/customerapi/integration"
API_URL = API_BASE_URL + "/mytanks"

# Request timeout in seconds for one API call.
REQUEST_TIMEOUT = 30

# read_at is ISO 8601 in UTC. A value with no zone is taken as UTC.
READING_TIMEZONE = UTC

# usage_l_per_day is in litres per day.
USAGE_RATE_UNIT = "L/d"

# Monitors report the battery in volts (battery_unit == "V"). Magnus confirmed a
# linear scale from 3.30 V = 0 % to 3.67 V = 100 %, clamped.
BATTERY_VOLTS_EMPTY = 3.30
BATTERY_VOLTS_FULL = 3.67

# A tank's past levels, one row per local day, oldest first. `days` is 1-365;
# the API default is 90. Magnus applies smoothing where the tank has it on.
HISTORY_URL = API_BASE_URL + "/tanks/{tank_id}/history"
HISTORY_DAYS = 90
