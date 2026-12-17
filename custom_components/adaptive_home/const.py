"""Constants for Adaptive Home Lighting."""

from __future__ import annotations

DOMAIN = "adaptive_home"
NAME = "Adaptive Home"

PLATFORMS = ["switch", "sensor", "button", "datetime"]

# --- YAML keys -------------------------------------------------------------
CONF_LIGHTS = "lights"
CONF_ENTITY_ID = "entity_id"
CONF_COLOR_TEMP_OFFSET = "color_temp_offset"
CONF_BRIGHTNESS_SCALE = "brightness_scale"
CONF_ADAPT_BRIGHTNESS = "adapt_brightness"
CONF_ADAPT_COLOR = "adapt_color"

CONF_MIN_COLOR_TEMP = "min_color_temp"
CONF_MAX_COLOR_TEMP = "max_color_temp"
CONF_MIN_BRIGHTNESS = "min_brightness"
CONF_MAX_BRIGHTNESS = "max_brightness"
CONF_DIM_START = "dim_start"
CONF_DIM_DURATION = "dim_duration"
CONF_BRIGHTEN_START = "brighten_start"
CONF_BRIGHTEN_DURATION = "brighten_duration"
CONF_CURVE = "curve"
CONF_SLEEP_BRIGHTNESS = "sleep_brightness"
CONF_SLEEP_COLOR_TEMP = "sleep_color_temp"
CONF_INTERVAL = "interval"
CONF_TRANSITION = "transition"
CONF_INITIAL_TRANSITION = "initial_transition"
CONF_SEPARATE_COMMANDS = "separate_turn_on_commands"
CONF_MANUAL_RESET = "manual_control_reset"
CONF_ADAPT_ON_TURN_ON = "adapt_on_turn_on"
CONF_ONLY_ON_TURN_ON = "only_adapt_on_turn_on"
DEFAULT_ADAPT_ON_TURN_ON = "bare_only"

CONF_WAKE_UP = "wake_up"
CONF_WAKE_UP_LIGHT = "wake_up"  # per-light flag in the lights list
CONF_WAKE_TIME_WEEKDAYS = "weekday_time"
CONF_WAKE_TIME_WEEKENDS = "weekend_time"
CONF_WAKE_DURATION = "duration"
CONF_WAKE_DAYS = "days"
CONF_WAKE_ALARM_SENSOR = "alarm_sensor"
CONF_WAKE_START_BRIGHTNESS = "start_brightness"
CONF_WAKE_END_BRIGHTNESS = "end_brightness"
CONF_WAKE_START_COLOR_TEMP = "start_color_temp"
CONF_WAKE_END_COLOR_TEMP = "end_color_temp"
CONF_WAKE_STEP = "step_seconds"
CONF_WAKE_ENDS_SLEEP = "turn_off_sleep_mode"

# --- Defaults --------------------------------------------------------------
DEFAULT_MIN_COLOR_TEMP = 2200
DEFAULT_MAX_COLOR_TEMP = 5000
DEFAULT_MIN_BRIGHTNESS = 25
DEFAULT_MAX_BRIGHTNESS = 100
DEFAULT_DIM_START = "21:00"
DEFAULT_DIM_DURATION = 90  # minutes
DEFAULT_BRIGHTEN_START = "06:30"
DEFAULT_BRIGHTEN_DURATION = 60  # minutes
DEFAULT_CURVE = "smooth"
DEFAULT_SLEEP_BRIGHTNESS = 1
DEFAULT_SLEEP_COLOR_TEMP = 2000
DEFAULT_INTERVAL = 60  # seconds
DEFAULT_TRANSITION = 30  # seconds
DEFAULT_INITIAL_TRANSITION = 1  # seconds
DEFAULT_MANUAL_RESET = 0  # minutes, 0 = only when the light turns off

DEFAULT_WAKE_TIME_WEEKDAYS = "07:00"
DEFAULT_WAKE_TIME_WEEKENDS = "09:00"
DEFAULT_WAKE_DURATION = 30  # minutes
DEFAULT_WAKE_START_BRIGHTNESS = 1
DEFAULT_WAKE_END_BRIGHTNESS = 100
DEFAULT_WAKE_START_COLOR_TEMP = 2000
DEFAULT_WAKE_END_COLOR_TEMP = 4000
DEFAULT_WAKE_STEP = 15  # seconds

BRIGHTNESS_MODES = ["clock", "sun"]

CURVES = ["linear", "smooth", "slow_start", "fast_start", "late"]


# Options-flow keys (UI setup)
CONF_NO_BRIGHTNESS = "lights_without_brightness"
CONF_NO_COLOR = "lights_without_color"
CONF_WAKE_LIGHTS = "wake_up_lights"
CONF_NO_FADE = "lights_without_fade"
CONF_USE_RGB = "lights_using_rgb"  # color as RGB instead of color temperature

# Manual-change handling (like Adaptive Lighting's take_over_control)
CONF_TAKE_OVER = "take_over_control"
CONF_TAKE_OVER_MODE = "take_over_mode"  # pause_changed | pause_all
CONF_DETECT_NON_HA = "detect_non_ha_changes"
CONF_RESET_ON_SLEEP = "reset_manual_on_sleep_change"
CONF_KEEP_MANUAL_OFF = "keep_manual_when_off"  # taken-over lights stay so after off/on
TAKE_OVER_MODES = ["pause_changed", "pause_all"]

# Wake-up alarms (config subentries)
SUBENTRY_ALARM = "wake_up_alarm"
CONF_ALARMS = "alarms"
CONF_ALARM_NAME = "name"
CONF_ALARM_DAYS = "days"
CONF_ALARM_TIME = "time"
CONF_ALARM_LIGHTS = "lights"
CONF_ALARM_FOLLOW_IPHONE = "follow_iphone"
CONF_CALIBRATION = "calibration"
CONF_ALARM_PRESENCE = "presence"
CONF_ALARM_PRESENCE_ZONE = "presence_zone"
CONF_AUTO_OFF = "auto_off"  # never | after | at
CONF_AUTO_OFF_MINUTES = "auto_off_minutes"
CONF_AUTO_OFF_TIME = "auto_off_time"
CONF_AUTO_OFF_KEEP_CHANGED = "auto_off_keep_changed"
AUTO_OFF_MODES = ["never", "after", "at"]
DEFAULT_AUTO_OFF_MINUTES = 60
DEFAULT_AUTO_OFF_TIME = "08:45:00"

# --- Services --------------------------------------------------------------
SERVICE_APPLY = "apply"
SERVICE_RESET_MANUAL = "reset_manual_control"
SERVICE_START_WAKE_UP = "start_wake_up"
SERVICE_STOP_WAKE_UP = "stop_wake_up"
SERVICE_SET_ALARM = "set_iphone_alarm"
SERVICE_SET_MANUAL = "set_manual_control"

SIGNAL_UPDATE = f"{DOMAIN}_update"
