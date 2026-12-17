"""Buttons: resume adaptive lighting, and test each wake-up alarm."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import AdaptiveHomeEntity


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the buttons."""
    controller = hass.data[DOMAIN]
    async_add_entities(
        [ResumeAdaptive(controller, "reset_manual", "Resume adaptive lighting")]
    )
    for alarm_id in controller.alarms:
        async_add_entities(
            [TestAlarm(controller, "test", "Test (2 min)", alarm_id)],
            config_subentry_id=alarm_id,
        )


class ResumeAdaptive(AdaptiveHomeEntity, ButtonEntity):
    """Lights you changed by hand follow the schedule again."""

    _attr_icon = "mdi:restore"

    async def async_press(self) -> None:
        """Reset and re-apply."""
        self.controller.reset_manual()
        await self.controller.async_apply(transition=2, force=True)


class TestAlarm(AdaptiveHomeEntity, ButtonEntity):
    """Switch this alarm's lights off, then run a 2-minute sunrise."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:alarm-check"

    async def async_press(self) -> None:
        """Run."""
        await self.controller.async_start_wake_up(
            self.alarm_id, duration_minutes=2, from_off=True
        )
