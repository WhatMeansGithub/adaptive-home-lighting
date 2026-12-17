"""Numbers: schedule values, wake-up ramp, calibration, per-bulb offsets."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .controller import (
    S_BRIGHTEN_DURATION,
    S_CAL_BRIGHTNESS,
    S_CAL_COLOR_TEMP,
    S_DIM_DURATION,
    S_MAX_BRIGHTNESS,
    S_MAX_COLOR_TEMP,
    S_MIN_BRIGHTNESS,
    S_MIN_COLOR_TEMP,
    S_SLEEP_BRIGHTNESS,
    S_SLEEP_COLOR_TEMP,
    S_SUNRISE_OFFSET,
    S_SUNSET_OFFSET,
    S_WAKE_DURATION,
    S_WAKE_END_BRIGHTNESS,
    S_WAKE_END_COLOR_TEMP,
    S_WAKE_START_BRIGHTNESS,
    S_WAKE_START_COLOR_TEMP,
    offset_key,
    scale_key,
)
from .entity import CALIBRATION, SCHEDULE, WAKE, RestoringEntity, bulb_device

K = UnitOfTemperature.KELVIN
MIN = "min"
SLIDER, BOX = NumberMode.SLIDER, NumberMode.BOX

# key, name, min, max, step, unit, icon, device, mode
NUMBERS = [
    (S_MAX_BRIGHTNESS, "Day brightness", 1, 100, 1, PERCENTAGE, "mdi:brightness-7", SCHEDULE, SLIDER),
    (S_MIN_BRIGHTNESS, "Night brightness", 1, 100, 1, PERCENTAGE, "mdi:brightness-4", SCHEDULE, SLIDER),
    (S_DIM_DURATION, "Dimming duration", 0, 240, 5, MIN, "mdi:timer-sand", SCHEDULE, SLIDER),
    (S_BRIGHTEN_DURATION, "Brightening duration", 0, 240, 5, MIN, "mdi:timer-sand", SCHEDULE, SLIDER),
    (S_SUNRISE_OFFSET, "Sunrise offset", -180, 180, 5, MIN, "mdi:weather-sunset-up", SCHEDULE, BOX),
    (S_SUNSET_OFFSET, "Sunset offset", -180, 180, 5, MIN, "mdi:weather-sunset-down", SCHEDULE, BOX),
    (S_MIN_COLOR_TEMP, "Warmest color", 1500, 6500, 50, K, "mdi:thermometer-low", SCHEDULE, SLIDER),
    (S_MAX_COLOR_TEMP, "Coolest color", 1500, 6500, 50, K, "mdi:thermometer-high", SCHEDULE, SLIDER),
    (S_SLEEP_BRIGHTNESS, "Sleep brightness", 1, 100, 1, PERCENTAGE, "mdi:sleep", SCHEDULE, SLIDER),
    (S_SLEEP_COLOR_TEMP, "Sleep color", 1000, 6500, 50, K, "mdi:sleep", SCHEDULE, SLIDER),
    (S_WAKE_DURATION, "Duration", 5, 90, 5, MIN, "mdi:timer-sand", WAKE, SLIDER),
    (S_WAKE_START_BRIGHTNESS, "Start brightness", 1, 100, 1, PERCENTAGE, "mdi:brightness-4", WAKE, SLIDER),
    (S_WAKE_END_BRIGHTNESS, "End brightness", 1, 100, 1, PERCENTAGE, "mdi:brightness-7", WAKE, SLIDER),
    (S_WAKE_START_COLOR_TEMP, "Start color", 1000, 6500, 50, K, "mdi:thermometer-low", WAKE, SLIDER),
    (S_WAKE_END_COLOR_TEMP, "End color", 1000, 6500, 50, K, "mdi:thermometer-high", WAKE, SLIDER),
    (S_CAL_COLOR_TEMP, "Reference color", 1500, 6500, 50, K, "mdi:thermometer", CALIBRATION, SLIDER),
    (S_CAL_BRIGHTNESS, "Reference brightness", 1, 100, 1, PERCENTAGE, "mdi:brightness-6", CALIBRATION, SLIDER),
]


def bulb_numbers(controller, bulbs: list[str]) -> list[SettingNumber]:  # noqa: ANN001
    """Color offset and brightness scale for each bulb, on its own device."""
    entities: list[SettingNumber] = []
    for eid in bulbs:
        device = bulb_device(eid)
        entities.append(
            SettingNumber(
                controller, offset_key(eid), "Color offset",
                -1500, 1500, 25, K, "mdi:thermometer", device, BOX,
            )
        )
        entities.append(
            SettingNumber(
                controller, scale_key(eid), "Brightness scale",
                5, 300, 1, PERCENTAGE, "mdi:brightness-percent", device, BOX,
            )
        )
    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    _entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the numbers. Per-bulb ones are added once groups are known."""
    controller = hass.data[DOMAIN]
    async_add_entities([SettingNumber(controller, *spec) for spec in NUMBERS])
    controller.add_number_entities = async_add_entities


class SettingNumber(RestoringEntity, NumberEntity):
    """A numeric setting."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(  # noqa: PLR0913
        self,
        controller,  # noqa: ANN001
        key: str,
        name: str,
        minimum: float,
        maximum: float,
        step: float,
        unit: str,
        icon: str,
        device: str,
        mode: NumberMode,
    ) -> None:
        """Create."""
        super().__init__(controller, key, name, device)
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step
        self._attr_native_unit_of_measurement = unit
        self._attr_icon = icon
        self._attr_mode = mode

    def parse_restored(self, state: str) -> float:
        """String -> float."""
        return float(state)

    @property
    def native_value(self) -> float | None:
        """Current value."""
        value = self.controller.get(self.key)
        if value is None:
            # Per-bulb values start at "no change".
            return 100.0 if self.key.endswith("brightness_scale") else 0.0
        return float(value)

    async def async_set_native_value(self, value: float) -> None:
        """Set from the UI."""
        await self.controller.async_set(self.key, value)
