"""The iPhone's next alarm, as pushed by an iOS Shortcut."""

from __future__ import annotations

import datetime as dt

from homeassistant.components.datetime import DateTimeEntity
from homeassistant.const import EntityCategory
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .controller import S_IPHONE_ALARM
from .entity import WAKE, RestoringEntity


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the alarm entity."""
    async_add_entities([IphoneAlarm(hass.data[DOMAIN], S_IPHONE_ALARM, "iPhone alarm", WAKE)])


class IphoneAlarm(RestoringEntity, DateTimeEntity):
    """Next alarm from the phone. Empty when there is none."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:cellphone-sound"

    def parse_restored(self, state: str) -> dt.datetime | None:
        """ISO string -> datetime."""
        return dt_util.parse_datetime(state)

    @property
    def native_value(self) -> dt.datetime | None:
        """Current value."""
        return self.controller.get(self.key)

    async def async_set_value(self, value: dt.datetime) -> None:
        """Set from the UI or datetime.set_value."""
        await self.controller.async_set(self.key, value)
