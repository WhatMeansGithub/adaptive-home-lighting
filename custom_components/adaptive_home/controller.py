"""The engine of Adaptive Home Lighting.

One controller drives every configured light. Entities (switches, numbers,
times, selects) only read and write `controller.settings`; the controller
decides what each light should look like and sends `light.turn_on` calls.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_RGB_COLOR,
    ATTR_TRANSITION,
    brightness_supported,
    color_supported,
    color_temp_supported,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    EVENT_CALL_SERVICE,
    EVENT_HOMEASSISTANT_STARTED,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Context,
    CoreState,
    Event,
    HomeAssistant,
    callback,
)
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import (
    async_call_later,
    async_track_point_in_time,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.sun import get_astral_event_date
from homeassistant.util import color as color_util
from homeassistant.util import dt as dt_util

from . import curves
from .const import (
    CONF_ADAPT_BRIGHTNESS,
    CONF_ADAPT_COLOR,
    CONF_ADAPT_ON_TURN_ON,
    CONF_BRIGHTNESS_SCALE,
    CONF_COLOR_TEMP_OFFSET,
    CONF_ENTITY_ID,
    CONF_INITIAL_TRANSITION,
    CONF_INTERVAL,
    CONF_LIGHTS,
    CONF_MANUAL_RESET,
    CONF_SEPARATE_COMMANDS,
    CONF_TRANSITION,
    CONF_WAKE_ALARM_SENSOR,
    CONF_WAKE_ENDS_SLEEP,
    CONF_WAKE_UP,
    CONF_NO_FADE,
    CONF_USE_RGB,
    CONF_ALARMS,
    CONF_DETECT_NON_HA,
    CONF_ONLY_ON_TURN_ON,
    CONF_RESET_ON_SLEEP,
    CONF_KEEP_MANUAL_OFF,
    CONF_TAKE_OVER,
    CONF_TAKE_OVER_MODE,
    SIGNAL_UPDATE,
)

_LOGGER = logging.getLogger(__name__)

BRIGHTNESS_KEYS = {
    "brightness",
    "brightness_pct",
    "brightness_step",
    "brightness_step_pct",
}
COLOR_KEYS = {
    "color_temp",
    "color_temp_kelvin",
    "kelvin",
    "hs_color",
    "rgb_color",
    "rgbw_color",
    "rgbww_color",
    "xy_color",
    "color_name",
    "white",
    "effect",
}

# Setting keys. Entities restore and change these.
S_ENABLED = "adaptive"
S_ADAPT_BRIGHTNESS = "adapt_brightness"
S_ADAPT_COLOR = "adapt_color"
S_SLEEP = "sleep_mode"
S_WAKE_ENABLED = "wake_up"
S_CALIBRATION = "calibration_mode"
S_MIN_BRIGHTNESS = "min_brightness"
S_MAX_BRIGHTNESS = "max_brightness"
S_MIN_COLOR_TEMP = "min_color_temp"
S_MAX_COLOR_TEMP = "max_color_temp"
S_DIM_START = "dim_start"
S_DIM_DURATION = "dim_duration"
S_BRIGHTEN_START = "brighten_start"
S_BRIGHTEN_DURATION = "brighten_duration"
S_CURVE = "curve"
S_SLEEP_BRIGHTNESS = "sleep_brightness"
S_SLEEP_COLOR_TEMP = "sleep_color_temp"
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def alarm_on_key(alarm_id: str) -> str:
    """Setting key: this wake-up alarm is switched on."""
    return f"alarm_on:{alarm_id}"


S_IPHONE_ALARM = "iphone_alarm"
S_MORNING_MODE = "morning_follows"
S_EVENING_MODE = "evening_follows"
S_SUNRISE_OFFSET = "sunrise_offset"
S_SUNSET_OFFSET = "sunset_offset"
# Clamps so winter evenings stay cool/bright without retuning each season.
S_EARLIEST_SUNSET = "earliest_sunset"
S_LATEST_SUNRISE = "latest_sunrise"
# What the sun adjustments (offsets + clamps) apply to.
S_SUN_ADJUST_COLOR = "sun_adjust_color"
S_SLEEP_USE_RGB = "sleep_use_rgb"
S_SLEEP_RGB_COLOR = "sleep_rgb_color"
DEFAULT_SLEEP_RGB_COLOR = [255, 40, 0]
S_SUN_ADJUST_BRIGHTNESS = "sun_adjust_brightness"
S_CAL_COLOR_TEMP = "calibration_color_temp"
S_CAL_BRIGHTNESS = "calibration_brightness"

# Settings that change the schedule and should be applied right away.
APPLY_NOW = {
    S_ENABLED,
    S_ADAPT_BRIGHTNESS,
    S_ADAPT_COLOR,
    S_SLEEP,
    S_CALIBRATION,
    S_MIN_BRIGHTNESS,
    S_MAX_BRIGHTNESS,
    S_MIN_COLOR_TEMP,
    S_MAX_COLOR_TEMP,
    S_DIM_START,
    S_DIM_DURATION,
    S_BRIGHTEN_START,
    S_BRIGHTEN_DURATION,
    S_CURVE,
    S_SLEEP_BRIGHTNESS,
    S_SLEEP_COLOR_TEMP,
    S_SLEEP_USE_RGB,
    S_SLEEP_RGB_COLOR,
    S_MORNING_MODE,
    S_EVENING_MODE,
    S_SUNRISE_OFFSET,
    S_SUNSET_OFFSET,
    S_EARLIEST_SUNSET,
    S_LATEST_SUNRISE,
    S_SUN_ADJUST_COLOR,
    S_SUN_ADJUST_BRIGHTNESS,
    S_CAL_COLOR_TEMP,
    S_CAL_BRIGHTNESS,
}
WAKE_SETTINGS = {S_WAKE_ENABLED, S_IPHONE_ALARM}

QUICK_TRANSITION = 2  # seconds, for setting changes made on the dashboard
WAKE_TICK = 2  # seconds between wake-up ramp checks
KELVIN_STEP = 25  # wake-up colour changes in steps of this many Kelvin
SCENE_WINDOW = 8  # seconds after a scene during which light changes belong to it


def offset_key(entity_id: str) -> str:
    """Settings key of a light's colour temperature offset."""
    return f"{entity_id}|{CONF_COLOR_TEMP_OFFSET}"


def scale_key(entity_id: str) -> str:
    """Settings key of a light's brightness scale."""
    return f"{entity_id}|{CONF_BRIGHTNESS_SCALE}"


@dataclass
class LightOptions:
    """Per-light options from YAML."""

    entity_id: str
    adapt_brightness: bool = True
    adapt_color: bool = True


@dataclass
class WakeAlarm:
    """One wake-up alarm, as added under "Add wake-up alarm"."""

    alarm_id: str
    name: str
    days: list[str]
    time: dt.time
    lights: list[str]
    duration: float = 30
    start_brightness: float = 1
    end_brightness: float = 100
    start_color_temp: int = 2000
    end_color_temp: int = 4000
    follow_iphone: bool = True
    # Only ring when one of these is home / in the zone (empty = always).
    presence: list[str] = field(default_factory=list)
    presence_zone: str = "zone.home"
    # Turn the lights off again: "never", "after" (minutes after the alarm
    # time) or "at" (a fixed time of day).
    auto_off: str = "never"
    auto_off_minutes: float = 60
    auto_off_time: dt.time = dt.time(8, 45)
    # Leave lights that were changed by hand (or by a scene) after wake-up on.
    auto_off_keep_changed: bool = True


