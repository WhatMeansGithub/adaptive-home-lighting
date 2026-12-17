"""Times of day: schedule start times and one alarm time per weekday."""

from __future__ import annotations

import datetime as dt

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .controller import S_BRIGHTEN_START, S_DIM_START, WEEKDAYS, wake_day_time_key
from .entity import SCHEDULE, WAKE, RestoringEntity


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the time entities."""
    controller = hass.data[DOMAIN]
    entities = [
        SettingTime(controller, S_DIM_START, "Dimming starts", "mdi:weather-sunset-down", SCHEDULE),
        SettingTime(controller, S_BRIGHTEN_START, "Brightening starts", "mdi:weather-sunset-up", SCHEDULE),
    ]
    entities.extend(
        SettingTime(
            controller, wake_day_time_key(day), f"{day.capitalize()} alarm", "mdi:alarm", WAKE
        )
        for day in WEEKDAYS
    )
    async_add_entities(entities)


class SettingTime(RestoringEntity, TimeEntity):
    """A time-of-day setting."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller, key: str, name: str, icon: str, device: str) -> None:  # noqa: ANN001
        """Create."""
        super().__init__(controller, key, name, device)
        self._attr_icon = icon

    def parse_restored(self, state: str) -> dt.time:
        """HH:MM:SS -> time."""
        return dt.time.fromisoformat(state)

    @property
    def native_value(self) -> dt.time | None:
        """Current value."""
        return self.controller.get(self.key)

    async def async_set_value(self, value: dt.time) -> None:
        """Set from the UI."""
        await self.controller.async_set(self.key, value)
