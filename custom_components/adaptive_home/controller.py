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
    ATTR_TRANSITION,
    brightness_supported,
    color_supported,
    color_temp_supported,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    EVENT_CALL_SERVICE,
    EVENT_HOMEASSISTANT_STARTED,
    EVENT_STATE_CHANGED,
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
    async_track_point_in_time,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.sun import get_astral_event_date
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
    CONF_WAKE_STEP,
    CONF_WAKE_UP,
    CONF_NO_FADE,
    CONF_WAKE_LIGHTS,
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


def wake_day_on_key(day: str) -> str:
    """Setting key: wake-up enabled on this weekday."""
    return f"wake_day_on_{day}"


def wake_day_time_key(day: str) -> str:
    """Setting key: wake-up (alarm) time on this weekday."""
    return f"wake_day_time_{day}"


S_IPHONE_ALARM = "iphone_alarm"
S_WAKE_DURATION = "wake_duration"
S_WAKE_START_BRIGHTNESS = "wake_start_brightness"
S_WAKE_END_BRIGHTNESS = "wake_end_brightness"
S_WAKE_START_COLOR_TEMP = "wake_start_color_temp"
S_WAKE_END_COLOR_TEMP = "wake_end_color_temp"
S_MORNING_MODE = "morning_follows"
S_EVENING_MODE = "evening_follows"
S_SUNRISE_OFFSET = "sunrise_offset"
S_SUNSET_OFFSET = "sunset_offset"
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
    S_MORNING_MODE,
    S_EVENING_MODE,
    S_SUNRISE_OFFSET,
    S_SUNSET_OFFSET,
    S_CAL_COLOR_TEMP,
    S_CAL_BRIGHTNESS,
}
WAKE_SETTINGS = {
    S_WAKE_ENABLED,
    S_IPHONE_ALARM,
    S_WAKE_DURATION,
    *(wake_day_on_key(d) for d in WEEKDAYS),
    *(wake_day_time_key(d) for d in WEEKDAYS),
}