@dataclass
class AutoOff:
    """Lights to switch off after a wake-up."""

    alarm: WakeAlarm
    lights: set[str]
    when: dt.datetime
    touched: set[str] = field(default_factory=set)
    unsub: CALLBACK_TYPE | None = None


@dataclass
class WakeRun:
    """A wake-up ramp in progress."""

    start: dt.datetime
    end: dt.datetime
    lights: set[str]
    alarm: WakeAlarm
    unsub: CALLBACK_TYPE | None = None
    sent_on: set[str] = field(default_factory=set)
    # Brightness (0-255) of lights that were already on: they join the ramp
    # only once it gets brighter than this, so wake-up never dims a light.
    floor: dict[str, int] = field(default_factory=dict)
    last: dict[str, dict[str, Any]] = field(default_factory=dict)
    # Real alarms (not the test button) may switch the lights off later.
    scheduled: bool = False


_COLOR_BY_MODE = {
    "color_temp": "color_temp_kelvin",
    "hs": "hs_color",
    "xy": "xy_color",
    "rgb": "rgb_color",
    "rgbw": "rgbw_color",
    "rgbww": "rgbww_color",
}


def remembered_payload(attrs: Any) -> dict[str, Any]:
    """turn_on data that brings a light back to these attributes."""
    data: dict[str, Any] = {}
    if attrs.get(ATTR_BRIGHTNESS) is not None:
        data[ATTR_BRIGHTNESS] = attrs[ATTR_BRIGHTNESS]
    key = _COLOR_BY_MODE.get(str(attrs.get("color_mode")))
    if key and attrs.get(key) is not None:
        value = attrs[key]
        data[key] = list(value) if isinstance(value, list | tuple) else value
    return data


def _same(a: Any, b: Any) -> bool:
    if a is None:
        return False
    if isinstance(b, list):
        try:
            return all(abs(float(x) - float(y)) <= 2 for x, y in zip(a, b, strict=True))
        except (TypeError, ValueError):
            return False
    try:
        return abs(float(a) - float(b)) <= (3 if isinstance(b, int) and b < 256 else 30)
    except (TypeError, ValueError):
        return a == b


