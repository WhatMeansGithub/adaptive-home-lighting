# Adaptive Home Lighting

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![Validate](https://github.com/WhatMeansGithub/adaptive-home-lighting/actions/workflows/validate.yml/badge.svg)](https://github.com/WhatMeansGithub/adaptive-home-lighting/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/WhatMeansGithub/adaptive-home-lighting)](https://github.com/WhatMeansGithub/adaptive-home-lighting/releases)

A Home Assistant custom integration that replaces Adaptive Lighting for your lights:

- **Brightness by the clock or the sun, you pick per half of the day.** Full brightness all
  day, then from a time you choose (e.g. 21:00) or from sunset, it dims over a duration
  you choose along a curve you choose. In the morning it brightens again, from a fixed
  time or from sunrise.
- **Color temperature still follows the sun**, using the same curve as Adaptive Lighting's
  default mode (ported from it, Apache-2.0).
- **Per-bulb calibration** (color offset in Kelvin, brightness in %), adjusted live while
  all lights show the same reference color.
- **One master switch per function** for all lights: Adaptive lighting, Adapt brightness,
  Adapt color, Sleep mode, Wake-up light. Only these 5 switches go to HomeKit.
- **Color as color temperature or RGB, per bulb.** Bulbs render the same warmth
  differently; pick the ones that look better with RGB.
- **Sunrise/sunset adjustments** with *earliest sunset* / *latest sunrise*, for color,
  brightness or both: winter evenings stay cool without retuning each season.
- **Takeover that works on the first try.** Change one bulb (even through its group) or
  start a scene, and only those bulbs stop adapting until you switch them off.
- **Wake-up alarms like automations:** add as many as you like, each with its own days,
  time, lights, sunrise ramp, an optional "only when someone is home" condition and an
  optional auto-off (e.g. lights off at 8:45 on workdays). Can follow your iPhone alarm
  (via an iOS Shortcut).

## 1. Install

### With HACS (recommended)

1. In Home Assistant open **HACS**, then the **⋮** menu top right → **Custom repositories**.
2. Repository: `https://github.com/WhatMeansGithub/adaptive-home-lighting`, Type:
   **Integration** → **Add**.
3. Search HACS for **Adaptive Home Lighting** → **Download**, then restart Home Assistant.
   New versions show up as updates in HACS (and under Settings → Updates).

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=WhatMeansGithub&repository=adaptive-home-lighting&category=integration)

### Manually

