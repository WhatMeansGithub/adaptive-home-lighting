import datetime as dt

import pytest
from homeassistant.core import Context, HomeAssistant, ServiceCall, State
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache,
)

DOMAIN = "adaptive_home"

CT = {
    "supported_color_modes": ["color_temp"],
    "min_color_temp_kelvin": 2200,
    "max_color_temp_kelvin": 4000,
}


@pytest.fixture(autouse=True)
def auto_enable(enable_custom_integrations):
    yield


@pytest.fixture
async def lights(hass: HomeAssistant):
    calls: list[ServiceCall] = []
    hass.states.async_set("light.ikea_1", "on", CT)
    hass.states.async_set("light.ikea_2", "off", CT)
    hass.states.async_set(
        "light.lifx", "on", {"supported_color_modes": ["color_temp", "hs"], "min_color_temp_kelvin": 1500, "max_color_temp_kelvin": 9000}
    )
    hass.states.async_set("light.dim_only", "on", {"supported_color_modes": ["brightness"]})
    hass.states.async_set(
        "light.bright_group", "on", {"entity_id": ["light.ikea_1", "light.ikea_2"], **CT}
    )

    async def turn_on(call: ServiceCall):
        calls.append(call)
        ids = call.data["entity_id"]
        ids = [ids] if isinstance(ids, str) else ids
        for eid in ids:
            st = hass.states.get(eid)
            attrs = dict(st.attributes)
            for k in ("brightness", "color_temp_kelvin"):
                if k in call.data:
                    attrs[k] = call.data[k]
            hass.states.async_set(eid, "on", attrs, context=call.context)

    async def turn_off(call: ServiceCall):
        calls.append(call)
        ids = call.data["entity_id"]
        ids = [ids] if isinstance(ids, str) else ids
        for eid in ids:
            st = hass.states.get(eid)
            hass.states.async_set(eid, "off", st.attributes, context=call.context)

    hass.services.async_register("light", "turn_on", turn_on)
    hass.services.async_register("light", "turn_off", turn_off)
    return calls


ENTRY_DATA = {
    "lights": ["light.bright_group", "light.ikea_2", "light.lifx", "light.dim_only"],
    "wake_up_lights": ["light.bright_group", "light.ikea_2", "light.lifx"],
}

# Dashboard values as if set earlier (restored on start)
RESTORED = {
    "number.ikea_1_calibration_brightness_scale": "80",
    "number.ikea_1_calibration_color_offset": "100",
    "number.ikea_2_calibration_color_offset": "-100",
    "time.adaptive_home_schedule_dimming_starts": "21:00:00",
    "number.adaptive_home_schedule_dimming_duration": "60",
    "time.adaptive_home_schedule_brightening_starts": "06:00:00",
    "number.adaptive_home_schedule_brightening_duration": "60",
    "number.adaptive_home_schedule_night_brightness": "20",
    "number.adaptive_home_schedule_day_brightness": "100",
    "select.adaptive_home_schedule_curve": "linear",
}


def for_light(calls, eid):
    return [c for c in calls if c.data.get("entity_id") == eid and c.service == "turn_on"]


async def setup(hass, freezer, when):
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.latitude, hass.config.longitude = 52.52, 13.40
    freezer.move_to(when)
    mock_restore_cache(hass, [State(k, v) for k, v in RESTORED.items()])
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=DOMAIN, data=ENTRY_DATA, options={"transition": 10}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.async_start()
    await hass.async_block_till_done()
    return entry


