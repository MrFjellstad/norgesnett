"""Constants for Norgesnett."""

# Base component constants
NAME = "Norgesnett"
DOMAIN = "norgesnett"
DOMAIN_DATA = f"{DOMAIN}_data"
VERSION = "0.0.1"

ATTRIBUTION = "Data provided by https://api.aenergi.no/Glitrenett/gridtariff/api/1"
ISSUE_URL = "https://github.com/MrFjellstad/norgesnett/issues"

# Icons
ICON = "mdi:format-quote-close"

# Device classes
BINARY_SENSOR_DEVICE_CLASS = "connectivity"

# Platforms
BINARY_SENSOR = "binary_sensor"
SENSOR = "sensor"
SWITCH = "switch"
# PLATFORMS = [BINARY_SENSOR, SENSOR, SWITCH]
PLATFORMS = [SENSOR]


# Configuration and options
CONF_ENABLED = "enabled"
CONF_CUSTOMER_ID = "customer_id"
CONF_API_KEY = "api_key"
CONF_METERINGPOINT_ID = "meteringpoint_id"

# Defaults
DEFAULT_NAME = DOMAIN

API_TARIFFS_URL = (
    "https://api.aenergi.no/Glitrenett/gridtariff/api/1"
    "/tariffquery/meteringpointsgridtariffs"
)

STARTUP_MESSAGE = f"""
-------------------------------------------------------------------
{NAME}
Version: {VERSION}
This is a custom integration!
If you have any issues with this you need to open an issue here:
{ISSUE_URL}
-------------------------------------------------------------------
"""
