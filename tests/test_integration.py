import datetime as dt

import pytest
from homeassistant.core import Context, HomeAssistant, ServiceCall, State
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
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


from homeassistant.config_entries import ConfigSubentryDataWithId

ENTRY_DATA = {
    "lights": ["light.bright_group", "light.ikea_2", "light.lifx", "light.dim_only"],
}
WAKE_LIGHTS = ["light.bright_group", "light.ikea_2", "light.lifx"]

OPTIONS = {
    "transition": 10,
    "dim_start": "21:00:00",
    "dim_duration": 60,
    "brighten_start": "06:00:00",
    "brighten_duration": 60,
    "min_brightness": 20,
    "max_brightness": 100,
    "curve": "linear",
    "calibration": {
        "light.ikea_1": {"offset": 100, "scale": 80},
        "light.ikea_2": {"offset": -100, "scale": 100},
    },
}


def alarm(sub_id, title, days, time="07:00:00", **extra):
    return ConfigSubentryDataWithId(
        subentry_id=sub_id,
        subentry_type="wake_up_alarm",
        title=title,
        unique_id=None,
        data={
            "days": days,
            "time": time,
            "lights": WAKE_LIGHTS,
            "follow_iphone": True,
            "duration": 30,
            **extra,
        },
    )


WORKDAYS = ["monday", "tuesday", "wednesday", "thursday"]
DEFAULT_ALARMS = [
    alarm("work", "Workdays", WORKDAYS, "07:00:00"),
    alarm("fri", "Friday", ["friday"], "08:00:00", follow_iphone=False),
    alarm("weekend", "Weekend", ["saturday", "sunday"], "09:00:00", follow_iphone=False),
]


def for_light(calls, eid):
    return [c for c in calls if c.data.get("entity_id") == eid and c.service == "turn_on"]


async def setup(hass, freezer, when, *, alarms=None, options=None):
    await hass.config.async_set_time_zone("Europe/Berlin")
    hass.config.latitude, hass.config.longitude = 52.52, 13.40
    freezer.move_to(when)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=DOMAIN,
        data=ENTRY_DATA,
        options={**OPTIONS, **(options or {})},
        subentries_data=DEFAULT_ALARMS if alarms is None else alarms,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.async_start()
    await hass.async_block_till_done()
    return entry


async def run_for(hass, freezer, seconds, step=2):
    for _ in range(int(seconds / step)):
        freezer.tick(dt.timedelta(seconds=step))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()


def next_ring(hass, eid="sensor.adaptive_home_next_wake_up"):
    st = hass.states.get(eid)
    return dt_util.parse_datetime(st.state) if st.state not in ("unknown", "unavailable") else None


def manual(hass):
    return hass.states.get("sensor.adaptive_home_manually_controlled_lights").attributes["lights"]


