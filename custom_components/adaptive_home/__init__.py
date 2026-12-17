"""Adaptive Home Lighting.

Time-based brightness, sun-based colour temperature, per-light calibration,
one master switch per function and a wake-up light, for every light in the
home at once. Set up from Settings -> Devices & services.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ADAPT_BRIGHTNESS,
    CONF_ADAPT_COLOR,
    CONF_ADAPT_ON_TURN_ON,
    CONF_ENTITY_ID,
    CONF_INITIAL_TRANSITION,
    CONF_INTERVAL,
    CONF_LIGHTS,
    CONF_MANUAL_RESET,
    CONF_NO_BRIGHTNESS,
    CONF_NO_COLOR,
    CONF_NO_FADE,
    CONF_SEPARATE_COMMANDS,
    CONF_TRANSITION,
    CONF_WAKE_ALARM_SENSOR,
    CONF_WAKE_ENDS_SLEEP,
    CONF_WAKE_LIGHTS,
    CONF_WAKE_STEP,
    CONF_WAKE_UP,
    DEFAULT_BRIGHTEN_DURATION,
    DEFAULT_BRIGHTEN_START,
    DEFAULT_CURVE,
    DEFAULT_DIM_DURATION,
    DEFAULT_DIM_START,
    DEFAULT_INITIAL_TRANSITION,
    DEFAULT_INTERVAL,
    DEFAULT_MANUAL_RESET,
    DEFAULT_MAX_BRIGHTNESS,
    DEFAULT_MAX_COLOR_TEMP,
    DEFAULT_MIN_BRIGHTNESS,
    DEFAULT_MIN_COLOR_TEMP,
    DEFAULT_SLEEP_BRIGHTNESS,
    DEFAULT_SLEEP_COLOR_TEMP,
    DEFAULT_TRANSITION,
    DEFAULT_WAKE_DURATION,
    DEFAULT_WAKE_END_BRIGHTNESS,
    DEFAULT_WAKE_END_COLOR_TEMP,
    DEFAULT_WAKE_START_BRIGHTNESS,
    DEFAULT_WAKE_START_COLOR_TEMP,
    DEFAULT_WAKE_STEP,
    DEFAULT_WAKE_TIME_WEEKDAYS,
    DEFAULT_WAKE_TIME_WEEKENDS,
    DOMAIN,
    PLATFORMS,
    SERVICE_APPLY,
    SERVICE_RESET_MANUAL,
    SERVICE_SET_ALARM,
    SERVICE_START_WAKE_UP,
    SERVICE_STOP_WAKE_UP,
)
from .controller import (
    S_ADAPT_BRIGHTNESS,
    S_ADAPT_COLOR,
    S_BRIGHTEN_DURATION,
    S_BRIGHTEN_START,
    S_CAL_BRIGHTNESS,
    S_CAL_COLOR_TEMP,
    S_CALIBRATION,
    S_CURVE,
    S_DIM_DURATION,
    S_DIM_START,
    S_ENABLED,
    S_IPHONE_ALARM,
    S_MAX_BRIGHTNESS,
    S_MAX_COLOR_TEMP,
    S_MIN_BRIGHTNESS,
    S_MIN_COLOR_TEMP,
    S_SLEEP,
    S_SLEEP_BRIGHTNESS,
    S_SLEEP_COLOR_TEMP,
    S_WAKE_DURATION,
    S_WAKE_ENABLED,
    S_WAKE_END_BRIGHTNESS,
    S_WAKE_END_COLOR_TEMP,
    S_WAKE_START_BRIGHTNESS,
    S_WAKE_START_COLOR_TEMP,
    S_EVENING_MODE,
    S_MORNING_MODE,
    S_SUNRISE_OFFSET,
    S_SUNSET_OFFSET,
    WEEKDAYS,
    AdaptiveHomeController,
    wake_day_on_key,
    wake_day_time_key,
)

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
MINUTES = vol.All(vol.Coerce(float), vol.Range(min=0, max=720))


def entry_conf(entry: ConfigEntry) -> dict[str, Any]:
    """Merge setup data and options into the controller's config."""
    merged = {**entry.data, **entry.options}
    no_brightness = set(merged.get(CONF_NO_BRIGHTNESS) or [])
    no_color = set(merged.get(CONF_NO_COLOR) or [])
    return {
        CONF_LIGHTS: [
            {
                CONF_ENTITY_ID: eid,
                CONF_ADAPT_BRIGHTNESS: eid not in no_brightness,
                CONF_ADAPT_COLOR: eid not in no_color,
            }
            for eid in merged.get(CONF_LIGHTS) or []
        ],
        CONF_WAKE_LIGHTS: list(merged.get(CONF_WAKE_LIGHTS) or []),
        CONF_NO_FADE: list(merged.get(CONF_NO_FADE) or []),
        CONF_INTERVAL: int(merged.get(CONF_INTERVAL, DEFAULT_INTERVAL)),
        CONF_TRANSITION: float(merged.get(CONF_TRANSITION, DEFAULT_TRANSITION)),
        CONF_INITIAL_TRANSITION: float(
            merged.get(CONF_INITIAL_TRANSITION, DEFAULT_INITIAL_TRANSITION)
        ),
        CONF_SEPARATE_COMMANDS: bool(merged.get(CONF_SEPARATE_COMMANDS, False)),
        CONF_MANUAL_RESET: float(merged.get(CONF_MANUAL_RESET, DEFAULT_MANUAL_RESET)),
        CONF_ADAPT_ON_TURN_ON: merged.get(CONF_ADAPT_ON_TURN_ON, "always"),
        CONF_WAKE_UP: {
            CONF_WAKE_ALARM_SENSOR: merged.get(CONF_WAKE_ALARM_SENSOR) or None,
            CONF_WAKE_STEP: int(merged.get(CONF_WAKE_STEP, DEFAULT_WAKE_STEP)),
            CONF_WAKE_ENDS_SLEEP: bool(merged.get(CONF_WAKE_ENDS_SLEEP, True)),
        },
    }


