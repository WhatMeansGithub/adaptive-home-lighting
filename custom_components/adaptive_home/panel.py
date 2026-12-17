"""The "Adaptive Home" page in the sidebar.

A full-page settings screen (like the automation editor), instead of the
small Configure dialogs: master switches, wake-up alarms (add, edit, test,
delete) and every settings page.

The page itself is a plain web component (frontend/adaptive-home-panel.js).
It drives the integration's own options and alarm flows through Home
Assistant's standard flow API, so the dialogs and the page always show the
same fields, descriptions and validation. One websocket command lists the
alarms with their entities.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, NAME
from .controller import (
    S_ADAPT_BRIGHTNESS,
    S_ADAPT_COLOR,
    S_ENABLED,
    S_IPHONE_ALARM,
    S_SLEEP,
    S_WAKE_ENABLED,
    AdaptiveHomeController,
    alarm_on_key,
)
from .entity import unique_id_for

_LOGGER = logging.getLogger(__name__)

URL_PATH = "adaptive-home"
STATIC_URL = "/adaptive_home_static"
ELEMENT = "adaptive-home-panel"
_STATIC_DONE = f"{DOMAIN}_static_registered"
_WS_DONE = f"{DOMAIN}_ws_registered"
_VERSION = f"{DOMAIN}_version"


async def async_setup_frontend(hass: HomeAssistant) -> None:
    """Serve the panel's script (once per Home Assistant run) and the websocket API."""
    if _VERSION not in hass.data:
        from homeassistant.loader import async_get_integration  # noqa: PLC0415

        hass.data[_VERSION] = str((await async_get_integration(hass, DOMAIN)).version)
    if not hass.data.get(_WS_DONE):
        hass.data[_WS_DONE] = True
        websocket_api.async_register_command(hass, ws_overview)
        websocket_api.async_register_command(hass, ws_calibration_preview)
    if hass.data.get(_STATIC_DONE) or "http" not in hass.config.components:
        return
    from homeassistant.components.http import StaticPathConfig  # noqa: PLC0415

    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
    )
    hass.data[_STATIC_DONE] = True


def overview(hass: HomeAssistant, controller: AdaptiveHomeController) -> dict[str, Any]:
    """Entities and alarms, for the page."""
    registry = er.async_get(hass)

    def eid(domain: str, key: str, alarm_id: str | None = None) -> str | None:
        return registry.async_get_entity_id(
            domain, DOMAIN, unique_id_for(controller.entry_id, key, alarm_id)
        )

    alarms = []
    for alarm in sorted(controller.alarms.values(), key=lambda a: a.name.lower()):
        nxt = controller.next_alarms.get(alarm.alarm_id)
        alarms.append(
            {
                "id": alarm.alarm_id,
                "name": alarm.name,
                "days": alarm.days,
                "time": alarm.time.isoformat(timespec="minutes"),
                "lights": alarm.lights,
                "follow_iphone": alarm.follow_iphone,
                "presence": alarm.presence,
                "auto_off": alarm.auto_off,
                "auto_off_minutes": alarm.auto_off_minutes,
                "auto_off_time": alarm.auto_off_time.isoformat(timespec="minutes"),
                "duration": alarm.duration,
                "next_ring": nxt[0].isoformat() if nxt else None,
                "source": nxt[1] if nxt else None,
                "switch": eid("switch", alarm_on_key(alarm.alarm_id), alarm.alarm_id),
                "test": eid("button", "test", alarm.alarm_id),
                "next_ring_sensor": eid("sensor", "next_ring", alarm.alarm_id),
            }
        )
    return {
        "entry_id": controller.entry_id,
        "version": hass.data.get(_VERSION),
        "masters": [
            e
            for e in (
                eid("switch", S_ENABLED),
                eid("switch", S_ADAPT_BRIGHTNESS),
                eid("switch", S_ADAPT_COLOR),
                eid("switch", S_SLEEP),
                eid("switch", S_WAKE_ENABLED),
            )
            if e
        ],
        "resume": eid("button", "reset_manual"),
        "manual": eid("sensor", "manual_lights"),
        "next_wake_up": eid("sensor", "next_wake_up"),
        "iphone_alarm": eid("datetime", S_IPHONE_ALARM),
        "target_brightness": eid("sensor", "target_brightness"),
        "target_color_temp": eid("sensor", "target_color_temp"),
        "alarms": alarms,
        "activity": list(controller.activity)[:40],
        "wake_up_running": controller.wake is not None,
        "wake_up_alarm": controller.wake.alarm.name if controller.wake else None,
    }


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/overview"})
@callback
def ws_overview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the page's overview."""
    controller: AdaptiveHomeController | None = hass.data.get(DOMAIN)
    if controller is None:
        connection.send_error(msg["id"], "not_loaded", "Adaptive Home isn't running")
        return
    connection.send_result(msg["id"], overview(hass, controller))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/calibration_preview",
        vol.Required("values"): dict,
    }
)
@websocket_api.async_response
async def ws_calibration_preview(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Show calibration values on the bulbs while the sliders move."""
    controller: AdaptiveHomeController | None = hass.data.get(DOMAIN)
    if controller is None or not await controller.async_calibration_preview(msg["values"]):
        connection.send_error(msg["id"], "not_calibrating", "The calibration page isn't open")
        return
    connection.send_result(msg["id"], {})


def async_register_panel(hass: HomeAssistant, controller: AdaptiveHomeController) -> bool:
    """Add the page to the sidebar. Returns False if it couldn't."""
    if not hass.data.get(_STATIC_DONE):
        _LOGGER.debug("No web server, skipping the Adaptive Home page")
        return False
    try:
        from homeassistant.components import frontend  # noqa: PLC0415

        frontend.async_register_built_in_panel(
            hass,
            "custom",
            sidebar_title=NAME,
            sidebar_icon="mdi:lightbulb-auto",
            frontend_url_path=URL_PATH,
            config={
                "_panel_custom": {
                    "name": ELEMENT,
                    "module_url": f"{STATIC_URL}/{ELEMENT}.js?v={hass.data.get(_VERSION, 0)}",
                    "embed_iframe": False,
                    "trust_external": False,
                },
                "entry_id": controller.entry_id,
            },
            require_admin=True,
            update=URL_PATH in hass.data.get(frontend.DATA_PANELS, {}),
        )
    except Exception:  # noqa: BLE001
        _LOGGER.warning("Could not add the Adaptive Home page", exc_info=True)
        return False
    return True


def async_remove_panel(hass: HomeAssistant) -> None:
    """Remove the page from the sidebar."""
    try:
        from homeassistant.components import frontend  # noqa: PLC0415

        frontend.async_remove_panel(hass, URL_PATH)
    except Exception:  # noqa: BLE001
        _LOGGER.debug("Could not remove the page", exc_info=True)
