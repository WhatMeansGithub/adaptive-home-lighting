"""UI setup for Adaptive Home Lighting.

- Setup: pick the lights.
- Configure (options): a menu of full-width forms, one per topic, each field
  with a short description.
- "Add wake-up alarm" (subentries): as many alarms as you like, each with its
  own days, time, lights, presence condition and sunrise ramp.
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import selector

from .const import (
    BRIGHTNESS_MODES,
    CONF_ADAPT_ON_TURN_ON,
    CONF_ALARM_DAYS,
    CONF_ALARM_FOLLOW_IPHONE,
    CONF_ALARM_LIGHTS,
    CONF_ALARM_NAME,
    CONF_ALARM_PRESENCE,
    CONF_ALARM_PRESENCE_ZONE,
    CONF_ALARM_TIME,
    CONF_AUTO_OFF,
    CONF_AUTO_OFF_KEEP_CHANGED,
    CONF_AUTO_OFF_MINUTES,
    CONF_AUTO_OFF_TIME,
    AUTO_OFF_MODES,
    DEFAULT_AUTO_OFF_MINUTES,
    DEFAULT_AUTO_OFF_TIME,
    CONF_CALIBRATION,
    CONF_DETECT_NON_HA,
    CONF_INITIAL_TRANSITION,
    CONF_INTERVAL,
    CONF_LIGHTS,
    CONF_MANUAL_RESET,
    CONF_NO_BRIGHTNESS,
    CONF_NO_COLOR,
    CONF_NO_FADE,
    CONF_USE_RGB,
    CONF_ONLY_ON_TURN_ON,
    CONF_RESET_ON_SLEEP,
    CONF_KEEP_MANUAL_OFF,
    CONF_SEPARATE_COMMANDS,
    CONF_TAKE_OVER,
    CONF_TAKE_OVER_MODE,
    CONF_TRANSITION,
    CONF_WAKE_ALARM_SENSOR,
    CONF_WAKE_DURATION,
    CONF_WAKE_END_BRIGHTNESS,
    CONF_WAKE_END_COLOR_TEMP,
    CONF_WAKE_ENDS_SLEEP,
    CONF_WAKE_START_BRIGHTNESS,
    CONF_WAKE_START_COLOR_TEMP,
    CURVES,
    DEFAULT_ADAPT_ON_TURN_ON,
    DEFAULT_INITIAL_TRANSITION,
    DEFAULT_INTERVAL,
    DEFAULT_MANUAL_RESET,
    DEFAULT_TRANSITION,
    DEFAULT_WAKE_DURATION,
    DEFAULT_WAKE_END_BRIGHTNESS,
    DEFAULT_WAKE_END_COLOR_TEMP,
    DEFAULT_WAKE_START_BRIGHTNESS,
    DEFAULT_WAKE_START_COLOR_TEMP,
    DOMAIN,
    NAME,
    SUBENTRY_ALARM,
    TAKE_OVER_MODES,
)

_LOGGER = logging.getLogger(__name__)

SETUP_URL = {
    "setup_url": "https://github.com/WhatMeansGithub/adaptive-home-lighting#5-iphone-alarm--wake-up"
}

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

LIGHTS = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="light", multiple=True)
)
BOOL = selector.BooleanSelector()
TIME = selector.TimeSelector()


def _num(
    minimum: float,
    maximum: float,
    step: float,
    unit: str,
    mode: selector.NumberSelectorMode = selector.NumberSelectorMode.SLIDER,
) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum, max=maximum, step=step, unit_of_measurement=unit, mode=mode
        )
    )


def _choice(options: list[str], key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=key,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


BOX = selector.NumberSelectorMode.BOX
PERCENT = _num(1, 100, 1, "%")
KELVIN = _num(1500, 6500, 50, "K")
DURATION = _num(0, 240, 5, "min")
OFFSET = _num(-180, 180, 5, "min", BOX)


def _flatten(user_input: dict[str, Any]) -> dict[str, Any]:
    """Sections come back nested: flatten them."""
    flat: dict[str, Any] = {}
    for key, value in user_input.items():
        if isinstance(value, dict) and key not in (CONF_CALIBRATION,):
            flat.update(value)
        else:
            flat[key] = value
    return flat


def _opt(values: dict[str, Any], key: str, default: Any = None) -> vol.Optional:
    """Optional field pre-filled with the current value (or default)."""
    value = values.get(key, default)
    if value in (None, "", []) and default in (None, "", []):
        return vol.Optional(key)
    return vol.Optional(key, default=value if value not in (None, "") else default)


class AdaptiveHomeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Setup: pick the lights."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the lights (individual bulbs or light groups)."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_LIGHTS):
                errors[CONF_LIGHTS] = "no_lights"
            else:
                return self.async_create_entry(
                    title=NAME, data={CONF_LIGHTS: user_input[CONF_LIGHTS]}
                )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_LIGHTS): LIGHTS}),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(_config_entry: ConfigEntry) -> OptionsFlow:
        """Settings."""
        return AdaptiveHomeOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Wake-up alarms."""
        return {SUBENTRY_ALARM: WakeAlarmFlow}


