"""Facts about the Magnus Monitors API that the parser depends on."""

from datetime import UTC

API_URL = "https://prod.magnusmonitors.com/customerapi/customer/mytanks"

# Request timeout in seconds for one API call.
REQUEST_TIMEOUT = 30

# reading.reading_date has no zone; Magnus confirmed it is UTC.
READING_TIMEZONE = UTC
READING_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

# usage.usageRate is in litres per day (confirmed: 5W30 has 1,296 L at
# 105.3 L/day = 12.3 days, matching the Magnus app).
USAGE_RATE_UNIT = "L/d"

# 2G devices report battery in volts (device.version.battery_unit == "V").
# Magnus confirmed a linear scale from 3.30 V = 0 % to 3.67 V = 100 %, clamped.
BATTERY_VOLTS_EMPTY = 3.30
BATTERY_VOLTS_FULL = 3.67

# A tank's past readings. Both take no parameters. Smoothed readings cover a
# fixed last 3 months; raw readings are up to the 500 most recent. Dates use
# READING_DATE_FORMAT, the same as reading_date.
SMOOTH_READINGS_URL = API_URL + "/{tank_id}/latestsmoothreadings"
RAW_READINGS_URL = API_URL + "/{tank_id}/latestreadings"

# A tank with this tag id, or with properties.disable_smoothing true, has
# smoothing disabled and its history comes from RAW_READINGS_URL.
SMOOTHING_DISABLED_TAG_ID = 3