def default_settings() -> dict[str, Any]:
    """Starting values for the dashboard settings (before anything is restored)."""
    t = dt.time.fromisoformat
    return {
        S_ENABLED: True,
        S_ADAPT_BRIGHTNESS: True,
        S_ADAPT_COLOR: True,
        S_SLEEP: False,
        S_WAKE_ENABLED: False,
        S_CALIBRATION: False,
        S_MIN_BRIGHTNESS: DEFAULT_MIN_BRIGHTNESS,
        S_MAX_BRIGHTNESS: DEFAULT_MAX_BRIGHTNESS,
        S_MIN_COLOR_TEMP: DEFAULT_MIN_COLOR_TEMP,
        S_MAX_COLOR_TEMP: DEFAULT_MAX_COLOR_TEMP,
        S_DIM_START: t(DEFAULT_DIM_START),
        S_DIM_DURATION: DEFAULT_DIM_DURATION,
        S_BRIGHTEN_START: t(DEFAULT_BRIGHTEN_START),
        S_BRIGHTEN_DURATION: DEFAULT_BRIGHTEN_DURATION,
        S_CURVE: DEFAULT_CURVE,
        S_SLEEP_BRIGHTNESS: DEFAULT_SLEEP_BRIGHTNESS,
        S_SLEEP_COLOR_TEMP: DEFAULT_SLEEP_COLOR_TEMP,
        S_MORNING_MODE: "clock",
        S_EVENING_MODE: "clock",
        S_SUNRISE_OFFSET: 0,
        S_SUNSET_OFFSET: 0,
        **{wake_day_on_key(day): True for day in WEEKDAYS},
        **{
            wake_day_time_key(day): t(
                DEFAULT_WAKE_TIME_WEEKDAYS if i < 5 else DEFAULT_WAKE_TIME_WEEKENDS
            )
            for i, day in enumerate(WEEKDAYS)
        },
        S_WAKE_DURATION: DEFAULT_WAKE_DURATION,
        S_WAKE_START_BRIGHTNESS: DEFAULT_WAKE_START_BRIGHTNESS,
        S_WAKE_END_BRIGHTNESS: DEFAULT_WAKE_END_BRIGHTNESS,
        S_WAKE_START_COLOR_TEMP: DEFAULT_WAKE_START_COLOR_TEMP,
        S_WAKE_END_COLOR_TEMP: DEFAULT_WAKE_END_COLOR_TEMP,
        S_IPHONE_ALARM: None,
        S_CAL_COLOR_TEMP: 2700,
        S_CAL_BRIGHTNESS: 60,
    }


async def async_setup(hass: HomeAssistant, _config: ConfigType) -> bool:
    """Register the services once."""
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up from the UI."""
    controller = AdaptiveHomeController(hass, entry_conf(entry))
    controller.entry_id = entry.entry_id
    controller.settings = {**default_settings(), **controller.settings}
    hass.data[DOMAIN] = controller

    @callback
    def _add_bulbs_and_clean_up() -> None:
        """Once groups have loaded: one calibration device per bulb."""
        from .number import bulb_numbers  # noqa: PLC0415

        if controller.add_number_entities is not None:
            controller.add_number_entities(
                bulb_numbers(controller, sorted(controller.managed_lights()))
            )
        _remove_stale(hass, entry, controller)
        from .panel import async_register_panel  # noqa: PLC0415

        async_register_panel(hass, controller)

    controller.started_callbacks.append(_add_bulbs_and_clean_up)
    # The main device first, so the other devices can sit under it.
    from .entity import DEVICE_MODELS, DEVICE_NAMES, MAIN, device_identifier  # noqa: PLC0415

    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={device_identifier(entry.entry_id, MAIN)},
        name=DEVICE_NAMES[MAIN],
        manufacturer="Adaptive Home Lighting",
        model=DEVICE_MODELS[MAIN],
        entry_type=dr.DeviceEntryType.SERVICE,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await controller.async_start()
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload (also used when options change)."""
    controller: AdaptiveHomeController | None = hass.data.get(DOMAIN)
    if controller is not None:
        controller.async_stop()
    from .panel import async_remove_panel  # noqa: PLC0415

    async_remove_panel(hass)
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data.pop(DOMAIN, None)
    return ok


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _remove_stale(
    hass: HomeAssistant, entry: ConfigEntry, controller: AdaptiveHomeController
) -> None:
    """Remove entities and devices this version no longer creates."""
    registry = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
        if reg_entry.unique_id not in controller.expected_unique_ids:
            registry.async_remove(reg_entry.entity_id)
    devices = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if not device.identifiers & controller.expected_devices:
            devices.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


