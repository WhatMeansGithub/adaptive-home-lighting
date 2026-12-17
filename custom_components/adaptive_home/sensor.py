"""Status: current targets, the next wake-up, and each alarm's next ring."""

from __future__ import annotations

import datetime as dt
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import AdaptiveHomeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensors."""
    controller = hass.data[DOMAIN]
    async_add_entities(
        [
            TargetBrightness(controller, "target_brightness", "Target brightness"),
            TargetColorTemp(controller, "target_color_temp", "Target color temperature"),
            NextWakeUp(controller, "next_wake_up", "Next wake-up"),
            ManualLights(controller, "manual_lights", "Manually controlled lights"),
        ]
    )
    for alarm_id in controller.alarms:
        async_add_entities(
            [AlarmNextRing(controller, "next_ring", "Next ring", alarm_id)],
            config_subentry_id=alarm_id,
        )


class TargetBrightness(AdaptiveHomeEntity, SensorEntity):
    """Brightness % the lights are being steered to."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:brightness-auto"
    _attr_suggested_display_precision = 0
    _attr_should_poll = True  # follows the clock

    @property
    def native_value(self) -> float:
        """Current target."""
        return round(self.controller.targets()[0], 1)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Why."""
        return {"mode": self.controller.targets()[2]}


class TargetColorTemp(AdaptiveHomeEntity, SensorEntity):
    """Kelvin the lights are being steered to (before calibration)."""

    _attr_native_unit_of_measurement = UnitOfTemperature.KELVIN
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:sun-thermometer"
    _attr_should_poll = True

    @property
    def native_value(self) -> int:
        """Current target."""
        return self.controller.targets()[1]


class NextWakeUp(AdaptiveHomeEntity, SensorEntity):
    """When the next wake-up rings, over all alarms."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:alarm"

    @property
    def native_value(self) -> dt.datetime | None:
        """Next alarm."""
        return self.controller.next_wake

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Which alarm, source, and running state."""
        nxt = self.controller._next()  # noqa: SLF001
        return {
            "alarm": self.controller.alarms[nxt[0]].name if nxt else None,
            "source": nxt[2] if nxt else None,
            "running": self.controller.wake is not None,
        }


class ManualLights(AdaptiveHomeEntity, SensorEntity):
    """How many lights were taken over by hand (and which)."""

    _attr_icon = "mdi:hand-back-right"

    @property
    def native_value(self) -> int:
        """Count."""
        return sum(1 for v in self.controller.manual.values() if v)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Which lights, and what is paused on each."""
        return {
            "lights": {k: sorted(v) for k, v in self.controller.manual.items() if v}
        }


class AlarmNextRing(AdaptiveHomeEntity, SensorEntity):
    """When this alarm rings next (empty if off or no day picked)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:alarm"

    @property
    def native_value(self) -> dt.datetime | None:
        """Next ring."""
        nxt = self.controller.next_alarms.get(self.alarm_id)
        return nxt[0] if nxt else None