class AdaptiveHomeController:
    """Computes targets and drives the lights."""

    def __init__(self, hass: HomeAssistant, conf: dict[str, Any]) -> None:
        """Set up from validated YAML config."""
        self.hass = hass
        self.conf = conf
        self.entry_id = "adaptive_home"
        self.expected_unique_ids: set[str] = set()
        self.expected_devices: set[tuple[str, str]] = set()
        self.add_number_entities: Callable[[list[Any]], None] | None = None
        self.started_callbacks: list[Callable[[], Any]] = []
        self.wake_conf: dict[str, Any] = conf.get(CONF_WAKE_UP) or {}
        self.alarms: dict[str, WakeAlarm] = {
            alarm.alarm_id: alarm for alarm in conf.get(CONF_ALARMS) or []
        }
        self.next_alarms: dict[str, tuple[dt.datetime, str]] = {}
        # Alarms skipped because nobody was home: don't re-plan the same ring.
        self._skipped: dict[str, dt.datetime] = {}
        self._no_fade_entries: list[str] = list(conf.get(CONF_NO_FADE) or [])
        self._rgb_entries: list[str] = list(conf.get(CONF_USE_RGB) or [])
        self.light_options: dict[str, LightOptions] = {}
        self.settings: dict[str, Any] = {}
        for light in conf[CONF_LIGHTS]:
            eid = light[CONF_ENTITY_ID]
            self.light_options[eid] = LightOptions(
                eid,
                light.get(CONF_ADAPT_BRIGHTNESS, True),
                light.get(CONF_ADAPT_COLOR, True),
            )

        # Per light: which attributes ("brightness", "color") were changed by hand.
        self.manual: dict[str, set[str]] = {}
        self._manual_since: dict[str, dt.datetime] = {}
        self._last_sent: dict[str, dict[str, Any]] = {}
        self._busy_until: dict[str, dt.datetime] = {}
        self._scene_until: dt.datetime | None = None
        self._own_contexts: deque[str] = deque(maxlen=500)
        self._restored_early: set[str] = set()
        # Lights that got a turn_on with explicit attributes while off.
        self._turn_on_with_attrs: dict[str, dt.datetime] = {}
        self.wake: WakeRun | None = None
        self.next_wake: dt.datetime | None = None
        self._wake_unsub: CALLBACK_TYPE | None = None
        self.auto_off: AutoOff | None = None
        # Set while the calibration page is open: field label -> (light, kind).
        self.cal_fields: dict[str, tuple[str, str]] = {}
        # What happened to which light and why (shown on the page).
        self.activity: deque[dict[str, str]] = deque(maxlen=80)
        # Brightness/color of taken-over lights when they were switched off:
        # some bulbs (Lidl Livarno/Tuya) forget their color on a plain turn_on.
        self.remembered: dict[str, dict[str, Any]] = {}
        self._unsubs: list[CALLBACK_TYPE] = []
        self._state_unsub: CALLBACK_TYPE | None = None
        self._started = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    async def async_start(self) -> None:
        """Start listening once Home Assistant is running."""
        if self.hass.state is CoreState.running:
            await self._async_started()
        else:
            self.hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED, self._async_started
            )

    async def _async_started(self, _event: Event | None = None) -> None:
        self._started = True
        for func in self.started_callbacks:
            func()
        self._unsubs.append(
            self.hass.bus.async_listen(EVENT_CALL_SERVICE, self._on_call_service)
        )
        self._unsubs.append(
            async_track_time_interval(
                self.hass,
                self._on_interval,
                dt.timedelta(seconds=self.conf[CONF_INTERVAL]),
            )
        )
        self._track_light_states()
        sensor = self.wake_conf.get(CONF_WAKE_ALARM_SENSOR)
        if sensor:
            self._unsubs.append(
                async_track_state_change_event(
                    self.hass, [sensor], lambda _e: self.schedule_wake_up()
                )
            )
        self.schedule_wake_up()
        self.hass.async_create_task(
            self.async_apply(transition=QUICK_TRANSITION, force=True)
        )

    @callback
    def async_stop(self) -> None:
        """Remove all listeners."""
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        if self._state_unsub:
            self._state_unsub()
        if self._wake_unsub:
            self._wake_unsub()
        if self.wake and self.wake.unsub:
            self.wake.unsub()
        self._cancel_auto_off()

    def _track_light_states(self) -> None:
        """(Re)subscribe to state changes of all managed lights."""
        if self._state_unsub:
            self._state_unsub()
        watched = set(self.managed_lights()) | set(self.light_options)
        watched |= set(self._wake_lights())
        self._state_unsub = async_track_state_change_event(
            self.hass, list(watched), self._on_light_state
        )

    # ------------------------------------------------------------------
    # Settings
    # ------------------------------------------------------------------
    def get(self, key: str) -> Any:
        """Read a setting."""
        return self.settings.get(key)

    def restore(self, key: str, value: Any) -> None:
        """Set a value at startup without side effects."""
        self.settings[key] = value

    async def async_describe_source(self, context: Context | None) -> str:
        """Say who or what made a change, for the activity log."""
        if context is None:
            return "unknown"
        if context.id in self._own_contexts:
            return "Adaptive Home itself"
        ids = {context.id, context.parent_id} - {None}
        for state in self.hass.states.async_all(("automation", "script")):
            if state.context.id in ids:
                kind = "automation" if state.domain == "automation" else "script"
                return f"{kind} {state.name}"
        if context.user_id:
            user = await self.hass.auth.async_get_user(context.user_id)
            return f"user {user.name}" if user else "a user"
        if context.parent_id:
            return "an automation, script or scene"
        return "a device or integration (HomeKit, a remote...)"

    async def async_set(
        self, key: str, value: Any, context: Context | None = None, entity_id: str | None = None
    ) -> None:
        """Change a setting from an entity and react to it."""
        old = self.settings.get(key)
        self.settings[key] = value
        self.notify()
        if key == S_ENABLED and entity_id and self._started:
            source = await self.async_describe_source(context)
            if old == value:
                self.log(entity_id, f"{'on' if value else 'off'} again (no change) by {source}")
            else:
                self.log(entity_id, f"switched {'on' if value else 'off'} by {source}")
        if old == value or not self._started:
            return
        if key == S_ENABLED and value:
            # Turning the master back on starts fresh.
            self.reset_manual(reason="Adaptive lighting switched on")
        if key == S_SLEEP and self.conf.get(CONF_RESET_ON_SLEEP, True):
            self.reset_manual(reason="sleep mode changed")
        if key in WAKE_SETTINGS or key.startswith("alarm_on:"):
            self.schedule_wake_up()
            return
        if "|" in key:
            # A calibration offset changed: re-apply that light only.
            await self.async_apply(
                transition=QUICK_TRANSITION, force=True, only={key.split("|")[0]}
            )
            return
        if key in APPLY_NOW:
            await self.async_apply(transition=QUICK_TRANSITION, force=True)

    @callback
    def log(self, entity_id: str, text: str) -> None:
        """Remember (and debug-log) why a light was taken over or adapted."""
        _LOGGER.debug("%s: %s", entity_id, text)
        self.activity.appendleft(
            {"time": dt_util.utcnow().isoformat(), "entity_id": entity_id, "text": text}
        )

    def notify(self) -> None:
        """Tell entities that something changed."""
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    # ------------------------------------------------------------------
    # Lights
    # ------------------------------------------------------------------
    def _expand(self, entity_id: str) -> list[str]:
        """Expand light groups into their members."""
        state = self.hass.states.get(entity_id)
        members = state.attributes.get(ATTR_ENTITY_ID) if state else None
        if isinstance(members, list | tuple) and all(
            isinstance(m, str) and m.startswith("light.") for m in members
        ):
            result: list[str] = []
            for member in members:
                if member != entity_id:
                    result.extend(self._expand(member))
            return result
        return [entity_id]

    @property
    def no_fade(self) -> set[str]:
        """Bulbs that get instant changes instead of fades."""
        result: set[str] = set()
        for eid in self._no_fade_entries:
            result.update(self._expand(eid))
        return result

    @property
    def use_rgb(self) -> set[str]:
        """Bulbs that get their color as RGB instead of a color temperature."""
        result: set[str] = set()
        for eid in self._rgb_entries:
            result.update(self._expand(eid))
        return result

    def color_as_rgb(self, entity_id: str, modes: list[str]) -> bool:
        """RGB if picked for this bulb (and it can), or if it has no color temperature."""
        if not color_supported(modes):
            return False
        return entity_id in self.use_rgb or not color_temp_supported(modes)

    def managed_lights(self) -> dict[str, LightOptions]:
        """All individual lights, with options inherited from their group."""
        result: dict[str, LightOptions] = {}
        for eid, opts in self.light_options.items():
            for member in self._expand(eid):
                # A light's own entry wins over its group's.
                if member in self.light_options:
                    result[member] = self.light_options[member]
                else:
                    result.setdefault(member, opts)
        return result

    def _offsets(self, entity_id: str) -> tuple[float, float]:
        """(kelvin offset, brightness scale %) of one bulb."""
        return (
            float(self.settings.get(offset_key(entity_id), 0) or 0),
            float(self.settings.get(scale_key(entity_id), 100) or 100),
        )

    def _alarm_lights(self, alarm: WakeAlarm) -> list[str]:
        """Individual lights of one alarm (groups expanded)."""
        lights: list[str] = []
        for eid in alarm.lights:
            lights.extend(self._expand(eid))
        return list(dict.fromkeys(lights))

    def _wake_lights(self) -> list[str]:
        """Every light used by any alarm."""
        lights: list[str] = []
        for alarm in self.alarms.values():
            lights.extend(self._alarm_lights(alarm))
        return list(dict.fromkeys(lights))

    def _sun_time(self, event: str, now: dt.datetime) -> dt.time | None:
        """Today's local sunrise/sunset for the brightness ramps."""
        times = self.sun_times(
            dt_util.as_local(now).date(),
            adjusted=bool(self.settings.get(S_SUN_ADJUST_BRIGHTNESS, True)),
        )
        if times is None:
            return None
        stamp = times[0] if event == "sunrise" else times[1]
        return dt_util.as_local(dt_util.utc_from_timestamp(stamp)).time().replace(microsecond=0)

    def ramp_starts(self, now: dt.datetime | None = None) -> tuple[dt.time, dt.time]:
        """(brightening start, dimming start): fixed times or sunrise/sunset."""
        now = now or dt_util.now()
        up: dt.time = self.settings[S_BRIGHTEN_START]
        down: dt.time = self.settings[S_DIM_START]
        if self.settings.get(S_MORNING_MODE) == "sun":
            up = self._sun_time("sunrise", now) or up
        if self.settings.get(S_EVENING_MODE) == "sun":
            down = self._sun_time("sunset", now) or down
        return up, down

    def target_brightness(self, now: dt.datetime | None = None) -> float:
        """Brightness % from the two daily ramps (ignores sleep mode)."""
        now = dt_util.as_local(now or dt_util.now())
        up, down = self.ramp_starts(now)
        return curves.scheduled_brightness(
            now,
            brighten_start=up,
            brighten_minutes=float(self.settings[S_BRIGHTEN_DURATION]),
            dim_start=down,
            dim_minutes=float(self.settings[S_DIM_DURATION]),
            min_brightness=float(self.settings[S_MIN_BRIGHTNESS]),
            max_brightness=float(self.settings[S_MAX_BRIGHTNESS]),
            curve=self.settings[S_CURVE],
        )

    def _clamp_time(self, key: str) -> dt.time | None:
        value = self.settings.get(key)
        if value in (None, ""):
            return None
        if isinstance(value, dt.time):
            return value
        try:
            return dt.time.fromisoformat(str(value))
        except ValueError:
            return None

    def sun_times(self, day: dt.date, *, adjusted: bool = True) -> tuple[float, float] | None:
        """Sunrise and sunset (timestamps) on `day`.

        Adjusted: real sun times plus the offsets, then clamped: sunset is
        never before "earliest sunset" and sunrise never after "latest
        sunrise". So in winter the evening stays cool until that time, while
        in summer the real (later) sunset wins: no retuning between seasons.
        """
        rise = get_astral_event_date(self.hass, curves.SUNRISE, day)
        down = get_astral_event_date(self.hass, curves.SUNSET, day)
        if rise is None or down is None:
            return None
        rise_ts, down_ts = rise.timestamp(), down.timestamp()
        if not adjusted:
            return rise_ts, down_ts
        rise_ts += float(self.settings.get(S_SUNRISE_OFFSET) or 0) * 60
        down_ts += float(self.settings.get(S_SUNSET_OFFSET) or 0) * 60
        tz = dt_util.get_default_time_zone()
        if (latest := self._clamp_time(S_LATEST_SUNRISE)) is not None:
            rise_ts = min(rise_ts, dt.datetime.combine(day, latest, tz).timestamp())
        if (earliest := self._clamp_time(S_EARLIEST_SUNSET)) is not None:
            down_ts = max(down_ts, dt.datetime.combine(day, earliest, tz).timestamp())
        if down_ts <= rise_ts + 3600:
            down_ts = rise_ts + 3600
        return rise_ts, down_ts

    def sun_position(self, now: dt.datetime | None = None) -> float | None:
        """Sun position in [-1, 1] for the color curve (offsets and clamps applied).

        Noon and midnight are put halfway between the (shifted) sunrise and
        sunset, so the curve stays smooth when they move.
        """
        now = now or dt_util.utcnow()
        today = dt_util.as_local(now).date()
        days: list[tuple[float, float]] = []
        for offset in (-1, 0, 1, 2):
            times = self.sun_times(
                today + dt.timedelta(days=offset),
                adjusted=bool(self.settings.get(S_SUN_ADJUST_COLOR, True)),
            )
            if times is None:
                return None
            days.append(times)
        events: list[tuple[str, float]] = []
        for i, (rise_ts, down_ts) in enumerate(days):
            events.append((curves.SUNRISE, rise_ts))
            events.append((curves.NOON, (rise_ts + down_ts) / 2))
            events.append((curves.SUNSET, down_ts))
            if i + 1 < len(days):
                events.append((curves.MIDNIGHT, (down_ts + days[i + 1][0]) / 2))
        try:
            return curves.sun_position(now.timestamp(), events)
        except (ValueError, ZeroDivisionError):
            _LOGGER.debug("No usable sun events")
            return None

    def target_color_temp(self, now: dt.datetime | None = None) -> int:
        """Kelvin following the sun, like Adaptive Lighting's default mode."""
        min_k = int(self.settings[S_MIN_COLOR_TEMP])
        max_k = int(self.settings[S_MAX_COLOR_TEMP])
        position = self.sun_position(now)
        if position is None:
            return min_k
        return curves.color_temp_from_sun(position, min_k, max_k)

    def targets(self) -> tuple[float, int, str]:
        """(brightness %, kelvin, reason) before per-light calibration."""
        if self.settings.get(S_CALIBRATION):
            return (
                float(self.settings[S_CAL_BRIGHTNESS]),
                int(self.settings[S_CAL_COLOR_TEMP]),
                "calibration",
            )
        if self.settings.get(S_SLEEP):
            return (
                float(self.settings[S_SLEEP_BRIGHTNESS]),
                int(self.settings[S_SLEEP_COLOR_TEMP]),
                "sleep",
            )
        return self.target_brightness(), self.target_color_temp(), "schedule"

    # ------------------------------------------------------------------
    # Applying
    # ------------------------------------------------------------------
    def _context(self) -> Context:
        context = Context()
        self._own_contexts.append(context.id)
        return context

    def _is_own(self, context: Context | None) -> bool:
        if context is None:
            return False
        return context.id in self._own_contexts or (
            context.parent_id is not None and context.parent_id in self._own_contexts
        )

    def _light_payload(
        self,
        entity_id: str,
        brightness_pct: float | None,
        kelvin: int | None,
    ) -> dict[str, Any]:
        """Build turn_on data for one light, with calibration and capabilities."""
        state = self.hass.states.get(entity_id)
        if state is None:
            return {}
        modes = state.attributes.get("supported_color_modes") or []
        color_offset, scale = self._offsets(entity_id)
        data: dict[str, Any] = {}
        if brightness_pct is not None and brightness_supported(modes):
            data[ATTR_BRIGHTNESS] = curves.pct_to_255(
                curves.calibrated_brightness(brightness_pct, scale)
            )
        if kelvin is not None:
            if self.color_as_rgb(entity_id, modes):
                # The bulb's own RGB, not its white LEDs: can go warmer than
                # its color temperature range, and looks different on some bulbs.
                warm = curves.calibrated_color_temp(kelvin, color_offset, 1000, 10000)
                red, green, blue = color_util.color_temperature_to_rgb(warm)
                data[ATTR_RGB_COLOR] = (
                    round(red),
                    round(green),
                    round(blue),
                )
            elif color_temp_supported(modes):
                data[ATTR_COLOR_TEMP_KELVIN] = curves.calibrated_color_temp(
                    kelvin,
                    color_offset,
                    state.attributes.get("min_color_temp_kelvin"),
                    state.attributes.get("max_color_temp_kelvin"),
                )
        return data

    async def _send(
        self,
        entity_id: str,
        data: dict[str, Any],
        transition: float | None,
        *,
        allow_empty: bool = False,
        respect_manual: bool = False,
    ) -> None:
        """Send one light.turn_on (or two, if configured)."""
        if not data and not allow_empty:
            return
        if entity_id in self.no_fade:
            transition = None
        # Ignore the light's own state reports while it is still fading.
        self._busy_until[entity_id] = dt_util.utcnow() + dt.timedelta(
            seconds=(transition or 0) + 5
        )
        chunks = (
            [{k: v} for k, v in data.items()]
            if self.conf[CONF_SEPARATE_COMMANDS] and len(data) > 1
            else [data]
        )
        if self.conf[CONF_SEPARATE_COMMANDS] and len(data) > 1 and allow_empty:
            # Switching on: send both at once so the light starts at the right colour.
            chunks = [data]
        for chunk in chunks:
            if respect_manual:
                # Someone may have taken the light over while we were busy.
                manual = self.manual.get(entity_id, set())
                chunk = {
                    k: v
                    for k, v in chunk.items()
                    if not (k == ATTR_BRIGHTNESS and "brightness" in manual)
                    and not (k in (ATTR_COLOR_TEMP_KELVIN, ATTR_RGB_COLOR) and "color" in manual)
                }
                if not chunk:
                    continue
            payload = {ATTR_ENTITY_ID: entity_id, **chunk}
            if transition is not None:
                payload[ATTR_TRANSITION] = transition
            try:
                await self.hass.services.async_call(
                    "light",
                    "turn_on",
                    payload,
                    blocking=self.conf[CONF_SEPARATE_COMMANDS],
                    context=self._context(),
                )
            except Exception:  # noqa: BLE001 - one bad light must not stop the rest
                _LOGGER.warning("Could not update %s", entity_id, exc_info=True)
                self._last_sent.pop(entity_id, None)
                return

    async def async_apply(
        self,
        *,
        transition: float | None = None,
        force: bool = False,
        only: set[str] | None = None,
    ) -> None:
        """Bring every adapted light that is on to its target."""
        if not self._started or not self.settings.get(S_ENABLED):
            return
        if transition is None:
            transition = self.conf[CONF_TRANSITION]
        brightness, kelvin, reason = self.targets()
        override = reason != "schedule"
        wake_lights = self.wake.lights if self.wake else set()
        for eid, opts in self.managed_lights().items():
            if only is not None and eid not in only:
                continue
            if eid in wake_lights:
                continue
            state = self.hass.states.get(eid)
            if state is None or state.state != STATE_ON:
                continue
            manual = self.manual.get(eid, set())
            if reason == "calibration":
                manual = set()
            do_b = "brightness" not in manual and (
                override
                or (self.settings[S_ADAPT_BRIGHTNESS] and opts.adapt_brightness)
            )
            do_c = "color" not in manual and (
                override or (self.settings[S_ADAPT_COLOR] and opts.adapt_color)
            )
            data = self._light_payload(
                eid, brightness if do_b else None, kelvin if do_c else None
            )
            if do_c and reason == "sleep" and self.settings.get(S_SLEEP_USE_RGB):
                modes = (state.attributes.get("supported_color_modes") or [])
                if color_supported(modes):
                    # A red night light: the bulb's RGB, not its whites.
                    data.pop(ATTR_COLOR_TEMP_KELVIN, None)
                    data[ATTR_RGB_COLOR] = tuple(
                        int(v) for v in (self.settings.get(S_SLEEP_RGB_COLOR) or DEFAULT_SLEEP_RGB_COLOR)
                    )
            if not data:
                continue
            if not force and self._last_sent.get(eid) == data:
                continue
            self._last_sent[eid] = data
            await self._send(
                eid, data, transition, respect_manual=reason != "calibration"
            )
        self.notify()

    async def _on_interval(self, now: dt.datetime) -> None:
        self._expire_manual(now)
        if self.conf.get(CONF_ONLY_ON_TURN_ON) and not self.settings.get(S_CALIBRATION):
            return
        await self.async_apply()

    # ------------------------------------------------------------------
    # Manual control
    # ------------------------------------------------------------------
    def _referenced_lights(self, service_data: dict[str, Any]) -> set[str]:
        """Lights targeted by a service call (entity, area, device, groups)."""
        return self._referenced_entities(service_data, "light.")

    def _referenced_entities(self, service_data: dict[str, Any], prefix: str) -> set[str]:
        """Lights targeted by a service call (entity, area, device, groups)."""
        found: set[str] = set()

        def as_list(value: Any) -> list[str]:
            if value is None:
                return []
            if isinstance(value, str):
                return [v.strip() for v in value.split(",")]
            return list(value)

        for eid in as_list(service_data.get(ATTR_ENTITY_ID)):
            found.update(self._expand(eid) if prefix == "light." else [eid])
        areas = as_list(service_data.get("area_id"))
        devices = as_list(service_data.get("device_id"))
        if areas or devices:
            ent_reg = er.async_get(self.hass)
            dev_reg = dr.async_get(self.hass)
            for area in areas:
                for entry in er.async_entries_for_area(ent_reg, area):
                    found.add(entry.entity_id)
                for device in dr.async_entries_for_area(dev_reg, area):
                    devices.append(device.id)
            for device in devices:
                for entry in er.async_entries_for_device(ent_reg, device):
                    found.add(entry.entity_id)
        return {eid for eid in found if eid.startswith(prefix)}

    @callback
    def _on_call_service(self, event: Event) -> None:
        domain = event.data.get("domain")
        if domain not in ("light", "scene") or self._is_own(event.context):
            return
        service = event.data.get("service")
        data = event.data.get("service_data") or {}
        if domain == "scene":
            self._on_scene(service, data)
            return
        lights = self._referenced_lights(data)
        if service == "turn_on" and set(data) & (BRIGHTNESS_KEYS | COLOR_KEYS):
            self._touch(lights)
        managed = set(self.managed_lights())
        wake = self.wake.lights if self.wake else set()
        relevant = lights & (managed | wake)
        if not relevant:
            return
        now = dt_util.utcnow()
        keys = set(data)
        for eid in relevant:
            if eid in wake and (service != "turn_on" or keys & (BRIGHTNESS_KEYS | COLOR_KEYS)):
                # Someone touched a light during wake-up: hand it back.
                _LOGGER.debug("%s changed during wake-up, leaving it alone", eid)
                wake.discard(eid)
            if service not in ("turn_on", "toggle"):
                continue
            state = self.hass.states.get(eid)
            is_on = state is not None and state.state == STATE_ON
            if not is_on:
                if keys & (BRIGHTNESS_KEYS | COLOR_KEYS):
                    self._turn_on_with_attrs[eid] = now
                elif self.manual.get(eid) and eid in self.remembered:
                    # A plain switch-on of a taken-over light: send its scene
                    # color along right away, so bulbs that power on in their
                    # own white barely show it.
                    saved = self.remembered.pop(eid)
                    self._restored_early.add(eid)
                    self.hass.async_create_task(
                        self._restore(eid, saved, self.manual[eid], {}, early=True)
                    )
                continue
            if service != "turn_on":
                continue
            changed: set[str] = set()
            if keys & BRIGHTNESS_KEYS:
                changed.add("brightness")
            if keys & COLOR_KEYS:
                changed.add("color")
            if changed:
                self._mark_manual(eid, changed, reason=f"light.{service} with {', '.join(sorted(keys & (BRIGHTNESS_KEYS | COLOR_KEYS)))}")

    def _on_scene(self, service: str | None, data: dict[str, Any]) -> None:
        """A scene is being applied: let it win, on the first try.

        Lights a Home Assistant scene lists are taken over right away, before
        the scene's own commands run, so an update that is already on its way
        can't undo the scene. For scenes HA can't look into (Hue, Zigbee2MQTT
        groups), every adapted light that changes in the next seconds is
        taken over too.
        """
        if service not in ("turn_on", "apply", "create"):
            return
        if service == "create":
            return
        lights: set[str] = set()
        scene_name = "(scene.apply)"
        if service == "apply":
            lights.update(str(k) for k in (data.get("entities") or {}))
        else:
            for scene_id in self._referenced_entities(data, "scene."):
                state = self.hass.states.get(scene_id)
                scene_name = (state.attributes.get("friendly_name") if state else None) or scene_id
                members = state.attributes.get(ATTR_ENTITY_ID) if state else None
                if isinstance(members, list | tuple):
                    lights.update(m for m in members if isinstance(m, str))
        expanded: set[str] = set()
        for eid in lights:
            if eid.startswith("light."):
                expanded.update(self._expand(eid))
        now = dt_util.utcnow()
        self._scene_until = now + dt.timedelta(seconds=SCENE_WINDOW)
        if not expanded:
            self.log(
                "scene",
                f"{scene_name} started; Home Assistant can't see its lights, so lights "
                f"that change in the next {SCENE_WINDOW} s are taken over",
            )
        managed = set(self.managed_lights())
        for eid in expanded & managed:
            state = self.hass.states.get(eid)
            if state is not None and state.state == STATE_ON:
                self._mark_manual(
                    eid, {"brightness", "color"}, from_scene=True, reason=f"scene {scene_name}"
                )
            else:
                self._turn_on_with_attrs[eid] = now
        if self.wake:
            self.wake.lights.difference_update(expanded)
        self._touch(expanded)

    def _in_scene_window(self) -> bool:
        return self._scene_until is not None and dt_util.utcnow() < self._scene_until

    def _mark_manual(
        self,
        entity_id: str,
        what: set[str],
        *,
        from_scene: bool = False,
        reason: str = "changed by hand",
    ) -> None:
        """A light was changed by hand: stop adapting what changed (or all)."""
        self._touch({entity_id})
        if not self.conf.get(CONF_TAKE_OVER, True):
            # Take-over off: the next update simply puts it back.
            self._last_sent.pop(entity_id, None)
            self.log(entity_id, f"{reason}, but takeover is off: it will be adapted again")
            return
        if from_scene or self.conf.get(CONF_TAKE_OVER_MODE) == "pause_all":
            what = {"brightness", "color"}
        self._set_manual(entity_id, what, reason=reason)

    def _set_manual(
        self, entity_id: str, what: set[str], *, reason: str = "changed by hand"
    ) -> None:
        if not what <= self.manual.get(entity_id, set()):
            parts = " and ".join(sorted(what))
            self.log(entity_id, f"taken over ({parts} left alone): {reason}")
        self.manual.setdefault(entity_id, set()).update(what)
        self._manual_since[entity_id] = dt_util.utcnow()
        self._last_sent.pop(entity_id, None)
        _LOGGER.debug("Manual control on %s: %s", entity_id, what)
        self.notify()

    def _detect_outside_change(self, entity_id: str, new: Any) -> None:
        """Changes from an app or remote (not through HA) count as manual too."""
        if not self.conf.get(CONF_DETECT_NON_HA):
            return
        if self.wake and entity_id in self.wake.lights:
            return
        if entity_id not in self.managed_lights():
            return
        busy = self._busy_until.get(entity_id)
        if busy is not None and dt_util.utcnow() < busy:
            return
        sent = self._last_sent.get(entity_id)
        if not sent:
            return
        changed: set[str] = set()
        bri = new.attributes.get(ATTR_BRIGHTNESS)
        if ATTR_BRIGHTNESS in sent and bri is not None and abs(bri - sent[ATTR_BRIGHTNESS]) > 10:
            changed.add("brightness")
        kelvin = new.attributes.get(ATTR_COLOR_TEMP_KELVIN)
        if ATTR_RGB_COLOR in sent and new.attributes.get("color_mode") == "color_temp":
            changed.add("color")
        if ATTR_COLOR_TEMP_KELVIN in sent:
            if new.attributes.get("color_mode") not in (None, "color_temp"):
                changed.add("color")
            elif kelvin is not None and abs(kelvin - sent[ATTR_COLOR_TEMP_KELVIN]) > 150:
                changed.add("color")
        if changed:
            self._mark_manual(entity_id, changed, reason="changed outside Home Assistant")

    def set_manual_control(self, lights: set[str], manual: bool) -> None:
        """Mark lights as manually controlled (or hand them back)."""
        if manual:
            for eid in lights:
                self._set_manual(eid, {"brightness", "color"}, reason="set_manual_control")
        else:
            self.reset_manual(lights, reason="set_manual_control")

    def _expire_manual(self, now: dt.datetime) -> None:
        minutes = self.conf[CONF_MANUAL_RESET]
        if not minutes:
            return
        limit = dt.timedelta(minutes=minutes)
        for eid, since in list(self._manual_since.items()):
            if now - since >= limit:
                self.reset_manual({eid}, reason=f"{minutes:g} min passed")

    def reset_manual(
        self, lights: set[str] | None = None, *, reason: str = "Resume adaptive lighting"
    ) -> None:
        """Forget manual changes (all lights, or the given ones)."""
        targets = set(self.manual) if lights is None else lights
        for eid in targets:
            if self.manual.get(eid):
                self.log(eid, f"adapting again: {reason}")
            self.manual.pop(eid, None)
            self._manual_since.pop(eid, None)
            self._last_sent.pop(eid, None)
            self.remembered.pop(eid, None)
        self.notify()

    async def _on_light_state(self, event: Event) -> None:
        eid = event.data["entity_id"]
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if new is None:
            return
        if new.state == STATE_OFF:
            if not self.conf.get(CONF_KEEP_MANUAL_OFF):
                self.reset_manual({eid}, reason="switched off")
            elif self.manual.get(eid) and old is not None and old.state == STATE_ON:
                self.remembered[eid] = remembered_payload(old.attributes)
                self.log(eid, "switched off: stays taken over, its brightness and color remembered")
            self._restored_early.discard(eid)
            self._last_sent.pop(eid, None)
            if self.wake:
                self.wake.lights.discard(eid)
            return
        turned_on = new.state == STATE_ON and (old is None or old.state != STATE_ON)
        if self._is_own(new.context):
            return
        if not turned_on:
            if old is not None and old.state == STATE_ON and new.state == STATE_ON:
                if self._in_scene_window() and eid in self.managed_lights():
                    self._mark_manual(
                        eid, {"brightness", "color"}, from_scene=True, reason="changed by a scene"
                    )
                    return
                self._detect_outside_change(eid, new)
            return
        if eid in (self.wake.lights if self.wake else set()):
            self.log(eid, "switched on: part of the running wake-up, left to the alarm")
            return
        if self._in_scene_window() and self.conf[CONF_ADAPT_ON_TURN_ON] == "bare_only":
            self._turn_on_with_attrs.pop(eid, None)
            self._mark_manual(
                eid, {"brightness", "color"}, from_scene=True, reason="switched on by a scene"
            )
            return
        with_attrs = self._turn_on_with_attrs.pop(eid, None)
        if (
            with_attrs is not None
            and self.conf[CONF_ADAPT_ON_TURN_ON] == "bare_only"
            and dt_util.utcnow() - with_attrs < dt.timedelta(seconds=10)
        ):
            self._mark_manual(
                eid,
                {"brightness", "color"},
                reason="switched on with its own brightness or color",
            )
            return
        if eid in self._restored_early:
            self._restored_early.discard(eid)
            return
        if eid in self.managed_lights():
            paused = self.manual.get(eid, set())
            saved = self.remembered.pop(eid, None)
            if paused and saved:
                await self._restore(eid, saved, paused, new.attributes)
            if paused >= {"brightness", "color"}:
                if not saved:
                    self.log(eid, "switched on: left alone (still taken over)")
            elif paused:
                self.log(eid, f"switched on: adapted, except {' and '.join(sorted(paused))}")
            else:
                self.log(eid, "switched on (plain switch-on): adapted")
            await self.async_apply(
                transition=self.conf[CONF_INITIAL_TRANSITION], force=True, only={eid}
            )

    async def _restore(
        self,
        eid: str,
        saved: dict[str, Any],
        paused: set[str],
        now_attrs: Any,
        early: bool = False,
    ) -> None:
        """Put back what a taken-over light had before it was switched off."""
        data: dict[str, Any] = {}
        if "brightness" in paused and ATTR_BRIGHTNESS in saved:
            data[ATTR_BRIGHTNESS] = saved[ATTR_BRIGHTNESS]
        if "color" in paused:
            data.update({k: v for k, v in saved.items() if k != ATTR_BRIGHTNESS})
        if not data:
            return
        # Sent even if the light already reports these values: some bulbs
        # report their old color while actually showing white. Sent twice,
        # because a few bulbs ignore color commands right after power-on.
        same = not early and all(_same(now_attrs.get(k), v) for k, v in data.items())
        self.log(
            eid,
            "switched on: put back its scene/manual brightness and color (still taken over)"
            + (" [it reported them already]" if same else ""),
        )

        async def _send_restore(_now: Any = None, first: bool = False) -> None:
            state = self.hass.states.get(eid)
            if not self.manual.get(eid):
                return
            if not (first and early) and (state is None or state.state != STATE_ON):
                return
            try:
                await self.hass.services.async_call(
                    "light",
                    "turn_on",
                    {ATTR_ENTITY_ID: eid, **data},
                    blocking=True,
                    context=self._context(),
                )
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Could not restore %s", eid)

        await _send_restore(first=True)
        self._unsubs.append(async_call_later(self.hass, 2, _send_restore))

    # ------------------------------------------------------------------
    # Wake-up
    # ------------------------------------------------------------------
    def _external_alarm(self, now: dt.datetime) -> tuple[dt.datetime, str] | None:
        """The phone's alarm (iOS Shortcut) or the alarm sensor, if ahead (max 24 h)."""
        value = self.settings.get(S_IPHONE_ALARM)
        if isinstance(value, dt.datetime) and now < value <= now + dt.timedelta(hours=24):
            return value, "iphone"
        sensor = self.wake_conf.get(CONF_WAKE_ALARM_SENSOR)
        state = self.hass.states.get(sensor) if sensor else None
        if state is None:
            return None
        found: dt.datetime | None = None
        if state.attributes.get("timestamp") is not None and state.attributes.get(
            "has_date", True
        ):
            found = dt_util.utc_from_timestamp(float(state.attributes["timestamp"]))
        if found is None:
            found = dt_util.parse_datetime(state.state)
        if found is None:
            return None
        if found.tzinfo is None:
            found = found.replace(tzinfo=dt_util.get_default_time_zone())
        if now < found <= now + dt.timedelta(hours=24):
            return found, "sensor"
        return None

    def _fixed_next(self, alarm: WakeAlarm, now: dt.datetime) -> dt.datetime | None:
        """Next time this alarm rings by its own days and time."""
        local = dt_util.as_local(now)
        for days in range(8):
            day = local.date() + dt.timedelta(days=days)
            if WEEKDAYS[day.weekday()] not in alarm.days:
                continue
            when = dt_util.as_local(
                dt.datetime.combine(day, alarm.time).replace(
                    tzinfo=dt_util.get_default_time_zone()
                )
            )
            if when > now:
                return when
        return None

    def compute_next_alarms(
        self, now: dt.datetime | None = None
    ) -> dict[str, tuple[dt.datetime, str]]:
        """Next ring time and its source for every alarm that is switched on.

        An alarm with "follow the iPhone alarm" uses the phone's alarm instead
        of its own time while the phone reports one (the first such alarm, by
        name, if there are several).
        """
        now = now or dt_util.now()
        result: dict[str, tuple[dt.datetime, str]] = {}
        external = self._external_alarm(now)
        external_used = False
        for alarm in sorted(self.alarms.values(), key=lambda a: a.name.lower()):
            if not self.settings.get(alarm_on_key(alarm.alarm_id), True):
                continue
            skipped = self._skipped.get(alarm.alarm_id)
            if alarm.follow_iphone and external is not None and not external_used:
                external_used = True
                if external[0] != skipped:
                    result[alarm.alarm_id] = external
                    continue
            fixed = self._fixed_next(alarm, now)
            if fixed is not None and fixed == skipped:
                fixed = self._fixed_next(alarm, fixed + dt.timedelta(minutes=1))
            if fixed is not None:
                result[alarm.alarm_id] = (fixed, "fixed_time")
        return result

    def alarm_source(self) -> str | None:
        """Where the next alarm comes from (for the status sensor)."""
        nxt = self._next()
        return nxt[2] if nxt else None

    def _next(self) -> tuple[str, dt.datetime, str] | None:
        if not self.next_alarms:
            return None
        alarm_id = min(self.next_alarms, key=lambda k: self.next_alarms[k][0])
        when, source = self.next_alarms[alarm_id]
        return alarm_id, when, source

    @callback
    def schedule_wake_up(self) -> None:
        """(Re)plan the next wake-up from the current settings."""
        if self._wake_unsub:
            self._wake_unsub()
            self._wake_unsub = None
        self.next_alarms = {}
        self.next_wake = None
        if not self._started or not self.settings.get(S_WAKE_ENABLED):
            self.notify()
            return
        now = dt_util.now()
        self.next_alarms = self.compute_next_alarms(now)
        nxt = self._next()
        if nxt is None:
            self.notify()
            return
        alarm_id, ring, _source = nxt
        self.next_wake = ring
        alarm = self.alarms[alarm_id]
        start = ring - dt.timedelta(minutes=alarm.duration)
        if self.wake is not None and self.wake.end == ring:
            self.notify()
            return
        if start <= now:
            if self.presence_ok(alarm):
                self.hass.async_create_task(
                    self.async_start_wake_up(alarm_id, end=ring)
                )
            else:
                self._skipped[alarm_id] = ring
        else:
            self._wake_unsub = async_track_point_in_time(
                self.hass, self._wake_due, start
            )
        self.notify()

    def presence_ok(self, alarm: WakeAlarm) -> bool:
        """The alarm's "only when someone is home" condition."""
        if not alarm.presence:
            return True
        zone = self.hass.states.get(alarm.presence_zone)
        if alarm.presence_zone == "zone.home":
            zone_state = "home"
        else:
            zone_state = (
                zone.attributes.get("friendly_name") if zone else None
            ) or alarm.presence_zone.split(".", 1)[1]
        for eid in alarm.presence:
            state = self.hass.states.get(eid)
            if state is None:
                continue
            domain = eid.split(".", 1)[0]
            if domain == "zone":
                try:
                    if int(state.state) > 0:
                        return True
                except ValueError:
                    continue
            elif domain in ("person", "device_tracker"):
                if state.state == zone_state:
                    return True
            elif state.state == "on":
                return True
        return False

    async def _wake_due(self, _now: dt.datetime) -> None:
        self._wake_unsub = None
        nxt = self._next()
        if nxt is None:
            return
        alarm = self.alarms[nxt[0]]
        if not self.presence_ok(alarm):
            _LOGGER.info("Wake-up %s skipped: nobody is home", alarm.name)
            self._skipped[alarm.alarm_id] = nxt[1]
            self.schedule_wake_up()
            return
        await self.async_start_wake_up(nxt[0], end=nxt[1], scheduled=True)

    async def async_start_wake_up(
        self,
        alarm_id: str | None = None,
        *,
        end: dt.datetime | None = None,
        duration_minutes: float | None = None,
        from_off: bool = False,
        scheduled: bool = False,
    ) -> None:
        """Start an alarm's sunrise now; it ends at `end`.

        `from_off` (used by the test buttons) switches its lights off first,
        so the whole sunrise is visible.
        """
        if alarm_id is None:
            if not self.alarms:
                _LOGGER.warning("No wake-up alarms have been added")
                return
            alarm_id = sorted(self.alarms.values(), key=lambda a: a.name.lower())[0].alarm_id
        alarm = self.alarms.get(alarm_id)
        if alarm is None:
            _LOGGER.warning("Unknown wake-up alarm %s", alarm_id)
            return
        lights = set(self._alarm_lights(alarm))
        if not lights:
            _LOGGER.warning("Wake-up alarm %s has no lights", alarm.name)
            return
        await self.async_stop_wake_up(reschedule=False)
        self._cancel_auto_off()
        if from_off:
            await self.hass.services.async_call(
                "light",
                "turn_off",
                {ATTR_ENTITY_ID: sorted(lights)},
                blocking=True,
                context=self._context(),
            )
        now = dt_util.utcnow()
        if end is None:
            minutes = duration_minutes or alarm.duration
            end = now + dt.timedelta(minutes=minutes)
            start = now
        else:
            start = min(now, end - dt.timedelta(minutes=alarm.duration))
        floor: dict[str, int] = {}
        for eid in lights:
            state = self.hass.states.get(eid)
            if state is not None and state.state == STATE_ON:
                floor[eid] = int(state.attributes.get(ATTR_BRIGHTNESS) or 255)
        if self.wake_conf.get(CONF_WAKE_ENDS_SLEEP) and self.settings.get(S_SLEEP):
            self.settings[S_SLEEP] = False
        self.wake = WakeRun(
            start=start, end=end, lights=lights, alarm=alarm, floor=floor,
            scheduled=scheduled,
        )
        _LOGGER.info(
            "Wake-up %s started for %s (already on: %s), ends %s",
            alarm.name, sorted(lights), sorted(floor), end,
        )
        self._track_light_states()
        await self._wake_step(now)
        if self.wake is not None:
            self.wake.unsub = async_track_time_interval(
                self.hass, self._wake_step, dt.timedelta(seconds=WAKE_TICK)
            )
        self.notify()

    async def _wake_step(self, now: dt.datetime) -> None:
        """Move every wake-up light to the ramp's current value.

        No fades: many Zigbee bulbs (Lidl/Tuya especially) restart a fade
        from dark, or drop it, when a new command arrives. Instead the ramp is
        checked every couple of seconds and a light only gets a command when
        its value actually changed, which is at most one brightness level at
        a time and too small to see as a step.
        """
        run = self.wake
        if run is None:
            return
        alarm = run.alarm
        total = (run.end - run.start).total_seconds()
        progress = 1.0 if total <= 0 else (now - run.start).total_seconds() / total
        brightness, kelvin = curves.wake_up_values(
            progress,
            start_brightness=float(alarm.start_brightness),
            end_brightness=float(alarm.end_brightness),
            start_kelvin=int(alarm.start_color_temp),
            end_kelvin=int(alarm.end_color_temp),
        )
        kelvin = int(round(kelvin / KELVIN_STEP) * KELVIN_STEP)
        for eid in list(run.lights):
            if self.hass.states.get(eid) is None:
                continue
            data = self._light_payload(eid, brightness, kelvin)
            floor = run.floor.get(eid)
            if floor is not None:
                if data.get(ATTR_BRIGHTNESS, 0) <= floor:
                    continue  # already brighter than the ramp: wait
                run.floor.pop(eid)
            if data == run.last.get(eid) and eid in run.sent_on:
                continue
            run.last[eid] = data
            run.sent_on.add(eid)
            # An on/off-only light just gets switched on once.
            await self._send(eid, data, None, allow_empty=True)
        if progress >= 1.0 or not run.lights:
            if progress >= 1.0 and run.scheduled:
                self._schedule_auto_off(run)
            await self.async_stop_wake_up(reschedule=True)

    async def async_stop_wake_up(self, *, reschedule: bool = True) -> None:
        """Stop a running wake-up and hand the lights back to the schedule."""
        run = self.wake
        self.wake = None
        if run is not None:
            if run.unsub:
                run.unsub()
            _LOGGER.info("Wake-up finished")
            for eid in run.lights:
                self._last_sent.pop(eid, None)
        if reschedule:
            self.schedule_wake_up()
        self.notify()

    # ------------------------------------------------------------------
    # Live calibration preview
    # ------------------------------------------------------------------
    async def async_calibration_preview(self, values: dict[str, Any]) -> bool:
        """Show calibration values on the bulbs right away (not saved).

        `values` is the calibration page's form data. Only bulbs whose value
        changed get a command, without a fade, so dragging a slider is instant.
        """
        if not self.cal_fields or not self.settings.get(S_CALIBRATION):
            return False
        flat: dict[str, Any] = {}
        for key, value in values.items():
            if isinstance(value, dict):
                flat.update(value)
            else:
                flat[key] = value
        changed: set[str] = set()
        everything = False
        for key, setting in (
            ("reference_color", S_CAL_COLOR_TEMP),
            ("reference_brightness", S_CAL_BRIGHTNESS),
        ):
            if key in flat and float(flat[key]) != float(self.settings.get(setting) or 0):
                self.settings[setting] = float(flat[key])
                everything = True
        for label, (eid, kind) in self.cal_fields.items():
            if label not in flat:
                continue
            key = offset_key(eid) if kind == "offset" else scale_key(eid)
            value = float(flat[label])
            if float(self.settings.get(key, 0 if kind == "offset" else 100)) != value:
                self.settings[key] = value
                changed.add(eid)
        if everything:
            await self.async_apply(transition=0, force=True)
        elif changed:
            await self.async_apply(transition=0, force=True, only=changed)
        return True

    # ------------------------------------------------------------------
    # Auto-off after wake-up
    # ------------------------------------------------------------------
    def auto_off_time(self, alarm: WakeAlarm, rang: dt.datetime) -> dt.datetime | None:
        """When an alarm that rang at `rang` switches its lights off again."""
        if alarm.auto_off == "after":
            return rang + dt.timedelta(minutes=float(alarm.auto_off_minutes))
        if alarm.auto_off == "at":
            local = dt_util.as_local(rang)
            when = local.replace(
                hour=alarm.auto_off_time.hour,
                minute=alarm.auto_off_time.minute,
                second=alarm.auto_off_time.second,
                microsecond=0,
            )
            if when <= local:
                # Off time is before the alarm (e.g. the iPhone alarm rang
                # late): nothing to do today.
                return None
            return when
        return None

    def _schedule_auto_off(self, run: WakeRun) -> None:
        self._cancel_auto_off()
        when = self.auto_off_time(run.alarm, run.end)
        if when is None:
            return
        lights = set(self._alarm_lights(run.alarm))
        self.auto_off = AutoOff(alarm=run.alarm, lights=lights, when=when)
        self.auto_off.unsub = async_track_point_in_time(
            self.hass, self._auto_off_due, when
        )
        _LOGGER.info("Wake-up %s: lights go off at %s", run.alarm.name, when)
        self.notify()

    def _cancel_auto_off(self) -> None:
        if self.auto_off is not None:
            if self.auto_off.unsub:
                self.auto_off.unsub()
            self.auto_off = None

    def _touch(self, lights: set[str]) -> None:
        """Remember lights changed by hand after a wake-up."""
        if self.auto_off is None or not lights:
            return
        expanded: set[str] = set()
        for eid in lights:
            expanded.update(self._expand(eid) if eid.startswith("light.") else {eid})
        self.auto_off.touched.update((expanded | lights) & self.auto_off.lights)

    async def _auto_off_due(self, _now: dt.datetime) -> None:
        pending = self.auto_off
        self.auto_off = None
        if pending is None:
            return
        lights = set(pending.lights)
        if pending.alarm.auto_off_keep_changed:
            lights -= pending.touched
            lights -= {eid for eid, what in self.manual.items() if what}
        lights = {
            eid
            for eid in lights
            if (state := self.hass.states.get(eid)) is not None
            and state.state == STATE_ON
        }
        if not lights:
            _LOGGER.info("Wake-up %s: nothing to switch off", pending.alarm.name)
            self.notify()
            return
        _LOGGER.info("Wake-up %s: switching off %s", pending.alarm.name, sorted(lights))
        try:
            await self.hass.services.async_call(
                "light",
                "turn_off",
                {ATTR_ENTITY_ID: sorted(lights)},
                blocking=True,
                context=self._context(),
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Could not switch off the wake-up lights")
        self.notify()

    # ------------------------------------------------------------------
    # Diagnostics
    # ------------------------------------------------------------------
    def describe(self) -> dict[str, Any]:
        """Attributes for the status sensor."""
        brightness, kelvin, reason = self.targets()
        return {
            "mode": reason,
            "brightening_starts": self.ramp_starts()[0].isoformat(),
            "dimming_starts": self.ramp_starts()[1].isoformat(),
            "target_brightness_pct": round(brightness, 1),
            "target_color_temp_kelvin": kelvin,
            "lights": sorted(self.managed_lights()),
            "manual_control": {k: sorted(v) for k, v in self.manual.items() if v},
            "wake_up_running": self.wake is not None,
            "wake_up_lights": sorted(self.wake.lights) if self.wake else [],
            "next_wake_up": self.next_wake.isoformat() if self.next_wake else None,
            "next_wake_up_alarm": (
                self.alarms[n[0]].name if (n := self._next()) else None
            ),
            "next_wake_up_source": self.alarm_source(),
            "lights_off_at": self.auto_off.when.isoformat() if self.auto_off else None,
        }

    def expected_payload(self, entity_id: str) -> dict[str, Any]:
        """What the light would get right now (for debugging)."""
        brightness, kelvin, _ = self.targets()
        return self._light_payload(entity_id, brightness, kelvin)


ControllerCallback = Callable[[], None]
