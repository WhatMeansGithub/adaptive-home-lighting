from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
import pytest

from .test_integration import CT, ENTRY_DATA, OPTIONS, for_light, lights, setup  # noqa: F401

DOMAIN = "adaptive_home"


@pytest.fixture(autouse=True)
def auto_enable(enable_custom_integrations):
    yield


async def test_user_flow(hass):
    hass.states.async_set("light.a", "on", {"supported_color_modes": ["color_temp"]})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"lights": []})
    assert result["errors"] == {"lights": "no_lights"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"lights": ["light.a"]}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"lights": ["light.a"]}
    await hass.async_block_till_done()
    assert hass.states.get("switch.adaptive_home_sleep_mode") is not None
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT


async def open_page(hass, entry, page):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert page in result["menu_options"]
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": page}
    )


async def test_options_schedule_page(hass, lights, freezer):  # noqa: F811
    entry = await setup(hass, freezer, "2026-12-17 21:30:00+01:00")
    result = await open_page(hass, entry, "schedule")
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "schedule"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "morning": {"morning_follows": "clock", "brighten_start": "06:00:00", "brighten_duration": 60},
            "evening": {"evening_follows": "clock", "dim_start": "22:00:00", "dim_duration": 60},
            "levels": {"max_brightness": 90, "min_brightness": 20, "curve": "linear"},
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["dim_start"] == "22:00:00"
    assert entry.options["calibration"] == OPTIONS["calibration"]  # other pages kept
    # 21:30, dimming now starts 22:00: day brightness
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 90


async def test_options_lights_and_manual_pages(hass, lights, freezer):  # noqa: F811
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    result = await open_page(hass, entry, "lights")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"lights": ["light.bright_group", "light.lifx"], "lights_without_brightness": ["light.lifx"]},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    lights.clear()
    await hass.services.async_call(DOMAIN, "apply", {}, blocking=True)
    assert "brightness" not in for_light(lights, "light.lifx")[-1].data
    assert for_light(lights, "light.dim_only") == []
    result = await open_page(hass, entry, "manual")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"take_over_control": True, "take_over_mode": "pause_all"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["take_over_mode"] == "pause_all"


async def test_calibration_page_is_live_and_undone_on_close(hass, lights, freezer):  # noqa: F811
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    result = await open_page(hass, entry, "calibrate")
    assert result["step_id"] == "calibrate"
    await hass.async_block_till_done()
    # Everything shows the reference color
    assert for_light(lights, "light.lifx")[-1].data["color_temp_kelvin"] == 2700
    fields = [str(k) for k in result["data_schema"].schema]
    ikea_offset = next(f for f in fields if f.startswith("light.ikea_1") and "color" in f)
    lights.clear()
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"reference": {"reference_color": 2700, "reference_brightness": 60}, ikea_offset: 300, "finish": False},
    )
    assert result["step_id"] == "calibrate"
    await hass.async_block_till_done()
    assert for_light(lights, "light.ikea_1")[-1].data["color_temp_kelvin"] == 3000
    # Close without saving: back to the saved offset
    hass.config_entries.options.async_abort(result["flow_id"])
    await hass.async_block_till_done()
    controller = hass.data[DOMAIN]
    from custom_components.adaptive_home.controller import S_CALIBRATION, offset_key

    assert controller.settings[S_CALIBRATION] is False
    assert controller.settings[offset_key("light.ikea_1")] == 100
    # Again, and save this time
    result = await open_page(hass, entry, "calibrate")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"reference": {}, ikea_offset: 250, "finish": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["calibration"]["light.ikea_1"] == {"offset": 250, "scale": 80}


async def test_add_and_change_alarm(hass, lights, freezer):  # noqa: F811
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00", alarms=[])
    assert hass.states.get("sensor.adaptive_home_next_wake_up").state == "unknown"
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "wake_up_alarm"), context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": " ", "time": "07:30:00", "days": [], "follow_iphone": False, "lights": ["light.lifx"], "presence_section": {}, "auto_off_section": {}, "ramp": {}}
    )
    assert result["errors"] == {"name": "no_name", "days": "no_days"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "name": "Workdays",
            "time": "07:30:00",
            "days": ["monday", "friday"],
            "lights": ["light.lifx"],
            "follow_iphone": False,
            "presence_section": {"presence": ["person.denny"], "presence_zone": "zone.home"},
            "auto_off_section": {"auto_off": "at", "auto_off_time": "08:45:00"},
            "ramp": {"duration": 20},
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    sub = next(iter(entry.subentries.values()))
    assert sub.title == "Workdays"
    assert sub.data["presence"] == ["person.denny"] and sub.data["auto_off"] == "at"
    assert hass.states.get("switch.wake_up_workdays").state == "on"
    controller = hass.data[DOMAIN]
    a = controller.alarms[sub.subentry_id]
    assert a.duration == 20 and a.auto_off_time.hour == 8
    # Friday 07:30
    assert hass.states.get("sensor.adaptive_home_next_wake_up").state.startswith("2026-12-18T06:30")
    # Change it
    result = await entry.start_subentry_reconfigure_flow(hass, sub.subentry_id)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"name": "Mondays", "time": "06:00:00", "days": ["monday"], "lights": ["light.lifx"], "follow_iphone": False, "presence_section": {}, "auto_off_section": {}, "ramp": {}},
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.subentries[sub.subentry_id].title == "Mondays"
    assert hass.states.get("sensor.adaptive_home_next_wake_up").state.startswith("2026-12-21T05:00")


