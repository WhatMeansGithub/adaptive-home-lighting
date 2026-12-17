# Changelog

## 0.5.0

- **Sunrise and sunset adjustments** (new page under Configure): sunrise and sunset
  offsets, plus *latest sunrise* and *earliest sunset*. Example: earliest sunset 19:00 keeps
  the lights cool until 19:00 in winter instead of turning warm at 16:00, while in summer
  the real, later sunset is used. No retuning between seasons.
- Two check boxes decide what the adjustments apply to: *color temperature*, *brightness*
  (for ramps that follow sunrise/sunset), or both.
- The sunrise/sunset offsets moved from the brightness schedule page to this new page.
  Your offsets are kept and now apply to both color and brightness by default.
- Releases now list their changes in Home Assistant's update dialog.

## 0.4.0

- **Settings moved into Configure**: full-width pages with a short description for each
  field (brightness schedule, color and sleep, calibrate bulbs, manual changes, lights,
  advanced). The old setting entities are removed.
- **Wake-up alarms work like automations**: *Add wake-up alarm* with name, days, time,
  lights and its own sunrise ramp. Add as many as you like.
- Wake-up alarms can **only ring when someone is home** (person, device tracker, zone,
  binary sensor or input boolean).
- Wake-up alarms can **turn the lights off again** after some minutes or at a fixed time,
  leaving lights you changed by hand on.
- **Takeover per bulb**: changing one bulb (even through its group) only stops that bulb.
  Scenes are taken over on the first try. Options for pausing only what changed or
  everything, noticing changes made outside HA, and resuming automatically.
- **RGB or color temperature per bulb** (Configure → Lights).
- Calibration is done live from Configure → Calibrate bulbs.
- "Resume all lights" is now **Resume adaptive lighting**.
- Upgrading: schedule and calibration go back to defaults once, and alarms need to be
  added again. The HomeKit master switches keep their entity ids.

## 0.3.0

- Per-bulb calibration, per-day wake-up times, brightness that follows a fixed time or
  sunrise/sunset, a sidebar dashboard, and a wake-up ramp without flashing.
