"""Switches: the five master switches, calibration mode, and wake-up days."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .controller import (
    S_ADAPT_BRIGHTNESS,
    S_ADAPT_COLOR,
    S_CALIBRATION,
    S_ENABLED,
    S_SLEEP,
    S_WAKE_ENABLED,
    WEEKDAYS,
    wake_day_on_key,
)
from .entity import CALIBRATION, MAIN, WAKE, RestoringEntity

# key, name, icon, device, category
SWITCHES = [
    (S_ENABLED, "Adaptive lighting", "mdi:theme-light-dark", MAIN, None),
    (S_ADAPT_BRIGHTNESS, "Adapt brightness", "mdi:brightness-auto", MAIN, None),
    (S_ADAPT_COLOR, "Adapt color", "mdi:sun-thermometer", MAIN, None),
    (S_SLEEP, "Sleep mode", "mdi:sleep", MAIN, None),
    (S_WAKE_ENABLED, "Wake-up light", "mdi:weather-sunset-up", MAIN, None),
    (S_CALIBRATION, "Active", "mdi:tune-vertical", CALIBRATION, EntityCategory.CONFIG),
]


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the switches."""
    controller = hass.data[DOMAIN]
    entities = [SettingSwitch(controller, *spec) for spec in SWITCHES]
    entities.extend(
        SettingSwitch(
            controller,
            wake_day_on_key(day),
            day.capitalize(),
            "mdi:calendar-check",
            WAKE,
            EntityCategory.CONFIG,
        )
        for day in WEEKDAYS
    )
    async_add_entities(entities)


class SettingSwitch(RestoringEntity, SwitchEntity):
    """A boolean setting."""

    def __init__(self, controller, key, name, icon, device, category) -> None:  # noqa: ANN001, PLR0913
        """Create."""
        super().__init__(controller, key, name, device)
        self._attr_icon = icon
        self._attr_entity_category = category

    def parse_restored(self, state: str) -> bool | None:
        """on/off -> bool."""
        return {"on": True, "off": False}.get(state)

    @property
    def is_on(self) -> bool:
        """State from the controller."""
        return bool(self.controller.get(self.key))

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Show the full status on the main switch."""
        if self.key == S_ENABLED:
            return self.controller.describe()
        return None

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on."""
        await self.controller.async_set(self.key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off."""
        await self.controller.async_set(self.key, False)