def _controller(hass: HomeAssistant) -> AdaptiveHomeController:
    controller = hass.data.get(DOMAIN)
    if controller is None:
        msg = "Adaptive Home is not set up"
        raise HomeAssistantError(msg)
    return controller


def _register_services(hass: HomeAssistant) -> None:
    def expand(controller: AdaptiveHomeController, lights: list[str] | None):
        if not lights:
            return None
        only: set[str] = set()
        for eid in lights:
            only.update(controller._expand(eid))  # noqa: SLF001
        return only

    async def apply(call: ServiceCall) -> None:
        controller = _controller(hass)
        only = expand(controller, call.data.get(ATTR_ENTITY_ID))
        if call.data.get("reset_manual_control"):
            controller.reset_manual(only)
        await controller.async_apply(
            transition=call.data.get("transition"), force=True, only=only
        )

    async def reset_manual(call: ServiceCall) -> None:
        controller = _controller(hass)
        only = expand(controller, call.data.get(ATTR_ENTITY_ID))
        controller.reset_manual(only)
        await controller.async_apply(transition=2, force=True, only=only)

    async def start_wake_up(call: ServiceCall) -> None:
        await _controller(hass).async_start_wake_up(
            duration_minutes=call.data.get("duration")
        )

    async def stop_wake_up(_call: ServiceCall) -> None:
        await _controller(hass).async_stop_wake_up()

    async def set_iphone_alarm(call: ServiceCall) -> None:
        """Called by an iOS Shortcut with the next alarm (or nothing)."""
        await _controller(hass).async_set(
            S_IPHONE_ALARM, _parse_alarm(call.data.get("alarm"))
        )

    lights_schema = vol.Optional(ATTR_ENTITY_ID)
    hass.services.async_register(
        DOMAIN,
        SERVICE_APPLY,
        apply,
        vol.Schema(
            {
                lights_schema: cv.entity_ids,
                vol.Optional("transition"): vol.Coerce(float),
                vol.Optional("reset_manual_control", default=False): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESET_MANUAL,
        reset_manual,
        vol.Schema({lights_schema: cv.entity_ids}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_START_WAKE_UP,
        start_wake_up,
        vol.Schema({vol.Optional("duration"): MINUTES}),
    )
    hass.services.async_register(DOMAIN, SERVICE_STOP_WAKE_UP, stop_wake_up)
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_ALARM,
        set_iphone_alarm,
        vol.Schema({vol.Optional("alarm"): vol.Any(None, cv.string)}),
    )


def _parse_alarm(value: Any) -> dt.datetime | None:
    """Turn what an iOS Shortcut sends into the next alarm datetime.

    Accepts a full date-time ("2026-12-18T06:45:00+01:00", "18 Dec 2026 at
    06:45") or just a time ("06:45", "6:45 AM"): a time means its next
    occurrence. Empty / "none" clears the alarm.
    """
    if value is None:
        return None
    text = str(value).strip().replace("\u202f", " ")
    if not text or text.lower() in ("none", "null", "off", "no alarm", "unknown"):
        return None
    parsed = dt_util.parse_datetime(text)
    if parsed is None:
        cleaned = text.replace(" at ", " ")
        for fmt in (
            "%d %b %Y %H:%M",
            "%b %d, %Y %I:%M %p",
            "%d. %b %Y %H:%M",
            "%d.%m.%Y %H:%M",
            "%Y-%m-%d %H:%M",
        ):
            try:
                parsed = dt.datetime.strptime(cleaned, fmt)  # noqa: DTZ007
                break
            except ValueError:
                continue
    if parsed is None:
        for fmt in ("%H:%M", "%H:%M:%S", "%I:%M %p", "%I:%M%p"):
            try:
                time_only = dt.datetime.strptime(text, fmt).time()  # noqa: DTZ007
            except ValueError:
                continue
            now = dt_util.now()
            candidate = now.replace(
                hour=time_only.hour,
                minute=time_only.minute,
                second=time_only.second,
                microsecond=0,
            )
            if candidate <= now:
                candidate += dt.timedelta(days=1)
            return candidate
        _LOGGER.warning("Could not understand the alarm %r from the Shortcut", value)
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.get_default_time_zone())
    return parsed
