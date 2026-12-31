"""Public interface shared with the dashboard card."""

DOMAIN = "anycubic_print_manager"
UPSTREAM = "anycubic_ha_integration"
API_VERSION = 1
FLAGS = (
    "auto_leveling",
    "ai_detect",
    "flow_calibration",
    "vibration_compensation",
    "camera_timelapse",
)
ACTIVE = frozenset(
    {"scheduled", "powering", "preparing", "uploading", "sending", "monitoring", "cooling"}
)
PROFILES = ("PLA", "PETG", "ABS", "ASA")
GRACE = 60