# ---------------------------------------------------------------------------
# Settings (options flow)
# ---------------------------------------------------------------------------
class AdaptiveHomeOptionsFlow(OptionsFlow):
    """A menu of settings pages."""

    def __init__(self) -> None:
        """Start."""
        self._calibrating = False
        self._cal_fields: dict[str, tuple[str, str]] = {}
        self._cal_values: dict[str, dict[str, float]] = {}
        self._reference: dict[str, float] = {}

    @property
    def _current(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    def _save(self, changes: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data={**self.config_entry.options, **changes})

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=[
                "schedule",
                "sun",
                "color_sleep",
                "calibrate",
                "manual",
                "lights",
                "advanced",
            ],
        )

    # --- Brightness schedule -------------------------------------------------
    async def async_step_schedule(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """When it gets brighter and darker."""
        from . import SCHEDULE_DEFAULTS  # noqa: PLC0415

        if user_input is not None:
            return self._save(_flatten(user_input))
        cur = {**SCHEDULE_DEFAULTS, **self._current}
        for key in ("brighten_start", "dim_start"):
            cur[key] = str(cur[key])
        schema = vol.Schema(
            {
                vol.Required("morning"): section(
                    vol.Schema(
                        {
                            _opt(cur, "morning_follows"): _choice(BRIGHTNESS_MODES, "morning_follows"),
                            _opt(cur, "brighten_start"): TIME,
                            _opt(cur, "brighten_duration"): DURATION,
                        }
                    ),
                    {"collapsed": False},
                ),
                vol.Required("evening"): section(
                    vol.Schema(
                        {
                            _opt(cur, "evening_follows"): _choice(BRIGHTNESS_MODES, "evening_follows"),
                            _opt(cur, "dim_start"): TIME,
                            _opt(cur, "dim_duration"): DURATION,
                        }
                    ),
                    {"collapsed": False},
                ),
                vol.Required("levels"): section(
                    vol.Schema(
                        {
                            _opt(cur, "max_brightness"): PERCENT,
                            _opt(cur, "min_brightness"): PERCENT,
                            _opt(cur, "curve"): _choice(CURVES, "curve"),
                        }
                    ),
                    {"collapsed": False},
                ),
            }
        )
        return self.async_show_form(step_id="schedule", data_schema=schema)

    # --- Sunrise and sunset --------------------------------------------------
    async def async_step_sun(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Shift the sun: offsets, latest sunrise / earliest sunset, and what they affect."""
        from . import SCHEDULE_DEFAULTS  # noqa: PLC0415

        if user_input is not None:
            data = dict(user_input)
            # An emptied time field is left out: that means "use the real sun".
            for key in ("earliest_sunset", "latest_sunrise"):
                data.setdefault(key, "")
            return self._save(data)
        cur = {**SCHEDULE_DEFAULTS, **self._current}
        fields: dict[Any, Any] = {
            _opt(cur, "sunrise_offset"): OFFSET,
            _opt(cur, "sunset_offset"): OFFSET,
        }
        for key in ("latest_sunrise", "earliest_sunset"):
            value = cur.get(key)
            marker = (
                vol.Optional(key, description={"suggested_value": str(value)})
                if value
                else vol.Optional(key)
            )
            fields[marker] = TIME
        fields[_opt(cur, "sun_adjust_color", True)] = BOOL
        fields[_opt(cur, "sun_adjust_brightness", True)] = BOOL
        return self.async_show_form(step_id="sun", data_schema=vol.Schema(fields))

    # --- Color and sleep -----------------------------------------------------
    async def async_step_color_sleep(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Color range and sleep mode values."""
        from . import SCHEDULE_DEFAULTS  # noqa: PLC0415

        if user_input is not None:
            return self._save(_flatten(user_input))
        cur = {**SCHEDULE_DEFAULTS, **self._current}
        schema = vol.Schema(
            {
                vol.Required("color"): section(
                    vol.Schema(
                        {
                            _opt(cur, "min_color_temp"): KELVIN,
                            _opt(cur, "max_color_temp"): KELVIN,
                        }
                    ),
                    {"collapsed": False},
                ),
                vol.Required("sleep"): section(
                    vol.Schema(
                        {
                            _opt(cur, "sleep_brightness"): PERCENT,
                            _opt(cur, "sleep_color_temp"): _num(1000, 6500, 50, "K"),
                            _opt(cur, "sleep_use_rgb", False): BOOL,
                            _opt(cur, "sleep_rgb_color"): selector.ColorRGBSelector(),
                        }
                    ),
                    {"collapsed": False},
                ),
            }
        )
        return self.async_show_form(step_id="color_sleep", data_schema=schema)

    # --- Calibration ---------------------------------------------------------
    def _controller(self):  # noqa: ANN202
        return self.hass.data.get(DOMAIN)

    async def async_step_calibrate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Adjust each bulb while all lights show the same reference color."""
        from .controller import (  # noqa: PLC0415
            S_CAL_BRIGHTNESS,
            S_CAL_COLOR_TEMP,
            S_CALIBRATION,
            offset_key,
            scale_key,
        )

        controller = self._controller()
        if controller is None:
            return self.async_abort(reason="not_loaded")

        if not self._calibrating:
            self._calibrating = True
            saved = self._current.get(CONF_CALIBRATION) or {}
            bulbs = sorted(controller.managed_lights())
            self._cal_values = {
                eid: {
                    "offset": float(saved.get(eid, {}).get("offset", 0)),
                    "scale": float(saved.get(eid, {}).get("scale", 100)),
                }
                for eid in bulbs
            }
            self._reference = {
                "reference_color": float(controller.settings.get(S_CAL_COLOR_TEMP, 2700)),
                "reference_brightness": float(controller.settings.get(S_CAL_BRIGHTNESS, 60)),
            }
            self._cal_fields = {}
            for eid in bulbs:
                state = self.hass.states.get(eid)
                label = (
                    state.attributes.get("friendly_name") if state else None
                ) or eid
                self._cal_fields[f"{label} · color offset"] = (eid, "offset")
                self._cal_fields[f"{label} · brightness"] = (eid, "scale")
            await controller.async_set(S_CALIBRATION, True)
        # The full-page settings preview changes live through this mapping.
        controller.cal_fields = self._cal_fields

        if user_input is not None:
            flat = _flatten(user_input)
            self._reference["reference_color"] = float(flat.get("reference_color", 2700))
            self._reference["reference_brightness"] = float(
                flat.get("reference_brightness", 60)
            )
            for field_key, (eid, kind) in self._cal_fields.items():
                if field_key in flat:
                    self._cal_values[eid][kind] = float(flat[field_key])
            for eid, values in self._cal_values.items():
                controller.settings[offset_key(eid)] = values["offset"]
                controller.settings[scale_key(eid)] = values["scale"]
            controller.settings[S_CAL_COLOR_TEMP] = self._reference["reference_color"]
            controller.settings[S_CAL_BRIGHTNESS] = self._reference["reference_brightness"]
            await controller.async_apply(transition=1, force=True)
            if flat.get("finish"):
                self._calibrating = False
                controller.cal_fields = {}
                await controller.async_set(S_CALIBRATION, False)
                return self._save({CONF_CALIBRATION: self._cal_values})

        bulb_fields: dict[Any, Any] = {}
        for field_key, (eid, kind) in self._cal_fields.items():
            value = self._cal_values[eid][kind]
            if kind == "offset":
                bulb_fields[vol.Optional(field_key, default=value)] = _num(
                    -2500, 2500, 50, "K"
                )
            else:
                bulb_fields[vol.Optional(field_key, default=value)] = _num(
                    10, 200, 1, "%"
                )
        schema = vol.Schema(
            {
                vol.Required("reference"): section(
                    vol.Schema(
                        {
                            vol.Optional(
                                "reference_color",
                                default=self._reference["reference_color"],
                            ): KELVIN,
                            vol.Optional(
                                "reference_brightness",
                                default=self._reference["reference_brightness"],
                            ): PERCENT,
                        }
                    ),
                    {"collapsed": False},
                ),
                **bulb_fields,
                vol.Optional("finish", default=False): BOOL,
            }
        )
        return self.async_show_form(step_id="calibrate", data_schema=schema)

    @callback
    def async_remove(self) -> None:
        """Dialog closed: if calibration wasn't saved, put everything back."""
        if not self._calibrating:
            return
        self._calibrating = False
        controller = self._controller()
        if controller is None:
            return
        controller.cal_fields = {}
        from .controller import S_CALIBRATION, offset_key, scale_key  # noqa: PLC0415

        saved = self._current.get(CONF_CALIBRATION) or {}
        for eid in self._cal_values:
            controller.settings[offset_key(eid)] = float(saved.get(eid, {}).get("offset", 0))
            controller.settings[scale_key(eid)] = float(saved.get(eid, {}).get("scale", 100))
        self.hass.async_create_task(controller.async_set(S_CALIBRATION, False))

    # --- Manual changes ------------------------------------------------------
    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """What happens when you change a light yourself."""
        if user_input is not None:
            return self._save(user_input)
        cur = self._current
        schema = vol.Schema(
            {
                _opt(cur, CONF_TAKE_OVER, True): BOOL,
                _opt(cur, CONF_TAKE_OVER_MODE, "pause_changed"): _choice(
                    TAKE_OVER_MODES, CONF_TAKE_OVER_MODE
                ),
                _opt(cur, CONF_ADAPT_ON_TURN_ON, DEFAULT_ADAPT_ON_TURN_ON): _choice(
                    ["bare_only", "always"], CONF_ADAPT_ON_TURN_ON
                ),
                _opt(cur, CONF_KEEP_MANUAL_OFF, False): BOOL,
                _opt(cur, CONF_DETECT_NON_HA, False): BOOL,
                _opt(cur, CONF_MANUAL_RESET, DEFAULT_MANUAL_RESET): _num(
                    0, 720, 5, "min", BOX
                ),
                _opt(cur, CONF_RESET_ON_SLEEP, True): BOOL,
                _opt(cur, CONF_ONLY_ON_TURN_ON, False): BOOL,
            }
        )
        return self.async_show_form(step_id="manual", data_schema=schema)

    # --- Lights --------------------------------------------------------------
    async def async_step_lights(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Which lights take part, and how."""
        errors: dict[str, str] = {}
        cur = self._current
        if user_input is not None:
            if not user_input.get(CONF_LIGHTS):
                errors[CONF_LIGHTS] = "no_lights"
            else:
                data = dict(user_input)
                for key in (CONF_NO_BRIGHTNESS, CONF_NO_COLOR, CONF_NO_FADE, CONF_USE_RGB):
                    data.setdefault(key, [])
                return self._save(data)
        schema = vol.Schema(
            {
                vol.Required(CONF_LIGHTS, default=cur.get(CONF_LIGHTS, [])): LIGHTS,
                _opt(cur, CONF_NO_BRIGHTNESS, []): LIGHTS,
                _opt(cur, CONF_NO_COLOR, []): LIGHTS,
                _opt(cur, CONF_USE_RGB, []): LIGHTS,
                _opt(cur, CONF_NO_FADE, []): LIGHTS,
            }
        )
        return self.async_show_form(step_id="lights", data_schema=schema, errors=errors)

    # --- Advanced ------------------------------------------------------------
    async def async_step_advanced(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Fades, timing, and the alarm sensor."""
        if user_input is not None:
            data = dict(user_input)
            data.setdefault(CONF_WAKE_ALARM_SENSOR, "")
            return self._save(data)
        cur = self._current
        schema = vol.Schema(
            {
                _opt(cur, CONF_TRANSITION, DEFAULT_TRANSITION): _num(0, 600, 1, "s", BOX),
                _opt(cur, CONF_INTERVAL, DEFAULT_INTERVAL): _num(10, 3600, 1, "s", BOX),
                _opt(cur, CONF_INITIAL_TRANSITION, DEFAULT_INITIAL_TRANSITION): _num(
                    0, 60, 0.5, "s", BOX
                ),
                _opt(cur, CONF_SEPARATE_COMMANDS, False): BOOL,
                _opt(cur, CONF_WAKE_ENDS_SLEEP, True): BOOL,
                _opt(cur, CONF_WAKE_ALARM_SENSOR): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=["sensor", "input_datetime"])
                ),
            }
        )
        return self.async_show_form(
            step_id="advanced", data_schema=schema, description_placeholders=SETUP_URL
        )


# ---------------------------------------------------------------------------
# Wake-up alarms (subentries)
# ---------------------------------------------------------------------------
class WakeAlarmFlow(ConfigSubentryFlow):
    """Add or change a wake-up alarm."""

    def _schema(self, cur: dict[str, Any]) -> vol.Schema:
        entry = self._get_entry()
        default_lights = cur.get(CONF_ALARM_LIGHTS) or list(
            {**entry.data, **entry.options}.get(CONF_LIGHTS) or []
        )
        return vol.Schema(
            {
                vol.Required(CONF_ALARM_NAME, default=cur.get(CONF_ALARM_NAME, "")): selector.TextSelector(),
                vol.Required(CONF_ALARM_TIME, default=cur.get(CONF_ALARM_TIME, "07:00:00")): TIME,
                vol.Optional(CONF_ALARM_DAYS, default=cur.get(CONF_ALARM_DAYS, [])): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=WEEKDAYS,
                        multiple=True,
                        translation_key="weekday",
                        mode=selector.SelectSelectorMode.LIST,
                    )
                ),
                vol.Required(CONF_ALARM_LIGHTS, default=default_lights): LIGHTS,
                vol.Optional(
                    CONF_ALARM_FOLLOW_IPHONE, default=cur.get(CONF_ALARM_FOLLOW_IPHONE, True)
                ): BOOL,
                vol.Required("presence_section"): section(
                    vol.Schema(
                        {
                            _opt(cur, CONF_ALARM_PRESENCE, []): selector.EntitySelector(
                                selector.EntitySelectorConfig(
                                    domain=[
                                        "person",
                                        "device_tracker",
                                        "zone",
                                        "binary_sensor",
                                        "input_boolean",
                                    ],
                                    multiple=True,
                                )
                            ),
                            _opt(cur, CONF_ALARM_PRESENCE_ZONE, "zone.home"): selector.EntitySelector(
                                selector.EntitySelectorConfig(domain="zone")
                            ),
                        }
                    ),
                    {"collapsed": not cur.get(CONF_ALARM_PRESENCE)},
                ),
                vol.Required("auto_off_section"): section(
                    vol.Schema(
                        {
                            _opt(cur, CONF_AUTO_OFF, "never"): _choice(AUTO_OFF_MODES, CONF_AUTO_OFF),
                            _opt(cur, CONF_AUTO_OFF_MINUTES, DEFAULT_AUTO_OFF_MINUTES): _num(5, 480, 5, "min", BOX),
                            _opt(cur, CONF_AUTO_OFF_TIME, DEFAULT_AUTO_OFF_TIME): TIME,
                            _opt(cur, CONF_AUTO_OFF_KEEP_CHANGED, True): BOOL,
                        }
                    ),
                    {"collapsed": cur.get(CONF_AUTO_OFF, "never") == "never"},
                ),
                vol.Required("ramp"): section(
                    vol.Schema(
                        {
                            _opt(cur, CONF_WAKE_DURATION, DEFAULT_WAKE_DURATION): _num(5, 90, 5, "min"),
                            _opt(cur, CONF_WAKE_START_BRIGHTNESS, DEFAULT_WAKE_START_BRIGHTNESS): PERCENT,
                            _opt(cur, CONF_WAKE_END_BRIGHTNESS, DEFAULT_WAKE_END_BRIGHTNESS): PERCENT,
                            _opt(cur, CONF_WAKE_START_COLOR_TEMP, DEFAULT_WAKE_START_COLOR_TEMP): _num(1000, 6500, 50, "K"),
                            _opt(cur, CONF_WAKE_END_COLOR_TEMP, DEFAULT_WAKE_END_COLOR_TEMP): _num(1000, 6500, 50, "K"),
                        }
                    ),
                    {"collapsed": True},
                ),
            }
        )

    @staticmethod
    def _validate(data: dict[str, Any]) -> dict[str, str]:
        errors: dict[str, str] = {}
        if not str(data.get(CONF_ALARM_NAME, "")).strip():
            errors[CONF_ALARM_NAME] = "no_name"
        if not data.get(CONF_ALARM_DAYS) and not data.get(CONF_ALARM_FOLLOW_IPHONE):
            errors[CONF_ALARM_DAYS] = "no_days"
        if not data.get(CONF_ALARM_LIGHTS):
            errors[CONF_ALARM_LIGHTS] = "no_lights"
        return errors

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Add an alarm."""
        errors: dict[str, str] = {}
        cur: dict[str, Any] = {}
        if user_input is not None:
            cur = _flatten(user_input)
            errors = self._validate(cur)
            if not errors:
                name = str(cur.pop(CONF_ALARM_NAME)).strip()
                cur.setdefault(CONF_ALARM_PRESENCE, [])
                return self.async_create_entry(title=name, data=cur)
        return self.async_show_form(
            step_id="user",
            data_schema=self._schema(cur),
            errors=errors,
            description_placeholders=SETUP_URL,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Change an alarm."""
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}
        cur = {**subentry.data, CONF_ALARM_NAME: subentry.title}
        if user_input is not None:
            cur = _flatten(user_input)
            errors = self._validate(cur)
            if not errors:
                name = str(cur.pop(CONF_ALARM_NAME)).strip()
                cur.setdefault(CONF_ALARM_PRESENCE, [])
                return self.async_update_and_abort(
                    self._get_entry(), subentry, title=name, data=cur
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self._schema(cur),
            errors=errors,
            description_placeholders=SETUP_URL,
        )
