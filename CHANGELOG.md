# Changelog

## 0.6.7

- Sleep mode can use an RGB color: tick "Use RGB color" under Color & sleep → Sleep mode and pick a color (red by default). Color bulbs then show that color instead of a color temperature. Bulbs without color keep the sleep color temperature.
- A taken-over light's RGB color is no longer overwritten while it is taken over.

## 0.6.6

- Shorter white flash when a taken-over light is switched back on. When you switch it on from Home Assistant, the dashboard or HomeKit, its scene brightness and color are now sent along with the switch-on, instead of after the bulb reports that it's on. The second send after 2 seconds stays, for bulbs that ignore the first one.

## 0.6.5

- Recent activity now shows who switched Adaptive lighting on or off: you, an automation or script (by name), or a device such as HomeKit. Switching it on still makes every light adapt again, like "Resume adaptive lighting".
- Recent activity also shows when a taken-over light is switched off ("stays taken over, its brightness and color remembered"), so every off and on of a light is visible.

## 0.6.4

- Taken-over lights now come back the way you left them. With "Stay taken over when switched off" on, the integration remembers each taken-over light's brightness and color when it's switched off. When you switch it back on with a plain switch-on (dashboard, HomeKit, a switch), it puts the scene's brightness and color back. This is for bulbs such as Lidl Livarno that forget their color when switched off. It sends this twice, right away and again after 2 seconds, for bulbs that ignore the first command.
- Recent activity shows "put back its scene/manual brightness and color" when this happens.

## 0.6.3

- **Recent activity** on the Overview tab: for every light, when and why it was taken over
  (and by which scene), left alone, or adapted again (switched off, Resume, sleep mode,
  timer). Updates every few seconds, so you can watch what happens after a scene.
- The same messages go to the debug log (`custom_components.adaptive_home: debug`).

## 0.6.2

- Calibration: each bulb has its own box with its name, color offset and brightness.
- Color squares show what the reference color, and each bulb with its offset, should look
  like (approximate; turn off Night Shift, True Tone or blue-light filters to compare).
- Color offset range is now ±2500 K in 50 K steps (brightness 10–200 % in 1 % steps).
- The page shows the installed version at the top right. After updating in HACS, restart
  Home Assistant and reload the browser page.

## 0.6.1

- **Live calibration**: on the *Calibrate bulbs* tab the bulbs change while you drag, no
  Apply needed. Only the bulb you're adjusting gets a command, without a fade. Press
  *Save calibration* to keep the values; leaving the tab undoes them.
- Every calibration value is a slider with a number box beside it, one row per value,
  kept to a readable width (and stacked on phones).
- Settings forms on the page are no wider than needed on large screens.

## 0.6.0

- **Full-page settings**: *Adaptive Home* in the sidebar is now a settings page like the
  automation editor, with tabs for the overview, wake-up alarms and every settings page
  (brightness, sunrise & sunset, color & sleep, calibrate bulbs, takeover, lights,
  advanced). The small Configure dialogs still work too.
- **Wake-up alarms in one place**: a list showing days, time, next ring, lights, presence
  and auto-off, with buttons to add, edit, test, switch on/off and delete.
- **Fix: lights taken over by a scene were adapted again after saving any setting.** Saving
  reloads the integration, which forgot which lights were taken over. Now it remembers.
- New option **Stay taken over when switched off**: a light you or a scene changed keeps
  those values even after switching it off and on, until you press *Resume adaptive
  lighting*. (By default a plain switch-on adapts the light again.)
- Clearer descriptions for *When a light is switched on with its own brightness or
  color*, the next-alarm sensor and *Follow iPhone alarm*, with a link to the iPhone setup.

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
