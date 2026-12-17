"""Shared entity base for Adaptive Home Lighting.

Only a few entities exist: the master switches and status on the
"Adaptive Home" device, and one small device per wake-up alarm. All other
settings live in the integration's Configure dialogs.
"""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN, NAME, SIGNAL_UPDATE
from .controller import AdaptiveHomeController

MAIN_MODEL = "Master switches"


def unique_id_for(entry_id: str, key: str, alarm_id: str | None = None) -> str:
    """Stable unique id for a setting key (v4 scheme)."""
    base = f"{entry_id}_{key}" if alarm_id is None else f"{entry_id}_alarm_{alarm_id}_{key}"
    return base.replace("|", "_").replace(".", "_").replace(":", "_")


def device_identifier(entry_id: str, alarm_id: str | None = None) -> tuple[str, str]:
    """Device registry identifier: main device, or one per alarm."""
    return (DOMAIN, entry_id if alarm_id is None else f"{entry_id}_alarm_{alarm_id}")


class AdaptiveHomeEntity(Entity):
    """Base: refreshed on every controller change."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        controller: AdaptiveHomeController,
        key: str,
        name: str | None,
        alarm_id: str | None = None,
    ) -> None:
        """Bind to a controller setting and a device."""
        self.controller = controller
        self.key = key
        self.alarm_id = alarm_id
        self._attr_name = name
        self._attr_unique_id = unique_id_for(controller.entry_id, key, alarm_id)
        controller.expected_unique_ids.add(self._attr_unique_id)
        identifier = device_identifier(controller.entry_id, alarm_id)
        controller.expected_devices.add(identifier)
        if alarm_id is None:
            self._attr_device_info = DeviceInfo(
                identifiers={identifier},
                name=NAME,
                manufacturer="Adaptive Home Lighting",
                model=MAIN_MODEL,
                entry_type=DeviceEntryType.SERVICE,
            )
        else:
            alarm = controller.alarms[alarm_id]
            self._attr_device_info = DeviceInfo(
                identifiers={identifier},
                name=f"Wake-up {alarm.name}",
                manufacturer="Adaptive Home Lighting",
                model="Wake-up alarm",
                entry_type=DeviceEntryType.SERVICE,
                via_device=device_identifier(controller.entry_id),
            )

    async def async_added_to_hass(self) -> None:
        """Subscribe to controller updates."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self.async_write_ha_state)
        )


class RestoringEntity(AdaptiveHomeEntity, RestoreEntity):
    """A settings entity whose value survives restarts."""

    def parse_restored(self, state: str):  # noqa: ANN201
        """Turn a restored state string into a setting value (None = ignore)."""
        raise NotImplementedError

    async def async_added_to_hass(self) -> None:
        """Restore the last value into the controller."""
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if last is None or last.state in ("unknown", "unavailable"):
            return
        try:
            value = self.parse_restored(last.state)
        except (ValueError, TypeError):
            return
        if value is not None:
            self.controller.restore(self.key, value)
