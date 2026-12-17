"""Switches: the five master switches, and one per wake-up alarm."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .controller import (
    S_ADAPT_BRIGHTNESS,
    S_ADAPT_COLOR,
    S_ENABLED,
    S_SLEEP,
    S_WAKE_ENABLED,
    alarm_on_key,
)
from .entity import RestoringEntity

MASTERS = [
    (S_ENABLED, "Adaptive lighting", "mdi:theme-light-dark"),
    (S_ADAPT_BRIGHTNESS, "Adapt brightness", "mdi:brightness-auto"),
    (S_ADAPT_COLOR, "Adapt color", "mdi:sun-thermometer"),
    (S_SLEEP, "Sleep mode", "mdi:sleep"),
    (S_WAKE_ENABLED, "Wake-up light", "mdi:weather-sunset-up"),
]


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the switches."""
    controller = hass.data[DOMAIN]
    async_add_entities(SettingSwitch(controller, *spec) for spec in MASTERS)
    for alarm_id in controller.alarms:
        async_add_entities(
            [SettingSwitch(controller, alarm_on_key(alarm_id), None, "mdi:alarm", alarm_id)],
            config_subentry_id=alarm_id,
        )


class SettingSwitch(RestoringEntity, SwitchEntity):
    """A boolean setting."""

    def __init__(self, controller, key, name, icon, alarm_id=None) -> None:  # noqa: ANN001
        """Create."""
        super().__init__(controller, key, name, alarm_id)
        self._attr_icon = icon

    def parse_restored(self, state: str) -> bool | None:
        """on/off -> bool."""
        return {"on": True, "off": False}.get(state)

    @property
    def is_on(self) -> bool:
        """State from the controller (alarms default to on)."""
        return bool(self.controller.settings.get(self.key, True))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Show the full status on the main switch, details on alarms."""
        if self.key == S_ENABLED:
            return self.controller.describe()
        if self.alarm_id is not None:
            alarm = self.controller.alarms[self.alarm_id]
            nxt = self.controller.next_alarms.get(self.alarm_id)
            return {
                "days": alarm.days,
                "time": alarm.time.isoformat(timespec="minutes"),
                "lights": alarm.lights,
                "next_ring": nxt[0].isoformat() if nxt else None,
                "source": nxt[1] if nxt else None,
                "presence": alarm.presence,
                "turn_off": alarm.auto_off,
                "lights_off_at": (
                    off.when.isoformat()
                    if (off := self.controller.auto_off) and off.alarm.alarm_id == self.alarm_id
                    else None
                ),
            }
        return None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self.controller.async_set(self.key, True, self._context, self.entity_id)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        if self.key == S_WAKE_ENABLED and self.controller.wake is not None:
            await self.controller.async_stop_wake_up(reschedule=False)
        await self.controller.async_set(self.key, False, self._context, self.entity_id)
