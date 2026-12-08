"""Constants for the Renpho Smart Scale integration."""

DOMAIN = "renpho_scale"

# BLE service UUIDs used by Renpho / OKOK / Chipsea based scales
# 0xFFF0: Chipsea GATT house protocol (also appears in advertisement data)
# 0xF00D: Chipsea "CSB" broadcast service data
CSB_SERVICE_DATA_UUID = "0000f00d-0000-1000-8000-00805f9b34fb"
CHIPSEA_SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"

# Known local-name prefixes of Renpho scales (case-insensitive).
# Renpho uses several OEM names depending on model and market.
RENPHO_NAME_PREFIXES = (
    "r-a0",      # R-A031, R-A032, ... classic body fat scales (OKOK protocol)
    "rn-",
    "qn-scale",  # some ES-32MD / ES-CS20M variants
    "es-",       # ES-CS20M, ES-32MD, ES-26BB, ...
    "elis",      # Renpho Elis
    "renpho",
    "ok-ks",     # some Chipsea/OKOK OEM variants
)

CONF_USERS = "users"
CONF_USER_NAME = "name"
CONF_USER_MIN_WEIGHT = "min_weight"
CONF_USER_MAX_WEIGHT = "max_weight"
CONF_USER_HEIGHT = "height"
CONF_USER_AGE = "age"
CONF_USER_SEX = "sex"
CONF_USER_ATHLETE = "athlete"
CONF_DEBUG_LOGGING = "debug_logging"
CONF_APP_COMPAT = "app_compat"

SEX_MALE = "male"
SEX_FEMALE = "female"

ATTR_UNASSIGNED = "unassigned"

# Dispatcher signal fired after every processed measurement
SIGNAL_MEASUREMENT = f"{DOMAIN}_measurement"

DEFAULT_TOLERANCE_KG = 5.0