Download `adaptive_home.zip` from the [latest release](https://github.com/WhatMeansGithub/adaptive-home-lighting/releases/latest)
and unpack it into `/config/custom_components/adaptive_home/`, so you have
`/config/custom_components/adaptive_home/__init__.py`. Restart Home Assistant.

### Set it up

1. **Settings → Devices & services → Add integration → "Adaptive Home Lighting".**
2. Pick the lights to adapt (bulbs or light groups; groups are split into their bulbs).
3. **Take these lights out of Adaptive Lighting** (or delete its entries), otherwise both
   integrations fight over the lights.

No YAML is needed.

## 2. Where everything is

Open **Adaptive Home** in the sidebar. It is a full-page settings screen with tabs:

- **Overview**: the master switches, *Resume adaptive lighting*, what the lights are aiming
  for right now, and the next wake-up.
- **Wake-up alarms**: all alarms with days, time, next ring, lights, presence and auto-off;
  buttons to add, edit, test (2 min), switch on/off and delete.
- **Brightness**, **Sunrise & sunset**, **Color & sleep**, **Calibrate bulbs**, **Takeover**,
  **Lights**, **Advanced**: every setting, with a short description under each field.

The same settings are also under Settings → Devices & services → Adaptive Home Lighting →
**Configure**, and alarms under **Add wake-up alarm** there. The page needs an admin user.

Entities:

| device | entities |
|---|---|
| **Adaptive Home** | the 5 master switches (for HomeKit), *Resume adaptive lighting*, *Manually controlled lights*, *Next wake-up*, iPhone alarm, target brightness and color |
| **Wake-up <name>** (one per alarm) | on/off switch, next ring, *Test (2 min)* |

## 3. What each setting does

**Master switches**
- *Adaptive lighting*: everything on/off. Turning it on also takes back lights you changed by hand.
- *Adapt brightness* / *Adapt color*: switch one part off and keep the other.
- *Sleep mode*: all lights go to the sleep brightness and color.
- *Wake-up light*: all wake-up alarms on or off.
- *Resume adaptive lighting* (button): lights you changed by hand follow the schedule again.

**Brightness schedule.** Each day has two ramps: *morning* (night → day brightness) and
*evening* (day → night brightness). Each starts at a **fixed time** or at **sunrise /
sunset**, and
takes the set duration (0–240 min). Sunrise/sunset can be shifted under *Sunrise and sunset
adjustments*. *Curve* shapes the ramps: *slow start* stays bright
longer in the evening.

**Color temperature** follows the sun: *warmest* from sunset to sunrise, *coolest* at midday.

**Calibrate bulbs.** Opening this page sends every light to the reference color and
brightness. Change each bulb's color offset (+ = cooler, − = warmer) and brightness
(below 100 % = dimmer) and press Submit to see it; try another reference color too. Tick
*Done* and submit to save. Closing the dialog undoes the changes.

**Lights.** Which lights take part; lights that keep their own brightness or color;
*Lights that use RGB for color* (they get the warmth as an RGB color instead of a color
temperature, which can look closer to other bulbs and go warmer than the bulb's white
range; bulbs without white LEDs always use RGB); lights that flash when fading.

**Sunrise and sunset adjustments.** Shift the sun the lights follow: *sunrise/sunset
offset* (minutes), *latest sunrise* and *earliest sunset* (optional). With earliest sunset
19:00 the lights stay cool until 19:00 in winter instead of turning warm at 16:00; in summer
the real, later sunset is used, so nothing needs retuning between seasons. Tick *Use for
color temperature*, *Use for brightness* (for ramps that follow sunrise/sunset), or both.

**Manual changes and takeover** (ideas taken from Adaptive Lighting, implemented anew):
- *Take over when I change a light*: when you change a light yourself (app, HomeKit,
  switch, scene), only that bulb stops adapting, even when you changed it through a group.
  Off: the next update puts it back.
- *What stops adapting*: only what you changed (brightness or color), or both.
- Scenes always take over both, **on the first try**: the scene's lights are marked before
  the scene's own commands run, and an update that is already on its way re-checks right
  before sending, so it can't undo the scene. For scenes HA can't look into (Hue,
  Zigbee2MQTT), lights that change within 8 s of the scene are taken over.
- *When a light is switched on with its own brightness or color*: leave it (default) or adapt anyway.
- *Also notice changes made outside Home Assistant* (LIFX/IKEA app, unlinked remotes). Off by default.
- *Resume automatically after* N minutes (0 = only when switched off), *Resume all lights
  when sleep mode changes*, *Only adapt when a light is switched on*.

**Wake-up alarms.** The ramp **ends** at the alarm time.
- *Name*, *Alarm time*, *Days*, *Lights* (all lights preselected).
- *Follow iPhone alarm*: if the iPhone alarm (from the iOS Shortcut, within 24 h) is set,
  this alarm uses it instead of its own time. With this on, days are optional.
- *Only when someone is home*: like an automation condition. Pick people, device trackers,
  zones, binary sensors or input booleans. A person/tracker counts when it's in the chosen
  zone (default Home), a zone counts when anyone is in it, a sensor/boolean when it's on.
  Empty = always ring.
- *Turn the lights off again*: *never* (default), *after some minutes* (counted from the
  alarm time) or *at a fixed time*. *Keep lights on that I changed* leaves lights you
  changed by hand or with a scene after the wake-up alone. Works on top of your own
  "lights off when I leave" automation. The test button never turns lights off.
- *Sunrise ramp*: duration, start/end brightness and color.
- The ramp uses no fades: it checks every 2 s and sends a light a new value only when it
  changed. Many Zigbee bulbs (Lidl/Tuya especially) restart a fade from dark when a new
  command arrives, which caused flashing. A light that is already on joins only once the
  ramp is brighter than it, and a light you change during the ramp is left alone.

## 4. HomeKit Bridge (YAML)

Expose only the five master switches. Merge into your existing `homekit:` entry:

```yaml
homekit:
  - name: HASS Bridge   # keep your existing name/port so pairing isn't lost
    filter:
      include_entities:
        - switch.adaptive_home_adaptive_lighting
        - switch.adaptive_home_adapt_brightness
        - switch.adaptive_home_adapt_color
        - switch.adaptive_home_sleep_mode
        - switch.adaptive_home_wake_up_light
      # plus your lights etc., as before
      exclude_entity_globs:
        - switch.adaptive_lighting_*   # the old per-group switches
```

## 5. iPhone alarm → wake-up

The iOS Companion app has no "next alarm" sensor, so an iOS Shortcut pushes it:

1. Shortcuts app → Automation → New → e.g. *Time of day 22:00, daily* (or *When Sleep Focus turns on*), run immediately.
2. Actions: *Find Alarms* where *Is Enabled* is true, sort by *Time* → get the alarm for
   tomorrow (see the community thread below for a tested version), then *Format Date* as ISO 8601.
3. Last action: Home Assistant → *Perform action* `adaptive_home.set_iphone_alarm` with
   `alarm: <formatted date>`. Send an empty value when there is no alarm, and the alarms'
   own times are used instead.

`alarm` accepts an ISO date-time, "18 Dec 2026 at 06:45", or just "06:45" (next occurrence).
You can also set `datetime.adaptive_home_iphone_alarm` directly, or pick any timestamp
sensor / `input_datetime` as *Alarm sensor* under Configure → Advanced.

Community Shortcut examples:
https://community.home-assistant.io/t/sync-next-ios16-alarm-clock-in-ha-with-shortcuts-and-companion-app/494726

## Services

- `adaptive_home.apply`: send the current values now.
- `adaptive_home.reset_manual_control`: resume adaptive lighting (all or some lights).
- `adaptive_home.set_manual_control`: mark lights as changed by hand, or hand them back.
- `adaptive_home.start_wake_up` (`alarm` name, `duration` minutes), `adaptive_home.stop_wake_up`.
- `adaptive_home.set_iphone_alarm`.

## Troubleshooting

Add to `configuration.yaml`:
```yaml
logger:
  logs:
    custom_components.adaptive_home: debug
```

## Upgrading to 0.4

The schedule, calibration and per-day wake-up entities are gone: settings now live under
**Configure**, and alarms under **Add wake-up alarm**. Schedule and calibration values go
back to their defaults once, and you add your alarms again. The five master switches keep
their entity ids, so HomeKit is not affected. The iPhone alarm entity is now
`datetime.adaptive_home_iphone_alarm`. The old entities and devices are removed
automatically.

## Contributing

Issues and pull requests are welcome. Run the tests with:

```sh
pip install -r requirements_test.txt
pytest
```

To release a new version, bump `version` in `custom_components/adaptive_home/manifest.json`
and push to `main`, with a `## <version>` section in `CHANGELOG.md`. Once the checks pass, the release workflow creates the tag `v` + that
version (e.g. `v0.4.0`) and the GitHub release with `adaptive_home.zip`, and HACS offers it
as an update, with that CHANGELOG section as its release notes.

## License and credits

Apache License 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE).

The sun-based colour temperature curve is ported from
[Adaptive Lighting](https://github.com/basnijholt/adaptive-lighting) by Bas Nijholt and
contributors (Apache-2.0). This project is not affiliated with or endorsed by Adaptive Lighting.
