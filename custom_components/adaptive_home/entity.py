"""Shared entity base for Adaptive Home Lighting.

Entities are spread over a few devices so each device page stays short:

- Adaptive Home              the master switches and status
- Adaptive Home Schedule     brightness schedule, color range, sleep values
- Adaptive Home Wake-up      per-day alarms and the sunrise ramp
- Adaptive Home Calibration  calibration mode and its reference values
- "<bulb> calibration"       one per bulb: color offset and brightness scale
"""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN, NAME, SIGNAL_UPDATE
from .controller import AdaptiveHomeController

MAIN = "main"
SCHEDULE = "schedule"
WAKE = "wakeup"
CALIBRATION = "calibration"

DEVICE_NAMES = {
    MAIN: NAME,
    SCHEDULE: f"{NAME} Schedule",
    WAKE: f"{NAME} Wake-up",
    CALIBRATION: f"{NAME} Calibration",
}
DEVICE_MODELS = {
    MAIN: "Master switches",
    SCHEDULE: "Brightness and color schedule",
    WAKE: "Wake-up light",
    CALIBRATION: "Calibration",
}


def bulb_device(entity_id: str) -> str:
    """Device key of a bulb's calibration device."""
    return f"bulb:{entity_id}"


def unique_id_for(entry_id: str, key: str, device: str = MAIN) -> str:
    """Stable unique id for a setting key on a device."""
    base = f"{entry_id}_{key}" if device == MAIN else f"{entry_id}_v3_{key}"
    return base.replace("|", "_").replace(".", "_")


def device_identifier(entry_id: str, device: str) -> tuple[str, str]:
    """Device registry identifier."""
    return (DOMAIN, entry_id if device == MAIN else f"{entry_id}_{device}")


def light_label(hass, entity_id: str) -> str:  # noqa: ANN001
    """Readable name for a light: its friendly name if known."""
    state = hass.states.get(entity_id)
    if state is not None and state.attributes.get("friendly_name"):
        return str(state.attributes["friendly_name"])
    return entity_id.split(".", 1)[1].replace("_", " ").capitalize()


class AdaptiveHomeEntity(Entity):
    """Base: refreshed on every controller change."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        controller: AdaptiveHomeController,
        key: str,
        name: str,
        device: str = MAIN,
    ) -> None:
        """Bind to a controller setting and a device."""
        self.controller = controller
        self.key = key
        self._attr_name = name
        self._attr_unique_id = unique_id_for(controller.entry_id, key, device)
        controller.expected_unique_ids.add(self._attr_unique_id)
        identifier = device_identifier(controller.entry_id, device)
        controller.expected_devices.add(identifier)
        if device.startswith("bulb:"):
            bulb = device.split(":", 1)[1]
            dev_name = f"{light_label(controller.hass, bulb)} calibration"
            model = f"Calibration for {bulb}"
        else:
            dev_name = DEVICE_NAMES[device]
            model = DEVICE_MODELS[device]
        info = DeviceInfo(
            identifiers={identifier},
            name=dev_name,
            manufacturer="Adaptive Home Lighting",
            model=model,
            entry_type=DeviceEntryType.SERVICE,
        )
        if device != MAIN:
            info["via_device"] = device_identifier(controller.entry_id, MAIN)
        self._attr_device_info = info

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