QUICK_TRANSITION = 2  # seconds, for setting changes made on the dashboard
WAKE_TICK = 2  # seconds between wake-up ramp checks
KELVIN_STEP = 25  # wake-up colour changes in steps of this many Kelvin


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
class WakeRun:
    """A wake-up ramp in progress."""

    start: dt.datetime
    end: dt.datetime
    lights: set[str]
    unsub: CALLBACK_TYPE | None = None
    sent_on: set[str] = field(default_factory=set)
    # Brightness (0-255) of lights that were already on: they join the ramp
    # only once it gets brighter than this, so wake-up never dims a light.
    floor: dict[str, int] = field(default_factory=dict)
    last: dict[str, dict[str, Any]] = field(default_factory=dict)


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
        self.wake_entries: list[str] = list(conf.get(CONF_WAKE_LIGHTS) or [])
        self._no_fade_entries: list[str] = list(conf.get(CONF_NO_FADE) or [])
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
        self._own_contexts: deque[str] = deque(maxlen=500)
        # Lights that got a turn_on with explicit attributes while off.
        self._turn_on_with_attrs: dict[str, dt.datetime] = {}
        self.wake: WakeRun | None = None
        self.next_wake: dt.datetime | None = None
        self._wake_unsub: CALLBACK_TYPE | None = None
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

    async def async_set(self, key: str, value: Any) -> None:
        """Change a setting from an entity and react to it."""
        old = self.settings.get(key)
        self.settings[key] = value
        self.notify()
        if old == value or not self._started:
            return
        if key == S_ENABLED and value:
            # Turning the master back on starts fresh.
            self.reset_manual()
        if key in WAKE_SETTINGS or key.startswith("wake_"):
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

    def _wake_lights(self) -> list[str]:
        """Individual lights picked for wake-up (groups expanded)."""
        lights: list[str] = []
        for eid in self.wake_entries:
            lights.extend(self._expand(eid))
        return list(dict.fromkeys(lights))

    # ------------------------------------------------------------------
    # Targets
    # ------------------------------------------------------------------
    def _sun_time(self, event: str, offset_key_: str, now: dt.datetime) -> dt.time | None:
        """Today's local sunrise/sunset time of day, with its offset."""
        when = get_astral_event_date(self.hass, event, dt_util.as_local(now).date())
        if when is None:
            return None
        when += dt.timedelta(minutes=float(self.settings.get(offset_key_) or 0))
        return dt_util.as_local(when).time().replace(microsecond=0)

    def ramp_starts(self, now: dt.datetime | None = None) -> tuple[dt.time, dt.time]:
        """(brightening start, dimming start): fixed times or sunrise/sunset."""
        now = now or dt_util.now()
        up: dt.time = self.settings[S_BRIGHTEN_START]
        down: dt.time = self.settings[S_DIM_START]
        if self.settings.get(S_MORNING_MODE) == "sun":
            up = self._sun_time("sunrise", S_SUNRISE_OFFSET, now) or up
        if self.settings.get(S_EVENING_MODE) == "sun":
            down = self._sun_time("sunset", S_SUNSET_OFFSET, now) or down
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

    def sun_position(self, now: dt.datetime | None = None) -> float | None:
        """Sun position in [-1, 1] with the sunrise/sunset offsets applied."""
        now = now or dt_util.utcnow()
        shift = {
            curves.SUNRISE: float(self.settings.get(S_SUNRISE_OFFSET) or 0) * 60,
            curves.SUNSET: float(self.settings.get(S_SUNSET_OFFSET) or 0) * 60,
        }
        events: list[tuple[str, float]] = []
        today = dt_util.as_local(now).date()
        for days in (-1, 0, 1, 2):
            day = today + dt.timedelta(days=days)
            for name in (curves.SUNRISE, curves.NOON, curves.SUNSET, curves.MIDNIGHT):
                when = get_astral_event_date(self.hass, name, day)
                if when is not None:
                    events.append((name, when.timestamp() + shift.get(name, 0)))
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
            if color_temp_supported(modes):
                data[ATTR_COLOR_TEMP_KELVIN] = curves.calibrated_color_temp(
                    kelvin,
                    color_offset,
                    state.attributes.get("min_color_temp_kelvin"),
                    state.attributes.get("max_color_temp_kelvin"),
                )
            elif color_supported(modes):
                # HA converts kelvin to a colour for RGB-only lights.
                data[ATTR_COLOR_TEMP_KELVIN] = curves.calibrated_color_temp(
                    kelvin, color_offset, 1000, 10000
                )
        return data

    async def _send(
        self,
        entity_id: str,
        data: dict[str, Any],
        transition: float | None,
        *,
        allow_empty: bool = False,
    ) -> None:
        """Send one light.turn_on (or two, if configured)."""
        if not data and not allow_empty:
            return
        if entity_id in self.no_fade:
            transition = None
        chunks = (
            [{k: v} for k, v in data.items()]
            if self.conf[CONF_SEPARATE_COMMANDS] and len(data) > 1
            else [data]
        )
        if self.conf[CONF_SEPARATE_COMMANDS] and len(data) > 1 and allow_empty:
            # Switching on: send both at once so the light starts at the right colour.
            chunks = [data]
        for chunk in chunks:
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
            if not data:
                continue
            if not force and self._last_sent.get(eid) == data:
                continue
            self._last_sent[eid] = data
            await self._send(eid, data, transition)
        self.notify()

    async def _on_interval(self, now: dt.datetime) -> None:
        self._expire_manual(now)
        await self.async_apply()

    # ------------------------------------------------------------------
    # Manual control
    # ------------------------------------------------------------------
    def _referenced_lights(self, service_data: dict[str, Any]) -> set[str]:
        """Lights targeted by a service call (entity, area, device, groups)."""
        found: set[str] = set()

        def as_list(value: Any) -> list[str]:
            if value is None:
                return []
            if isinstance(value, str):
                return [v.strip() for v in value.split(",")]
            return list(value)

        for eid in as_list(service_data.get(ATTR_ENTITY_ID)):
            found.update(self._expand(eid))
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
        return {eid for eid in found if eid.startswith("light.")}

    @callback
    def _on_call_service(self, event: Event) -> None:
        if event.data.get("domain") != "light":
            return
        if self._is_own(event.context):
            return
        service = event.data.get("service")
        data = event.data.get("service_data") or {}
        lights = self._referenced_lights(data)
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
                continue
            if service != "turn_on":
                continue
            changed: set[str] = set()
            if keys & BRIGHTNESS_KEYS:
                changed.add("brightness")
            if keys & COLOR_KEYS:
                changed.add("color")
            if changed:
                self._mark_manual(eid, changed)

    def _mark_manual(self, entity_id: str, what: set[str]) -> None:
        self.manual.setdefault(entity_id, set()).update(what)
        self._manual_since[entity_id] = dt_util.utcnow()
        self._last_sent.pop(entity_id, None)
        _LOGGER.debug("Manual control on %s: %s", entity_id, what)
        self.notify()

    def _expire_manual(self, now: dt.datetime) -> None:
        minutes = self.conf[CONF_MANUAL_RESET]
        if not minutes:
            return
        limit = dt.timedelta(minutes=minutes)
        for eid, since in list(self._manual_since.items()):
            if now - since >= limit:
                self.reset_manual({eid})

    def reset_manual(self, lights: set[str] | None = None) -> None:
        """Forget manual changes (all lights, or the given ones)."""
        targets = set(self.manual) if lights is None else lights
        for eid in targets:
            self.manual.pop(eid, None)
            self._manual_since.pop(eid, None)
            self._last_sent.pop(eid, None)
        self.notify()

    async def _on_light_state(self, event: Event) -> None:
        eid = event.data["entity_id"]
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if new is None:
            return
        if new.state == STATE_OFF:
            self.reset_manual({eid})
            self._last_sent.pop(eid, None)
            if self.wake:
                self.wake.lights.discard(eid)
            return
        turned_on = new.state == STATE_ON and (old is None or old.state != STATE_ON)
        if not turned_on or self._is_own(new.context):
            return
        if eid in (self.wake.lights if self.wake else set()):
            return
        with_attrs = self._turn_on_with_attrs.pop(eid, None)
        if (
            with_attrs is not None
            and self.conf[CONF_ADAPT_ON_TURN_ON] == "bare_only"
            and dt_util.utcnow() - with_attrs < dt.timedelta(seconds=10)
        ):
            self._mark_manual(eid, {"brightness", "color"})
            return
        if eid in self.managed_lights():
            await self.async_apply(
                transition=self.conf[CONF_INITIAL_TRANSITION], force=True, only={eid}
            )

    # ------------------------------------------------------------------
    # Wake-up
    # ------------------------------------------------------------------
    def _alarm_from_iphone(self, now: dt.datetime) -> dt.datetime | None:
        """The alarm an iOS Shortcut reported, if it is still ahead (max 24 h)."""
        value = self.settings.get(S_IPHONE_ALARM)
        if not isinstance(value, dt.datetime):
            return None
        if value <= now or value - now > dt.timedelta(hours=24):
            return None
        return value

    def _alarm_from_sensor(self, now: dt.datetime) -> dt.datetime | None:
        sensor = self.wake_conf.get(CONF_WAKE_ALARM_SENSOR)
        if not sensor:
            return None
        state = self.hass.states.get(sensor)
        if state is None:
            return None
        value: dt.datetime | None = None
        if state.attributes.get("timestamp") is not None:
            # input_datetime helpers
            value = dt_util.utc_from_timestamp(float(state.attributes["timestamp"]))
            if not state.attributes.get("has_date", True):
                value = None
        if value is None:
            value = dt_util.parse_datetime(state.state)
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=dt_util.get_default_time_zone())
        if value <= now or value - now > dt.timedelta(days=2):
            return None
        return value

    def alarm_source(self) -> str | None:
        """Where the next alarm comes from (for the status sensor)."""
        now = dt_util.now()
        if self._alarm_from_iphone(now):
            return "iphone"
        if self._alarm_from_sensor(now):
            return "sensor"
        if self.next_wake:
            return "fixed_time"
        return None

    def compute_next_alarm(self, now: dt.datetime | None = None) -> dt.datetime | None:
        """When the next alarm is (the end of the wake-up ramp)."""
        now = now or dt_util.now()
        # 1. The iPhone's alarm, as reported by an iOS Shortcut.
        from_iphone = self._alarm_from_iphone(now)
        if from_iphone is not None:
            return from_iphone
        # 2. An optional timestamp sensor / input_datetime.
        from_sensor = self._alarm_from_sensor(now)
        if from_sensor is not None:
            return from_sensor
        # 3. The fixed time of each weekday that is switched on.
        local = dt_util.as_local(now)
        for days in range(8):
            day = local.date() + dt.timedelta(days=days)
            name = WEEKDAYS[day.weekday()]
            if not self.settings.get(wake_day_on_key(name)):
                continue
            wake_time: dt.time = self.settings[wake_day_time_key(name)]
            alarm = dt_util.as_local(
                dt.datetime.combine(day, wake_time).replace(
                    tzinfo=dt_util.get_default_time_zone()
                )
            )
            if alarm > now:
                return alarm
        return None

    @callback
    def schedule_wake_up(self) -> None:
        """(Re)plan the next wake-up from the current settings."""
        if self._wake_unsub:
            self._wake_unsub()
            self._wake_unsub = None
        self.next_wake = None
        if not self._started or not self.settings.get(S_WAKE_ENABLED):
            self.notify()
            return
        if not self._wake_lights():
            _LOGGER.warning("Wake-up is on but no wake-up lights are picked")
            self.notify()
            return
        now = dt_util.now()
        alarm = self.compute_next_alarm(now)
        if alarm is None:
            self.notify()
            return
        self.next_wake = alarm
        duration = dt.timedelta(minutes=float(self.settings[S_WAKE_DURATION]))
        start = alarm - duration
        if self.wake is not None and self.wake.end == alarm:
            self.notify()
            return
        if start <= now:
            self.hass.async_create_task(self.async_start_wake_up(end=alarm))
        else:
            self._wake_unsub = async_track_point_in_time(
                self.hass, self._wake_due, start
            )
        self.notify()

    async def _wake_due(self, _now: dt.datetime) -> None:
        self._wake_unsub = None
        if self.next_wake is not None:
            await self.async_start_wake_up(end=self.next_wake)

    async def async_start_wake_up(
        self,
        *,
        end: dt.datetime | None = None,
        duration_minutes: float | None = None,
        from_off: bool = False,
    ) -> None:
        """Start a wake-up ramp now that ends at `end`.

        `from_off` (used by the test button) switches the wake-up lights off
        first, so the whole sunrise is visible.
        """
        lights = set(self._wake_lights())
        if not lights:
            _LOGGER.warning("No wake-up lights are picked")
            return
        await self.async_stop_wake_up(reschedule=False)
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
            minutes = duration_minutes or float(self.settings[S_WAKE_DURATION])
            end = now + dt.timedelta(minutes=minutes)
        floor: dict[str, int] = {}
        for eid in lights:
            state = self.hass.states.get(eid)
            if state is not None and state.state == STATE_ON:
                floor[eid] = int(state.attributes.get(ATTR_BRIGHTNESS) or 255)
        if self.wake_conf.get(CONF_WAKE_ENDS_SLEEP) and self.settings.get(S_SLEEP):
            self.settings[S_SLEEP] = False
        planned_duration = dt.timedelta(minutes=float(self.settings[S_WAKE_DURATION]))
        start = min(now, end - planned_duration) if duration_minutes is None else now
        self.wake = WakeRun(start=start, end=end, lights=lights, floor=floor)
        _LOGGER.info(
            "Wake-up started for %s (already on: %s), ends %s",
            sorted(lights), sorted(floor), end,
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
        total = (run.end - run.start).total_seconds()
        progress = 1.0 if total <= 0 else (now - run.start).total_seconds() / total
        brightness, kelvin = curves.wake_up_values(
            progress,
            start_brightness=float(self.settings[S_WAKE_START_BRIGHTNESS]),
            end_brightness=float(self.settings[S_WAKE_END_BRIGHTNESS]),
            start_kelvin=int(self.settings[S_WAKE_START_COLOR_TEMP]),
            end_kelvin=int(self.settings[S_WAKE_END_COLOR_TEMP]),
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
            "next_wake_up_source": self.alarm_source(),
        }

    def expected_payload(self, entity_id: str) -> dict[str, Any]:
        """What the light would get right now (for debugging)."""
        brightness, kelvin, _ = self.targets()
        return self._light_payload(entity_id, brightness, kelvin)


ControllerCallback = Callable[[], None]
