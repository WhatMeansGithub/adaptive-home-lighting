"""UI setup for Adaptive Home Lighting."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ADAPT_ON_TURN_ON,
    CONF_INITIAL_TRANSITION,
    CONF_INTERVAL,
    CONF_LIGHTS,
    CONF_MANUAL_RESET,
    CONF_NO_BRIGHTNESS,
    CONF_NO_COLOR,
    CONF_NO_FADE,
    CONF_SEPARATE_COMMANDS,
    CONF_TRANSITION,
    CONF_WAKE_ALARM_SENSOR,
    CONF_WAKE_ENDS_SLEEP,
    CONF_WAKE_LIGHTS,
    DEFAULT_INITIAL_TRANSITION,
    DEFAULT_INTERVAL,
    DEFAULT_MANUAL_RESET,
    DEFAULT_TRANSITION,
    DOMAIN,
    NAME,
)

LIGHTS = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="light", multiple=True)
)


def _seconds(maximum: float, step: float = 1) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0, max=maximum, step=step, unit_of_measurement="s",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


class AdaptiveHomeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Two steps: which lights to adapt, then which to use for wake-up."""

    VERSION = 1

    def __init__(self) -> None:
        """Start."""
        self._lights: list[str] = []

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the lights (individual bulbs or light groups)."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_LIGHTS):
                errors[CONF_LIGHTS] = "no_lights"
            else:
                self._lights = user_input[CONF_LIGHTS]
                return await self.async_step_wake_up()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_LIGHTS): LIGHTS}),
            errors=errors,
        )

    async def async_step_wake_up(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the wake-up lights (all of them by default)."""
        if user_input is not None:
            return self.async_create_entry(
                title=NAME,
                data={
                    CONF_LIGHTS: self._lights,
                    CONF_WAKE_LIGHTS: user_input.get(CONF_WAKE_LIGHTS, []),
                },
            )
        return self.async_show_form(
            step_id="wake_up",
            data_schema=vol.Schema(
                {vol.Optional(CONF_WAKE_LIGHTS, default=self._lights): LIGHTS}
            ),
        )

    @staticmethod
    @callback
    def async_get_options_flow(_config_entry: ConfigEntry) -> OptionsFlow:
        """Options."""
        return AdaptiveHomeOptionsFlow()


class AdaptiveHomeOptionsFlow(OptionsFlow):
    """Change lights and the less common settings later."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """One form with everything."""
        current = {**self.config_entry.data, **self.config_entry.options}
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get(CONF_LIGHTS):
                errors[CONF_LIGHTS] = "no_lights"
            else:
                data = dict(user_input)
                for key in (CONF_WAKE_LIGHTS, CONF_NO_BRIGHTNESS, CONF_NO_COLOR, CONF_NO_FADE):
                    data.setdefault(key, [])
                data.setdefault(CONF_WAKE_ALARM_SENSOR, "")
                return self.async_create_entry(data=data)

        def opt(key: str, default: Any) -> vol.Optional:
            value = current.get(key, default)
            if value in (None, ""):
                return vol.Optional(key)
            return vol.Optional(key, default=value)

        schema = vol.Schema(
            {
                vol.Required(CONF_LIGHTS, default=current.get(CONF_LIGHTS, [])): LIGHTS,
                opt(CONF_WAKE_LIGHTS, []): LIGHTS,
                opt(CONF_NO_BRIGHTNESS, []): LIGHTS,
                opt(CONF_NO_COLOR, []): LIGHTS,
                opt(CONF_NO_FADE, []): LIGHTS,
                opt(CONF_WAKE_ALARM_SENSOR, None): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=["sensor", "input_datetime"])
                ),
                opt(CONF_SEPARATE_COMMANDS, False): selector.BooleanSelector(),
                opt(CONF_TRANSITION, DEFAULT_TRANSITION): _seconds(600),
                opt(CONF_INTERVAL, DEFAULT_INTERVAL): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=10, max=3600, step=1, unit_of_measurement="s",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                opt(CONF_INITIAL_TRANSITION, DEFAULT_INITIAL_TRANSITION): _seconds(60, 0.5),
                opt(CONF_MANUAL_RESET, DEFAULT_MANUAL_RESET): selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0, max=720, step=1, unit_of_measurement="min",
                        mode=selector.NumberSelectorMode.BOX,
                    )
                ),
                opt(CONF_ADAPT_ON_TURN_ON, "always"): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=["always", "bare_only"],
                        translation_key=CONF_ADAPT_ON_TURN_ON,
                    )
                ),
                opt(CONF_WAKE_ENDS_SLEEP, True): selector.BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