async def tick(hass, freezer, minutes=1):
    freezer.tick(dt.timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def all_off(hass, *eids):
    for e in eids or ("light.lifx", "light.ikea_1", "light.ikea_2", "light.dim_only"):
        hass.states.async_set(e, "off", hass.states.get(e).attributes)


async def test_setup_entities_and_initial_apply(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 18:00:00+01:00")
    for eid in (
        "switch.adaptive_home_adaptive_lighting",
        "switch.adaptive_home_adapt_brightness",
        "switch.adaptive_home_adapt_color",
        "switch.adaptive_home_sleep_mode",
        "switch.adaptive_home_wake_up_light",
        "button.adaptive_home_resume_adaptive_lighting",
        "sensor.adaptive_home_next_wake_up",
        "datetime.adaptive_home_iphone_alarm",
        "switch.wake_up_workdays",
        "sensor.wake_up_friday_next_ring",
        "button.wake_up_weekend_test_2_min",
    ):
        assert hass.states.get(eid) is not None, eid
    # Old per-setting entities are gone
    assert not [e for e in hass.states.async_entity_ids() if e.split(".")[0] in ("number", "select", "time")]
    # 18:00 in December: sun is down, but brightness is still 100 % by schedule
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 100
    assert hass.states.get("sensor.adaptive_home_target_color_temperature").state == "2200"
    ikea = for_light(lights, "light.ikea_1")[-1].data
    assert ikea["brightness"] == round(80 * 255 / 100)  # calibrated: 80 %
    assert ikea["color_temp_kelvin"] == 2300  # 2200 + 100 offset
    lifx = for_light(lights, "light.lifx")[-1].data
    assert lifx["brightness"] == 255 and lifx["color_temp_kelvin"] == 2200
    assert "color_temp_kelvin" not in for_light(lights, "light.dim_only")[-1].data
    assert for_light(lights, "light.ikea_2") == []  # off: never touched


async def test_dimming_and_turn_on(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 21:30:00+01:00")
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 60
    lights.clear()
    hass.states.async_set("light.ikea_2", "on", CT, context=Context())
    await hass.async_block_till_done()
    data = for_light(lights, "light.ikea_2")[-1].data
    assert data["color_temp_kelvin"] == 2200  # 2200 - 100, clamped to the bulb
    assert data["brightness"] == round(60 * 255 / 100)


async def test_takeover_only_the_changed_bulb(hass, lights, freezer):
    """Changing one bulb of a group stops only that bulb, and only what changed."""
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    hass.states.async_set("light.ikea_2", "on", CT)
    await hass.async_block_till_done()
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.ikea_1", "brightness": 30}, blocking=True
    )
    await hass.async_block_till_done()
    assert manual(hass) == {"light.ikea_1": ["brightness"]}
    lights.clear()
    await hass.services.async_call(DOMAIN, "apply", {}, blocking=True)
    sent = for_light(lights, "light.ikea_1")
    assert sent and all("brightness" not in c.data for c in sent)
    assert any("brightness" in c.data for c in for_light(lights, "light.ikea_2"))
    # Turning it off hands it back
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.ikea_1"}, blocking=True)
    await hass.async_block_till_done()
    assert manual(hass) == {}


async def test_takeover_through_group_expands_to_bulbs(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.bright_group", "color_temp_kelvin": 3000}, blocking=True
    )
    await hass.async_block_till_done()
    assert manual(hass) == {"light.ikea_1": ["color"]}  # ikea_2 is off
    assert "light.lifx" not in manual(hass)


async def test_pause_all_and_resume_button(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00", options={"take_over_mode": "pause_all"})
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.lifx", "brightness": 30}, blocking=True
    )
    await hass.async_block_till_done()
    assert manual(hass) == {"light.lifx": ["brightness", "color"]}
    lights.clear()
    await tick(hass, freezer, 2)
    assert for_light(lights, "light.lifx") == []
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.adaptive_home_resume_adaptive_lighting"}, blocking=True
    )
    await hass.async_block_till_done()
    assert manual(hass) == {}
    assert for_light(lights, "light.lifx")


async def test_takeover_off_puts_light_back(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00", options={"take_over_control": False})
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.lifx", "brightness": 30}, blocking=True
    )
    await hass.async_block_till_done()
    assert manual(hass) == {}
    lights.clear()
    await tick(hass, freezer, 2)
    assert for_light(lights, "light.lifx")[-1].data["brightness"] == 255


async def test_set_manual_control_service(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    await hass.services.async_call(
        DOMAIN, "set_manual_control", {"entity_id": "light.bright_group"}, blocking=True
    )
    assert set(manual(hass)) == {"light.ikea_1", "light.ikea_2"}
    await hass.services.async_call(
        DOMAIN, "set_manual_control", {"entity_id": "light.ikea_2", "manual_control": False}, blocking=True
    )
    assert set(manual(hass)) == {"light.ikea_1"}


def register_scene(hass, lights, target):
    """A scene.turn_on that sets light.lifx to 50, like HA's own scenes."""

    async def scene_on(call):
        for eid, attrs in target.items():
            await hass.services.async_call(
                "light", "turn_on", {"entity_id": eid, **attrs}, blocking=True, context=call.context
            )

    hass.services.async_register("scene", "turn_on", scene_on)
    hass.services.async_register("scene", "apply", scene_on)


async def test_scene_takes_over_on_first_try(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    hass.states.async_set("scene.movie", "2026-12-17T10:00:00", {"entity_id": ["light.lifx", "light.ikea_1"]})
    register_scene(hass, lights, {"light.lifx": {"brightness": 50, "color_temp_kelvin": 2500}, "light.ikea_1": {"brightness": 20}})
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.movie"}, blocking=True)
    await hass.async_block_till_done()
    assert set(manual(hass)) == {"light.lifx", "light.ikea_1"}
    assert manual(hass)["light.ikea_1"] == ["brightness", "color"]  # scenes pause both
    lights.clear()
    await tick(hass, freezer, 5)
    assert for_light(lights, "light.lifx") == [] and for_light(lights, "light.ikea_1") == []
    assert hass.states.get("light.lifx").attributes["brightness"] == 50


async def test_scene_wins_against_update_already_on_its_way(hass, lights, freezer):
    """An update computed before the scene must not overwrite it."""
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    controller = hass.data[DOMAIN]
    hass.states.async_set("scene.movie", "x", {"entity_id": ["light.lifx"]})
    register_scene(hass, lights, {"light.lifx": {"brightness": 50}})
    controller._last_sent.clear()  # noqa: SLF001
    # The scene arrives after the update computed its values but before it
    # sends them (the event listener runs synchronously, like here).
    real_payload = controller._light_payload  # noqa: SLF001
    fired = False

    def racing_payload(eid, *args, **kwargs):
        nonlocal fired
        data = real_payload(eid, *args, **kwargs)
        if eid == "light.lifx" and not fired:
            fired = True
            controller._on_scene("turn_on", {"entity_id": "scene.movie"})  # noqa: SLF001
        return data

    controller._light_payload = racing_payload  # noqa: SLF001
    lights.clear()
    await controller.async_apply(force=True)
    await hass.async_block_till_done()
    assert fired
    assert "light.lifx" in manual(hass)
    assert for_light(lights, "light.lifx") == []  # the stale update was dropped
    assert for_light(lights, "light.ikea_1")


async def test_scene_apply_and_opaque_scenes(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    register_scene(hass, lights, {"light.lifx": {"brightness": 40}})
    await hass.services.async_call(
        "scene", "apply", {"entities": {"light.lifx": {"state": "on", "brightness": 40}}}, blocking=True
    )
    await hass.async_block_till_done()
    assert "light.lifx" in manual(hass)
    # A Hue/Z2M scene HA can't look into: lights that change right after it are taken over
    hass.states.async_set("scene.hue_relax", "x", {})
    hass.services.async_register("scene", "turn_on", lambda call: None)
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.hue_relax"}, blocking=True)
    hass.states.async_set("light.ikea_1", "on", {**CT, "brightness": 77}, context=Context())
    await hass.async_block_till_done()
    assert "light.ikea_1" in manual(hass)


async def test_scene_turning_light_on_is_kept(hass, lights, freezer):
    all_off(hass, "light.lifx")
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    hass.states.async_set("scene.night", "x", {"entity_id": ["light.lifx"]})
    register_scene(hass, lights, {"light.lifx": {"brightness": 10}})
    lights.clear()
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.night"}, blocking=True)
    await hass.async_block_till_done()
    sent = for_light(lights, "light.lifx")
    assert len(sent) == 1 and sent[0].data["brightness"] == 10  # only the scene's own command
    assert "light.lifx" in manual(hass)


async def test_outside_changes_detected_when_enabled(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00", options={"detect_non_ha_changes": True})
    await tick(hass, freezer, 1)
    # LIFX app changes the bulb: a state change nobody in HA asked for
    hass.states.async_set(
        "light.lifx", "on", {**hass.states.get("light.lifx").attributes, "brightness": 60}, context=Context()
    )
    await hass.async_block_till_done()
    assert manual(hass) == {"light.lifx": ["brightness"]}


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


async def test_alarms_pick_the_right_day(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 18:00:00+01:00")  # Thursday
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-18T08:00:00+01:00")
    assert hass.states.get("sensor.adaptive_home_next_wake_up").attributes["alarm"] == "Friday"
    assert next_ring(hass, "sensor.wake_up_weekend_next_ring") == dt_util.parse_datetime("2026-12-19T09:00:00+01:00")
    assert next_ring(hass, "sensor.wake_up_workdays_next_ring") == dt_util.parse_datetime("2026-12-21T07:00:00+01:00")
    # Switch Friday's alarm off: next is Saturday
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.wake_up_friday"}, blocking=True)
    await hass.async_block_till_done()
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-19T09:00:00+01:00")
    # Master off: nothing
    await hass.services.async_call("switch", "turn_off", {"entity_id": "switch.adaptive_home_wake_up_light"}, blocking=True)
    await hass.async_block_till_done()
    assert next_ring(hass) is None


async def test_iphone_alarm_wins(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-20 22:00:00+01:00")  # Sunday night
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-21T07:00:00+01:00")
    await hass.services.async_call(DOMAIN, "set_iphone_alarm", {"alarm": "2026-12-21T05:45:00+01:00"}, blocking=True)
    await hass.async_block_till_done()
    st = hass.states.get("sensor.adaptive_home_next_wake_up")
    assert dt_util.parse_datetime(st.state) == dt_util.parse_datetime("2026-12-21T05:45:00+01:00")
    assert st.attributes["source"] == "iphone" and st.attributes["alarm"] == "Workdays"
    await hass.services.async_call(DOMAIN, "set_iphone_alarm", {"alarm": ""}, blocking=True)
    await hass.async_block_till_done()
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-21T07:00:00+01:00")
    await hass.services.async_call(DOMAIN, "set_iphone_alarm", {"alarm": "6:15 AM"}, blocking=True)
    await hass.async_block_till_done()
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-21T06:15:00+01:00")


async def test_wake_up_ramp_runs_without_fades(hass, lights, freezer):
    all_off(hass)
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00")  # Thursday: Workdays 07:00
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-17T07:00:00+01:00")
    freezer.move_to("2026-12-17 06:30:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("light.lifx").state == "on"
    assert hass.states.get("light.dim_only").state == "off"  # not a wake-up light
    first = for_light(lights, "light.lifx")[-1].data
    assert first["brightness"] <= 3 and first["color_temp_kelvin"] <= 2025
    await run_for(hass, freezer, 29 * 60, step=10)
    sent = for_light(lights, "light.ikea_1")
    assert len(sent) > 20 and all("transition" not in c.data for c in sent)
    await run_for(hass, freezer, 2 * 60, step=10)
    assert hass.states.get("light.lifx").attributes["brightness"] == 255
    assert hass.states.get("sensor.adaptive_home_next_wake_up").attributes["running"] is False
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-18T08:00:00+01:00")


async def test_presence_condition_skips_when_away(hass, lights, freezer):
    all_off(hass)
    hass.states.async_set("person.denny", "not_home")
    hass.states.async_set("zone.home", "0", {"friendly_name": "Home"})
    alarms = [alarm("work", "Workdays", WORKDAYS, presence=["person.denny"], presence_zone="zone.home")]
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00", alarms=alarms)
    freezer.move_to("2026-12-17 06:30:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("light.lifx").state == "off"
    assert next_ring(hass) == dt_util.parse_datetime("2026-12-21T07:00:00+01:00")
    # Home again: rings
    hass.states.async_set("person.denny", "home")
    freezer.move_to("2026-12-21 06:30:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("light.lifx").state == "on"


async def test_presence_zone_and_other_zone(hass, lights, freezer):
    hass.states.async_set("person.denny", "Work")
    hass.states.async_set("zone.work", "1", {"friendly_name": "Work"})
    alarms = [alarm("work", "Workdays", WORKDAYS, presence=["person.denny"], presence_zone="zone.work")]
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00", alarms=alarms)
    controller = hass.data[DOMAIN]
    a = controller.alarms["work"]
    assert controller.presence_ok(a)
    hass.states.async_set("person.denny", "home")
    assert not controller.presence_ok(a)
    a.presence = ["zone.work"]
    assert controller.presence_ok(a)  # someone is in the zone
    hass.states.async_set("zone.work", "0", {"friendly_name": "Work"})
    assert not controller.presence_ok(a)


async def ring(hass, freezer, lights):
    """Let the 07:00 Thursday alarm run to its end."""
    freezer.move_to("2026-12-17 06:30:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await run_for(hass, freezer, 31 * 60, step=10)


async def test_auto_off_after_minutes_keeps_changed_lights(hass, lights, freezer):
    all_off(hass)
    alarms = [alarm("work", "Workdays", WORKDAYS, auto_off="after", auto_off_minutes=45)]
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00", alarms=alarms)
    await ring(hass, freezer, lights)
    attrs = hass.states.get("switch.wake_up_workdays").attributes
    assert dt_util.parse_datetime(attrs["lights_off_at"]) == dt_util.parse_datetime("2026-12-17T07:45:00+01:00")
    # Someone changes the LIFX after waking up: it stays on
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx", "brightness": 120}, blocking=True)
    await hass.async_block_till_done()
    freezer.move_to("2026-12-17 07:45:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("light.ikea_1").state == "off"
    assert hass.states.get("light.ikea_2").state == "off"
    assert hass.states.get("light.lifx").state == "on"
    assert hass.states.get("switch.wake_up_workdays").attributes["lights_off_at"] is None


async def test_auto_off_at_time_and_never(hass, lights, freezer):
    all_off(hass)
    alarms = [
        alarm("work", "Workdays", WORKDAYS, auto_off="at", auto_off_time="08:45:00", auto_off_keep_changed=False),
        alarm("weekend", "Weekend", ["saturday", "sunday"], "09:00:00", follow_iphone=False),
    ]
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00", alarms=alarms)
    await ring(hass, freezer, lights)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx", "brightness": 120}, blocking=True)
    freezer.move_to("2026-12-17 08:45:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("light.lifx").state == "off"  # keep changed is off
    assert hass.states.get("light.ikea_1").state == "off"
    # Weekend: never turns off
    freezer.move_to("2026-12-19 08:30:01+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    await run_for(hass, freezer, 31 * 60, step=10)
    assert hass.states.get("light.lifx").state == "on"
    assert hass.data[DOMAIN].auto_off is None
    await tick(hass, freezer, 600)
    assert hass.states.get("light.lifx").state == "on"


async def test_test_button_runs_alarm_without_auto_off(hass, lights, freezer):
    alarms = [alarm("work", "Workdays", WORKDAYS, auto_off="after", auto_off_minutes=5)]
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00", alarms=alarms)
    assert hass.states.get("light.lifx").state == "on"
    lights.clear()
    await hass.services.async_call("button", "press", {"entity_id": "button.wake_up_workdays_test_2_min"}, blocking=True)
    await hass.async_block_till_done()
    assert any(c.service == "turn_off" for c in lights)
    first = for_light(lights, "light.lifx")[0].data
    assert first["brightness"] <= 3 and first["color_temp_kelvin"] == 2000
    await run_for(hass, freezer, 130, step=2)
    assert hass.data[DOMAIN].wake is None and hass.data[DOMAIN].auto_off is None


async def test_wake_up_never_dims_a_light_that_is_on(hass, lights, freezer):
    all_off(hass, "light.ikea_1")
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00")
    hass.states.async_set("light.lifx", "on", {**hass.states.get("light.lifx").attributes, "brightness": 128})
    lights.clear()
    await hass.services.async_call(DOMAIN, "start_wake_up", {"alarm": "Workdays", "duration": 10}, blocking=True)
    await hass.async_block_till_done()
    assert for_light(lights, "light.lifx") == []
    assert for_light(lights, "light.ikea_1")
    await run_for(hass, freezer, 600)
    sent = [c for c in for_light(lights, "light.lifx") if "transition" not in c.data]
    assert sent and min(c.data["brightness"] for c in sent) > 128


async def test_manual_change_during_wake_stops_that_light(hass, lights, freezer):
    all_off(hass)
    await setup(hass, freezer, "2026-12-17 06:00:00+01:00")
    await hass.services.async_call(DOMAIN, "start_wake_up", {"duration": 10}, blocking=True)
    await hass.async_block_till_done()
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx", "brightness": 200}, blocking=True)
    await hass.async_block_till_done()
    lights.clear()
    await run_for(hass, freezer, 120)
    assert all("brightness" not in c.data for c in for_light(lights, "light.lifx"))
    assert for_light(lights, "light.ikea_1")


async def test_morning_follows_sunrise(hass, lights, freezer):
    entry = await setup(hass, freezer, "2026-12-17 07:00:00+01:00")
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 100
    hass.config_entries.async_update_entry(entry, options={**entry.options, "morning_follows": "sun"})
    await hass.async_block_till_done()
    # Berlin sunrise in December is ~08:15: still night brightness at 07:00
    assert float(hass.states.get("sensor.adaptive_home_target_brightness").state) == 20
    attrs = hass.states.get("switch.adaptive_home_adaptive_lighting").attributes
    assert attrs["brightening_starts"].startswith("08:")
    hass.config_entries.async_update_entry(entry, options={**entry.options, "sunrise_offset": -120})
    await hass.async_block_till_done()
    attrs = hass.states.get("switch.adaptive_home_adaptive_lighting").attributes
    assert attrs["brightening_starts"].startswith("06:")


async def test_unload(hass, lights, freezer):
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert DOMAIN not in hass.data


async def test_overview_for_the_page(hass, lights, freezer):
    from custom_components.adaptive_home.panel import overview

    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    ov = overview(hass, hass.data[DOMAIN])
    assert ov["masters"][0] == "switch.adaptive_home_adaptive_lighting" and len(ov["masters"]) == 5
    assert ov["resume"] == "button.adaptive_home_resume_adaptive_lighting"
    assert [a["name"] for a in ov["alarms"]] == ["Friday", "Weekend", "Workdays"]
    work = ov["alarms"][2]
    assert work["switch"] == "switch.wake_up_workdays" and work["test"] == "button.wake_up_workdays_test_2_min"
    assert work["days"] == WORKDAYS and work["time"] == "07:00"
    for a in ov["alarms"]:
        for key in ("switch", "test", "next_ring_sensor"):
            assert hass.states.get(a[key]) is not None


async def test_upgrade_removes_old_entities_keeps_alarms(hass, lights, freezer):
    from homeassistant.helpers import device_registry as dr, entity_registry as er

    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-17 12:00:00+01:00")
    entry = MockConfigEntry(domain=DOMAIN, unique_id=DOMAIN, data=ENTRY_DATA, options=OPTIONS, subentries_data=DEFAULT_ALARMS)
    entry.add_to_hass(hass)
    reg = er.async_get(hass)
    old = reg.async_get_or_create("number", DOMAIN, f"{entry.entry_id}_wake_duration", config_entry=entry)
    old_dev = dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, identifiers={(DOMAIN, f"{entry.entry_id}_wake")}, name="Adaptive Home Wake-up")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.async_start()
    await hass.async_block_till_done()
    assert reg.async_get(old.entity_id) is None
    devices = dr.async_get(hass)
    assert devices.async_get(old_dev.id) is None
    names = sorted(d.name for d in dr.async_entries_for_config_entry(devices, entry.entry_id))
    assert names == ["Adaptive Home", "Wake-up Friday", "Wake-up Weekend", "Wake-up Workdays"], names
    assert hass.states.get("switch.adaptive_home_adaptive_lighting").state == "on"


async def test_rgb_per_bulb(hass, lights, freezer):
    """A bulb set to RGB gets rgb_color (also during wake-up); others keep kelvin."""
    await setup(hass, freezer, "2026-12-17 18:00:00+01:00", options={"lights_using_rgb": ["light.lifx"]})
    lifx = for_light(lights, "light.lifx")[-1].data
    assert "color_temp_kelvin" not in lifx
    r, g, b = lifx["rgb_color"]
    assert r == 255 and g < 200 and b < 120  # warm
    assert "color_temp_kelvin" in for_light(lights, "light.ikea_1")[-1].data
    # A bulb with RGB only uses RGB automatically
    hass.states.async_set("light.rgb_only", "on", {"supported_color_modes": ["hs"]})
    controller = hass.data[DOMAIN]
    assert "rgb_color" in controller._light_payload("light.rgb_only", 50, 2700)  # noqa: SLF001
    # The wake-up ramp too
    all_off(hass)
    lights.clear()
    await hass.services.async_call(DOMAIN, "start_wake_up", {"alarm": "Workdays", "duration": 10}, blocking=True)
    await hass.async_block_till_done()
    first = for_light(lights, "light.lifx")[0].data
    assert "rgb_color" in first and first["brightness"] <= 3
    assert "color_temp_kelvin" in for_light(lights, "light.ikea_1")[0].data


async def test_turn_on_with_and_without_own_values(hass, lights, freezer):
    """'Leave it' only applies to turn-ons that carry a brightness or color."""
    all_off(hass, "light.lifx", "light.ikea_1")
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    lights.clear()
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx", "brightness": 40}, blocking=True)
    await hass.async_block_till_done()
    assert len(for_light(lights, "light.lifx")) == 1  # left as it was set
    assert "light.lifx" in manual(hass)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.ikea_1"}, blocking=True)
    await hass.async_block_till_done()
    assert len(for_light(lights, "light.ikea_1")) == 2  # plain switch-on: adapted
    assert "light.ikea_1" not in manual(hass)


async def test_always_adapts_turn_on_with_values(hass, lights, freezer):
    all_off(hass, "light.lifx")
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00", options={"adapt_on_turn_on": "always"})
    lights.clear()
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx", "brightness": 40}, blocking=True)
    await hass.async_block_till_done()
    assert len(for_light(lights, "light.lifx")) == 2
    assert hass.states.get("light.lifx").attributes["brightness"] == 255


async def test_keep_taken_over_through_off_and_on(hass, lights, freezer):
    hass.states.async_set("scene.movie", "x", {"entity_id": ["light.lifx"]})
    entry = await setup(hass, freezer, "2026-12-17 12:00:00+01:00", options={"keep_manual_when_off": True})
    register_scene(hass, lights, {"light.lifx": {"brightness": 50}})
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.movie"}, blocking=True)
    await hass.async_block_till_done()
    freezer.tick(dt.timedelta(seconds=20))
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.lifx"}, blocking=True)
    lights.clear()
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx"}, blocking=True)
    await hass.async_block_till_done()
    assert "light.lifx" in manual(hass)
    sent = for_light(lights, "light.lifx")
    # our own turn_on, then the scene's brightness put back (never the adapted one)
    assert len(sent) == 2 and [c.data.get("brightness") for c in sent].count(50) == 1
    # Saving settings (reload) doesn't forget it either
    hass.config_entries.async_update_entry(entry, options={**entry.options, "transition": 5})
    await hass.async_block_till_done()
    assert "light.lifx" in manual(hass)
    assert hass.states.get("light.lifx").attributes["brightness"] == 50


async def test_default_resumes_after_off_and_on(hass, lights, freezer):
    hass.states.async_set("scene.movie", "x", {"entity_id": ["light.lifx"]})
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    register_scene(hass, lights, {"light.lifx": {"brightness": 50}})
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.movie"}, blocking=True)
    freezer.tick(dt.timedelta(seconds=20))
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.lifx"}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx"}, blocking=True)
    await hass.async_block_till_done()
    assert manual(hass) == {}
    assert hass.states.get("light.lifx").attributes["brightness"] == 255


async def test_activity_log_explains_takeover(hass, lights, freezer):
    hass.states.async_set("scene.movie", "x", {"entity_id": ["light.lifx"], "friendly_name": "Movie"})
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    register_scene(hass, lights, {"light.lifx": {"brightness": 50}})
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.movie"}, blocking=True)
    freezer.tick(dt.timedelta(seconds=20))
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.lifx"}, blocking=True)
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx"}, blocking=True)
    await hass.async_block_till_done()
    texts = [a["text"] for a in hass.data[DOMAIN].activity if a["entity_id"] == "light.lifx"][::-1]
    assert texts[0].startswith("taken over") and texts[0].endswith("scene Movie")
    assert texts[1] == "adapting again: switched off"
    assert texts[2] == "switched on (plain switch-on): adapted"


async def test_restores_scene_on_bulbs_that_forget_it(hass, lights, freezer):
    """Lidl Livarno-like bulbs come back white on a plain switch-on: put the scene back."""
    hass.states.async_set(
        "light.lifx", "on",
        {"supported_color_modes": ["color_temp", "hs"], "color_mode": "hs", "hs_color": (300.0, 80.0), "brightness": 255},
    )
    hass.states.async_set("scene.galaxy", "x", {"entity_id": ["light.lifx"], "friendly_name": "Galaxy"})
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00", options={"keep_manual_when_off": True})

    async def scene_on(call):
        hass.states.async_set(
            "light.lifx", "on",
            {"supported_color_modes": ["color_temp", "hs"], "color_mode": "hs", "hs_color": (250.0, 90.0), "brightness": 80},
            context=call.context,
        )

    hass.services.async_register("scene", "turn_on", scene_on)
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.galaxy"}, blocking=True)
    freezer.tick(dt.timedelta(seconds=20))
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.lifx"}, blocking=True)
    lights.clear()
    # Switched on from the dashboard; the bulb comes back warm white
    white = {"supported_color_modes": ["color_temp", "hs"], "color_mode": "color_temp", "color_temp_kelvin": 2700, "brightness": 254}
    hass.states.async_set("light.lifx", "on", white, context=Context())
    await hass.async_block_till_done()
    sent = for_light(lights, "light.lifx")
    assert sent and sent[-1].data["brightness"] == 80 and tuple(sent[-1].data["hs_color"]) == (250.0, 90.0)
    assert "color_temp_kelvin" not in sent[-1].data
    freezer.tick(dt.timedelta(seconds=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(for_light(lights, "light.lifx")) == 2  # sent again for slow bulbs
    assert "light.lifx" in manual(hass)
    # Without "stay taken over" nothing is restored: it adapts
    assert hass.data[DOMAIN].remembered == {}


async def test_activity_log_says_who_switched_master(hass, lights, freezer):
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00")
    hass.states.async_set("automation.old_al", "on", {"friendly_name": "Old AL fix"})
    trig = Context()
    hass.states.async_set(
        "automation.old_al", "on", {"friendly_name": "Old AL fix", "last_triggered": "now"}, context=trig
    )
    sw = "switch.adaptive_home_adaptive_lighting"
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": sw}, blocking=True, context=Context(parent_id=trig.id)
    )
    await hass.services.async_call("switch", "turn_on", {"entity_id": sw}, blocking=True, context=Context())
    texts = [a["text"] for a in hass.data[DOMAIN].activity if a["entity_id"] == sw][::-1]
    assert texts[0] == "switched off by automation Old AL fix"
    assert texts[1].startswith("switched on by a device or integration")


async def test_plain_switch_on_sends_scene_color_right_away(hass, lights, freezer):
    hass.states.async_set("scene.movie", "x", {"entity_id": ["light.lifx"]})
    await setup(hass, freezer, "2026-12-17 12:00:00+01:00", options={"keep_manual_when_off": True})
    register_scene(hass, lights, {"light.lifx": {"brightness": 50}})
    await hass.services.async_call("scene", "turn_on", {"entity_id": "scene.movie"}, blocking=True)
    freezer.tick(dt.timedelta(seconds=20))
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.lifx"}, blocking=True)
    await hass.async_block_till_done()
    lights.clear()
    await hass.services.async_call("light", "turn_on", {"entity_id": "light.lifx"}, blocking=True)
    await hass.async_block_till_done()
    sent = for_light(lights, "light.lifx")
    assert any(c.data.get("brightness") == 50 for c in sent)
    assert all(c.data.get("brightness", 50) == 50 for c in sent)  # never adapted
    texts = [a["text"] for a in hass.data[DOMAIN].activity if a["entity_id"] == "light.lifx"]
    assert sum(t.startswith("switched on: put back") for t in texts) == 1
    assert not any("[it reported them already]" in t for t in texts)  # sent with the switch-on
    freezer.tick(dt.timedelta(seconds=3))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(for_light(lights, "light.lifx")) == len(sent) + 1  # the follow-up for slow bulbs


async def test_sleep_mode_can_use_rgb(hass, lights, freezer):
    await setup(
        hass, freezer, "2026-12-17 23:00:00+01:00",
        options={"sleep_use_rgb": True, "sleep_rgb_color": [255, 20, 0]},
    )
    lights.clear()
    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": "switch.adaptive_home_sleep_mode"}, blocking=True
    )
    await hass.async_block_till_done()
    lifx = for_light(lights, "light.lifx")[-1].data
    assert tuple(lifx["rgb_color"]) == (255, 20, 0) and "color_temp_kelvin" not in lifx
    ikea = for_light(lights, "light.ikea_1")[-1].data  # no color: keeps color temperature
    assert "color_temp_kelvin" in ikea and "rgb_color" not in ikea
