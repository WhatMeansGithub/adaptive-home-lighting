"""Read-only status: current targets and the next wake-up."""

from __future__ import annotations

import datetime as dt
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import WAKE, AdaptiveHomeEntity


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
            NextWakeUp(controller, "next_wake_up", "Next alarm", WAKE),
        ]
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
    """When the next wake-up ramp ends (the alarm time)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:alarm"

    @property
    def native_value(self) -> dt.datetime | None:
        """Next alarm."""
        return self.controller.next_wake

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Source and running state."""
        return {
            "source": self.controller.alarm_source(),
            "running": self.controller.wake is not None,
        }
