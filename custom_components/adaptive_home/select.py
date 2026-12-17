"""Choices: brightness by clock or by sun, and the dimming curve."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import BRIGHTNESS_MODES, CURVES, DOMAIN
from .controller import S_CURVE, S_EVENING_MODE, S_MORNING_MODE
from .entity import SCHEDULE, RestoringEntity


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the selects."""
    controller = hass.data[DOMAIN]
    async_add_entities(
        [
            SettingSelect(controller, S_MORNING_MODE, "Brightening follows", BRIGHTNESS_MODES, "mdi:weather-sunset-up"),
            SettingSelect(controller, S_EVENING_MODE, "Dimming follows", BRIGHTNESS_MODES, "mdi:weather-sunset-down"),
            SettingSelect(controller, S_CURVE, "Curve", CURVES, "mdi:chart-bell-curve"),
        ]
    )


class SettingSelect(RestoringEntity, SelectEntity):
    """A choice setting."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, controller, key, name, options, icon) -> None:  # noqa: ANN001
        """Create."""
        super().__init__(controller, key, name, SCHEDULE)
        self._attr_translation_key = key
        self._attr_options = list(options)
        self._attr_icon = icon

    def parse_restored(self, state: str) -> str | None:
        """Only accept known options."""
        return state if state in self._attr_options else None

    @property
    def current_option(self) -> str | None:
        """Current value."""
        return self.controller.get(self.key)

    async def async_select_option(self, option: str) -> None:
        """Set from the UI."""
        await self.controller.async_set(self.key, option)
