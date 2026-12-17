"""One-tap actions."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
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
    """Set up the buttons."""
    controller = hass.data[DOMAIN]
    async_add_entities(
        [
            ResetManual(controller, "reset_manual", "Resume all lights"),
            TestWakeUp(controller, "test_wake_up", "Run 2-minute test", WAKE),
            StopWakeUp(controller, "stop_wake_up", "Stop wake-up now", WAKE),
        ]
    )


class ResetManual(AdaptiveHomeEntity, ButtonEntity):
    """Let every light follow the schedule again."""

    _attr_icon = "mdi:restore"

    async def async_press(self) -> None:
        """Reset and re-apply."""
        self.controller.reset_manual()
        await self.controller.async_apply(transition=2, force=True)


class TestWakeUp(AdaptiveHomeEntity, ButtonEntity):
    """Run a compressed wake-up now, to check that it works."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:alarm-check"

    async def async_press(self) -> None:
        """Switch the wake-up lights off, then run a 2-minute sunrise."""
        await self.controller.async_start_wake_up(duration_minutes=2, from_off=True)


class StopWakeUp(AdaptiveHomeEntity, ButtonEntity):
    """Stop a running wake-up."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:alarm-off"

    async def async_press(self) -> None:
        """Stop."""
        await self.controller.async_stop_wake_up()