async def test_sun_page_earliest_sunset(hass, lights, freezer):  # noqa: F811
    entry = await setup(hass, freezer, "2026-12-17 17:00:00+01:00")
    # Real sunset in Berlin is ~16:00: already warmest
    assert hass.states.get("sensor.adaptive_home_target_color_temperature").state == "2200"
    result = await open_page(hass, entry, "sun")
    assert result["step_id"] == "sun"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"sunrise_offset": 0, "sunset_offset": 0, "earliest_sunset": "19:00:00",
         "sun_adjust_color": True, "sun_adjust_brightness": True},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert int(hass.states.get("sensor.adaptive_home_target_color_temperature").state) > 2500
    controller = hass.data[DOMAIN]
    # Summer: the real sunset (~21:30) is later, so the clamp changes nothing
    import datetime as dt
    june = dt.datetime(2026, 6, 20, 20, 0, tzinfo=dt.timezone(dt.timedelta(hours=2)))
    clamped = controller.sun_position(june)
    controller.settings["earliest_sunset"] = ""
    assert abs(controller.sun_position(june) - clamped) < 1e-6
    # Only for brightness: color follows the real sun again
    result = await open_page(hass, entry, "sun")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"sunrise_offset": 0, "sunset_offset": 0, "earliest_sunset": "19:00:00",
         "sun_adjust_color": False, "sun_adjust_brightness": True},
    )
    await hass.async_block_till_done()
    assert hass.states.get("sensor.adaptive_home_target_color_temperature").state == "2200"
    # Clearing the time field removes the clamp
    result = await open_page(hass, entry, "sun")
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"sunrise_offset": 0, "sunset_offset": 0}
    )
    await hass.async_block_till_done()
    assert entry.options["earliest_sunset"] == ""


async def test_sun_adjustments_for_brightness_only_when_ticked(hass, lights, freezer):  # noqa: F811
    entry = await setup(
        hass, freezer, "2026-12-17 12:00:00+01:00",
        options={"evening_follows": "sun", "earliest_sunset": "19:00:00", "sun_adjust_brightness": False},
    )
    controller = hass.data[DOMAIN]
    assert controller.ramp_starts()[1].hour == 15  # real sunset ~15:55
    hass.config_entries.async_update_entry(entry, options={**entry.options, "sun_adjust_brightness": True})
    await hass.async_block_till_done()
    assert hass.data[DOMAIN].ramp_starts()[1].hour == 19


async def test_calibration_live_preview(hass, lights, freezer, hass_ws_client):  # noqa: F811
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    controller = hass.data[DOMAIN]
    assert not await controller.async_calibration_preview({"x": 1})  # page not open
    result = await open_page(hass, entry, "calibrate")
    await hass.async_block_till_done()
    fields = [str(k) for k in result["data_schema"].schema]
    ikea_offset = next(f for f in fields if f.startswith("light.ikea_1") and "color" in f)
    lifx_scale = next(f for f in fields if f.startswith("light.lifx") and "bright" in f)
    lights.clear()
    assert await controller.async_calibration_preview(
        {"reference": {"reference_color": 2700, "reference_brightness": 60}, ikea_offset: 400, lifx_scale: 100}
    )
    await hass.async_block_till_done()
    # Only the changed bulb, instantly
    sent = for_light(lights, "light.ikea_1")
    assert sent and sent[-1].data["color_temp_kelvin"] == 3100
    assert "transition" not in sent[-1].data or sent[-1].data["transition"] == 0
    assert for_light(lights, "light.lifx") == []
    # Moving the reference updates every bulb
    lights.clear()
    await controller.async_calibration_preview({"reference": {"reference_color": 3000}})
    await hass.async_block_till_done()
    assert for_light(lights, "light.lifx")[-1].data["color_temp_kelvin"] == 3000
    # Nothing saved until the page is saved; closing undoes it
    assert entry.options["calibration"]["light.ikea_1"]["offset"] == 100
    hass.config_entries.options.async_abort(result["flow_id"])
    await hass.async_block_till_done()
    assert controller.cal_fields == {}
    assert not await controller.async_calibration_preview({ikea_offset: 0})
