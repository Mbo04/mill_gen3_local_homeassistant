"""Constants for the Mill Gen 3 Local integration."""

from __future__ import annotations

DOMAIN = "mill_gen3_local"
MANUFACTURER = "Mill International"

CONF_API_KEY = "api_key"

# Polling
FAST_SCAN_INTERVAL = 30  # seconds, /control-status
SLOW_REFRESH_EVERY = 10  # settings are refreshed every Nth fast poll (~5 min)

# Operation modes (POST /operation-mode)
MODE_OFF = "Off"
MODE_WEEKLY = "Weekly program"
MODE_INDEPENDENT = "Independent device"
MODE_INDIVIDUAL = "Control individually"
OPERATION_MODES = [MODE_OFF, MODE_WEEKLY, MODE_INDEPENDENT, MODE_INDIVIDUAL]

# Temperature types (POST /set-temperature)
TEMP_TYPES_SETTABLE = ["Normal", "Comfort", "Sleep", "Away"]
TEMP_TYPES_TIMER = ["Normal", "Off", "AlwaysHeating"]  # non-repeatable timers
TEMP_TYPES_WEEKLY = ["Comfort", "Sleep", "Away", "Off"]

PREDICTIVE_TYPES = ["Off", "Simple", "Advanced"]
DISPLAY_UNITS = ["Celsius", "Fahrenheit"]
CONTROLLER_TYPES = ["pid", "hysteresis_or_slow_pid"]

MIN_TEMP = 5.0
MAX_TEMP = 35.0

# Setting endpoints polled on the slow cycle.
# key in coordinator data -> endpoint
SETTING_ENDPOINTS: dict[str, str] = {
    "status": "status",
    "operation_mode": "operation-mode",
    "child_lock": "child-lock",
    "commercial_lock": "commercial-lock",
    "commercial_lock_customization": "commercial-lock-customization",
    "open_window": "open-window",
    "display_unit": "display-unit",
    "predictive_heating_type": "predictive-heating-type",
    "limited_heating_power": "limited-heating-power",
    "temperature_calibration_offset": "temperature-calibration-offset",
    "controller_type": "controller-type",
    "cloud_communication": "cloud-communication",
    "timezone_offset": "timezone-offset",
    "vacation_mode": "vacation-mode",
    "weekly_program": "weekly-program",
    "non_repeatable_timers": "non-repeatable-timers",
}

PLATFORMS = [
    "climate",
    "sensor",
    "binary_sensor",
    "switch",
    "number",
    "select",
    "button",
]