async def test_setup_entities_and_initial_apply(hass, lights, freezer):
    entry = await setup(hass, freezer, "2026-12-17 18:00:00+01:00")
    from homeassistant.helpers import device_registry as dr
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    names = sorted(d.name for d in devices)
    assert names == [
        "Adaptive Home", "Adaptive Home Calibration", "Adaptive Home Schedule",
        "Adaptive Home Wake-up", "Dim only calibration", "Ikea 1 calibration",
        "Ikea 2 calibration", "Lifx calibration",
    ], names
    for day in ("monday", "sunday"):
        assert hass.states.get(f"switch.adaptive_home_wake_up_{day}").state == "on"
        assert hass.states.get(f"time.adaptive_home_wake_up_{day}_alarm") is not None
    for eid in (
        "switch.adaptive_home_adaptive_lighting",
        "switch.adaptive_home_adapt_brightness",
        "switch.adaptive_home_adapt_color",
        "switch.adaptive_home_sleep_mode",
        "switch.adaptive_home_wake_up_light",
        "switch.adaptive_home_calibration_active",
        "number.adaptive_home_schedule_night_brightness",
        "number.ikea_1_calibration_color_offset",
        "time.adaptive_home_schedule_dimming_starts",
        "select.adaptive_home_schedule_curve",
        "sensor.adaptive_home_target_brightness",
        "datetime.adaptive_home_wake_up_iphone_alarm",
        "button.adaptive_home_wake_up_run_2_minute_test",
    ):
        assert hass.states.get(eid) is not None, eid
    # 18:00 in December: sun is down, but brightness is still 100% by schedule
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 100
    assert hass.states.get("sensor.adaptive_home_target_color_temperature").state == "2200"
    ikea = for_light(lights, "light.ikea_1")[-1].data
    assert ikea["brightness"] == round(80 * 255 / 100)  # scaled by 80 %
    assert ikea["color_temp_kelvin"] == 2300  # 2200 + 100 group offset
    lifx = for_light(lights, "light.lifx")[-1].data
    assert lifx["brightness"] == 255 and lifx["color_temp_kelvin"] == 2200
    dim = for_light(lights, "light.dim_only")[-1].data
    assert "color_temp_kelvin" not in dim
    # ikea_2 is off: never touched
    assert for_light(lights, "light.ikea_2") == []


async def test_dimming_and_turn_on_and_member_offset(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 21:30:00+01:00")
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 60
    lights.clear()
    # ikea_2 turned on by a person: adapted right away, its own offset wins
    hass.states.async_set("light.ikea_2", "on", CT, context=Context())
    await hass.async_block_till_done()
    data = for_light(lights, "light.ikea_2")[-1].data
    assert data["color_temp_kelvin"] == 2200  # 2200 - 100, clamped to bulb min 2200
    assert data["brightness"] == round(60 * 255 / 100)
    assert data["transition"] == 1


async def test_manual_control_and_reset(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.lifx", "brightness": 30}, blocking=True
    )
    lights.clear()
    freezer.tick(dt.timedelta(minutes=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    # brightness left alone, colour still adapted
    sent = for_light(lights, "light.lifx")
    assert sent and all("brightness" not in c.data for c in sent)
    attrs = hass.states.get("switch.adaptive_home_adaptive_lighting").attributes
    assert attrs["manual_control"] == {"light.lifx": ["brightness"]}
    # turning the light off clears manual control
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.lifx"}, blocking=True)
    await hass.async_block_till_done()
    attrs = hass.states.get("switch.adaptive_home_adaptive_lighting").attributes
    assert attrs["manual_control"] == {}


async def test_master_switches(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.adaptive_home_sleep_mode"}, blocking=True)
    await hass.async_block_till_done()
    data = for_light(lights, "light.lifx")[-1].data
    assert data["brightness"] == 3 and data["color_temp_kelvin"] == 2000
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.adaptive_home_sleep_mode"}, blocking=True)
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.adaptive_home_adapt_brightness"}, blocking=True)
    await hass.async_block_till_done()
    lights.clear()
    await hass.services.async_call(DOMAIN, "apply", {}, blocking=True)
    data = for_light(lights, "light.lifx")[-1].data
    assert "brightness" not in data and "color_temp_kelvin" in data
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.adaptive_home_adaptive_lighting"}, blocking=True)
    lights.clear()
    await hass.services.async_call(DOMAIN, "apply", {}, blocking=True)
    assert lights == []


async def test_calibration_mode(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.adaptive_home_calibration_active"}, blocking=True)
    await hass.async_block_till_done()
    assert for_light(lights, "light.ikea_1")[-1].data["color_temp_kelvin"] == 2800
    lights.clear()
    await hass.services.async_call(
        "number", "set_value",
        {"entity_id": "number.ikea_1_calibration_color_offset", "value": 300},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert for_light(lights, "light.ikea_1")[-1].data["color_temp_kelvin"] == 3000
    assert for_light(lights, "light.lifx") == []  # only the changed light


async def test_wake_up_fixed_time(hass, lights, freezer):
    for e in ("light.lifx", "light.ikea_1", "light.dim_only"):
        hass.states.async_set(e, "off", hass.states.get(e).attributes)
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00")  # Thursday
    await hass.services.async_call("number", "set_value", {"entity_id": "number.adaptive_home_wake_up_duration", "value": 30}, blocking=True)
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.adaptive_home_wake_up_light"}, blocking=True)
    await hass.async_block_till_done()
    nxt = hass.states.get("sensor.adaptive_home_wake_up_next_alarm").state
    assert dt_util.parse_datetime(nxt) == dt_util.parse_datetime("2026-12-17T07:00:00+01:00")
    freezer.move_to("2026-12-17 06:30:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("light.lifx").state == "on"
    assert hass.states.get("light.dim_only").state == "off"  # wake_up: false
    first = for_light(lights, "light.lifx")[-1].data
    assert first["brightness"] <= 3 and first["color_temp_kelvin"] <= 2010
    for _ in range(130):
        freezer.tick(dt.timedelta(seconds=15))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    last = for_light(lights, "light.lifx")[-1].data
    assert last["brightness"] == 255 or last.get("color_temp_kelvin") == 2200
    assert hass.states.get("sensor.adaptive_home_wake_up_next_alarm").attributes["running"] is False
    nxt = hass.states.get("sensor.adaptive_home_wake_up_next_alarm").state
    assert dt_util.parse_datetime(nxt) == dt_util.parse_datetime("2026-12-18T07:00:00+01:00")


async def test_iphone_alarm_wins(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 22:00:00+01:00")
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.adaptive_home_wake_up_light"}, blocking=True)
    await hass.services.async_call(DOMAIN, "set_iphone_alarm", {"alarm": "2026-12-18T05:45:00+01:00"}, blocking=True)
    await hass.async_block_till_done()
    st = hass.states.get("sensor.adaptive_home_wake_up_next_alarm")
    assert dt_util.parse_datetime(st.state) == dt_util.parse_datetime("2026-12-18T05:45:00+01:00")
    assert st.attributes["source"] == "iphone"
    # Shortcut says: no alarm -> fixed weekday time
    await hass.services.async_call(DOMAIN, "set_iphone_alarm", {"alarm": ""}, blocking=True)
    await hass.async_block_till_done()
    st = hass.states.get("sensor.adaptive_home_wake_up_next_alarm")
    assert dt_util.parse_datetime(st.state) == dt_util.parse_datetime("2026-12-18T07:00:00+01:00")
    # time-only form
    await hass.services.async_call(DOMAIN, "set_iphone_alarm", {"alarm": "6:15 AM"}, blocking=True)
    await hass.async_block_till_done()
    st = hass.states.get("sensor.adaptive_home_wake_up_next_alarm")
    assert dt_util.parse_datetime(st.state) == dt_util.parse_datetime("2026-12-18T06:15:00+01:00")


async def test_manual_change_during_wake_stops_that_light(hass, lights, freezer):
    for e in ("light.lifx", "light.ikea_1", "light.dim_only"):
        hass.states.async_set(e, "off", hass.states.get(e).attributes)
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00")
    await hass.services.async_call(DOMAIN, "start_wake_up", {"duration": 10}, blocking=True)
    assert hass.states.get("light.dim_only").state == "off"
    await hass.async_block_till_done()
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx", "brightness": 200}, blocking=True)
    await hass.async_block_till_done()
    lights.clear()
    for _ in range(60):
        freezer.tick(dt.timedelta(seconds=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    # LIFX was changed by hand: the wake-up leaves its brightness alone
    assert all("brightness" not in c.data for c in for_light(lights, "light.lifx"))
    sent = for_light(lights, "light.ikea_1")
    assert sent
    assert all("transition" not in c.data for c in sent)  # no fades during wake-up


async def test_options_change_lights(hass, lights, freezer):
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    assert hass.states.get("number.lifx_calibration_color_offset")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] == "form"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "lights": ["light.bright_group", "light.lifx"],
            "lights_without_brightness": ["light.lifx"],
            "transition": 5,
        },
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    # removed light lost its calibration entities, the rest survived the reload
    assert hass.states.get("number.dim_only_calibration_color_offset") is None
    assert hass.states.get("number.lifx_calibration_color_offset")
    lights.clear()
    await hass.services.async_call(DOMAIN, "apply", {}, blocking=True)
    data = for_light(lights, "light.lifx")[-1].data
    assert "brightness" not in data and data["transition"] == 5
    assert for_light(lights, "light.dim_only") == []


async def test_unload(hass, lights, freezer):
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert DOMAIN not in hass.data


async def test_per_day_alarms(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 22:00:00+01:00")  # Thursday night
    await hass.services.async_call("switch", "turn_on", {"entity_id": "switch.adaptive_home_wake_up_light"}, blocking=True)
    await hass.services.async_call("time", "set_value", {"entity_id": "time.adaptive_home_wake_up_friday_alarm", "time": "08:30:00"}, blocking=True)
    await hass.async_block_till_done()
    nxt = hass.states.get("sensor.adaptive_home_wake_up_next_alarm").state
    assert dt_util.parse_datetime(nxt) == dt_util.parse_datetime("2026-12-18T08:30:00+01:00")
    # Friday off -> Saturday 09:00
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.adaptive_home_wake_up_friday"}, blocking=True)
    await hass.async_block_till_done()
    nxt = hass.states.get("sensor.adaptive_home_wake_up_next_alarm").state
    assert dt_util.parse_datetime(nxt) == dt_util.parse_datetime("2026-12-19T09:00:00+01:00")


async def test_morning_follows_sunrise(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 07:00:00+01:00")
    # clock: 06:00 + 60 min ramp -> 07:00 is full
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 100
    await hass.services.async_call("select", "select_option", {"entity_id": "select.adaptive_home_schedule_brightening_follows", "option": "sun"}, blocking=True)
    await hass.async_block_till_done()
    # Berlin sunrise in December is ~08:15: still night brightness at 07:00
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 20
    attrs = hass.states.get("switch.adaptive_home_adaptive_lighting").attributes
    assert attrs["brightening_starts"].startswith("08:")
    await hass.services.async_call("number", "set_value", {"entity_id": "number.adaptive_home_schedule_sunrise_offset", "value": -120}, blocking=True)
    await hass.async_block_till_done()
    attrs = hass.states.get("switch.adaptive_home_adaptive_lighting").attributes
    assert attrs["brightening_starts"].startswith("06:")


async def test_dashboard_references_real_entities(hass, lights, freezer):
    from custom_components.adaptive_home.panel import build_dashboard

    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    board = build_dashboard(hass, hass.data[DOMAIN])
    found = []

    def walk(node):
        if isinstance(node, dict):
            if "entity" in node:
                found.append(node["entity"])
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(board)
    assert len(found) > 50
    for e in found:
        assert hass.states.get(e) is not None, e
    assert "number.ikea_2_calibration_color_offset" in found
    assert "time.adaptive_home_wake_up_sunday_alarm" in found


async def test_wake_up_never_dims_a_light_that_is_on(hass, lights, freezer):
    hass.states.async_set("light.ikea_1", "off", hass.states.get("light.ikea_1").attributes)
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00")
    hass.states.async_set("light.lifx", "on", {**hass.states.get("light.lifx").attributes, "brightness": 128})
    lights.clear()
    await hass.services.async_call(DOMAIN, "start_wake_up", {"duration": 10}, blocking=True)
    await hass.async_block_till_done()
    assert for_light(lights, "light.lifx") == []  # 50 % is brighter than the start
    assert for_light(lights, "light.ikea_1")
    for _ in range(300):
        freezer.tick(dt.timedelta(seconds=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    sent = [c for c in for_light(lights, "light.lifx") if "transition" not in c.data]
    assert sent and min(c.data["brightness"] for c in sent) > 128


async def test_test_button_switches_lights_off_first(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    assert hass.states.get("light.lifx").state == "on"
    lights.clear()
    await hass.services.async_call("button", "press", {"entity_id": "button.adaptive_home_wake_up_run_2_minute_test"}, blocking=True)
    await hass.async_block_till_done()
    assert any(c.service == "turn_off" for c in lights)
    first = for_light(lights, "light.lifx")[0].data
    assert first["brightness"] <= 3 and first["color_temp_kelvin"] == 2000
