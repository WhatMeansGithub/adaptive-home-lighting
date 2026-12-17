"""Pure math for Adaptive Home Lighting (no Home Assistant imports).

The sun-position colour curve is ported from the Adaptive Lighting
integration by Bas Nijholt (Apache License 2.0,
https://github.com/basnijholt/adaptive-lighting), so colour temperature
behaves exactly like the "default" colour mode there. The ported code
was modified for this integration.
"""

from __future__ import annotations

import bisect
import datetime as dt
import math
from collections.abc import Callable, Iterable

SUNRISE = "sunrise"
SUNSET = "sunset"
NOON = "noon"
MIDNIGHT = "midnight"

# ---------------------------------------------------------------------------
# Curves: map progress p in [0, 1] to eased progress in [0, 1]
# ---------------------------------------------------------------------------
CURVE_FUNCS: dict[str, Callable[[float], float]] = {
    "linear": lambda p: p,
    # Cosine ease-in-out: gentle at both ends.
    "smooth": lambda p: (1 - math.cos(math.pi * p)) / 2,
    # Changes slowly at first, faster at the end. For dimming this keeps the
    # room bright for longer.
    "slow_start": lambda p: p * p,
    # Changes quickly at first, then settles.
    "fast_start": lambda p: 1 - (1 - p) * (1 - p),
    # Like slow_start but more extreme: most of the change happens at the end.
    "late": lambda p: p * p * p,
}


def clamp(value: float, low: float, high: float) -> float:
    """Clamp value into [low, high]."""
    return max(low, min(high, value))


def ease(curve: str, progress: float) -> float:
    """Apply a named curve to a progress value."""
    func = CURVE_FUNCS.get(curve, CURVE_FUNCS["linear"])
    return clamp(func(clamp(progress, 0.0, 1.0)), 0.0, 1.0)


def lerp(start: float, end: float, fraction: float) -> float:
    """Linear interpolation."""
    return start + (end - start) * fraction


# ---------------------------------------------------------------------------
# Time-based brightness schedule
# ---------------------------------------------------------------------------
def _last_occurrence(now: dt.datetime, at: dt.time) -> dt.datetime:
    """Most recent local datetime <= now whose wall-clock time is `at`."""
    candidate = now.replace(
        hour=at.hour, minute=at.minute, second=at.second, microsecond=0
    )
    if candidate > now:
        candidate -= dt.timedelta(days=1)
    return candidate


def scheduled_brightness(
    now: dt.datetime,
    *,
    brighten_start: dt.time,
    brighten_minutes: float,
    dim_start: dt.time,
    dim_minutes: float,
    min_brightness: float,
    max_brightness: float,
    curve: str,
) -> float:
    """Brightness (%) for a schedule of two ramps per day.

    - From `brighten_start`, ramp from min to max over `brighten_minutes`.
    - Stay at max until `dim_start`.
    - From `dim_start`, ramp from max to min over `dim_minutes`.
    - Stay at min until the next `brighten_start`.

    Ramps may cross midnight. `now` must be timezone-aware local time.
    """
    last_up = _last_occurrence(now, brighten_start)
    last_down = _last_occurrence(now, dim_start)
    if last_up >= last_down:
        start, minutes, frm, to = last_up, brighten_minutes, min_brightness, max_brightness
    else:
        start, minutes, frm, to = last_down, dim_minutes, max_brightness, min_brightness
    elapsed = (now - start).total_seconds()
    if minutes <= 0:
        return to
    return lerp(frm, to, ease(curve, elapsed / (minutes * 60)))


# ---------------------------------------------------------------------------
# Sun-based colour temperature (Adaptive Lighting "default" mode)
# ---------------------------------------------------------------------------
def sun_position(now_ts: float, events: Iterable[tuple[str, float]]) -> float:
    """Sun position in [-1, 1] from a list of (event, timestamp).

    `events` must contain sunrise/noon/sunset/midnight for at least
    yesterday, today and tomorrow. 1 = solar noon, 0 = sunrise/sunset,
    -1 = solar midnight, quadratic in between (as Adaptive Lighting does).
    """
    ordered = sorted(events, key=lambda e: e[1])
    stamps = [ts for _, ts in ordered]
    i = bisect.bisect(stamps, now_ts)
    if i == 0 or i >= len(ordered):
        msg = "now is outside the provided sun events"
        raise ValueError(msg)
    (_, prev_ts), (next_event, next_ts) = ordered[i - 1], ordered[i]
    # h = time of the extremum (noon/midnight), x = time of the horizon event
    if next_event in (SUNSET, SUNRISE):
        h, x = prev_ts, next_ts
    else:
        h, x = next_ts, prev_ts
    k = 1 if next_event in (SUNSET, NOON) else -1
    return k * (1 - ((now_ts - h) / (h - x)) ** 2)


def color_temp_from_sun(position: float, min_kelvin: int, max_kelvin: int) -> int:
    """Kelvin from sun position: warm at and below the horizon, coolest at noon."""
    if position <= 0:
        return int(min_kelvin)
    kelvin = min_kelvin + (max_kelvin - min_kelvin) * position
    return int(5 * round(kelvin / 5))


# ---------------------------------------------------------------------------
# Per-light calibration
# ---------------------------------------------------------------------------
def calibrated_color_temp(
    kelvin: float,
    offset: float,
    light_min: int | None,
    light_max: int | None,
) -> int:
    """Apply a light's kelvin offset and clamp to what the bulb supports."""
    value = kelvin + offset
    if light_min:
        value = max(value, light_min)
    if light_max:
        value = min(value, light_max)
    return int(round(value))


def calibrated_brightness(percent: float, scale_percent: float) -> float:
    """Apply a light's brightness scale (100 = unchanged). Result in [1, 100]."""
    return clamp(percent * scale_percent / 100.0, 1.0, 100.0)


def pct_to_255(percent: float) -> int:
    """Convert brightness % to HA's 1..255 scale."""
    return int(clamp(round(percent * 255 / 100), 1, 255))


# ---------------------------------------------------------------------------
# Wake-up ramp
# ---------------------------------------------------------------------------
def wake_up_values(
    progress: float,
    *,
    start_brightness: float,
    end_brightness: float,
    start_kelvin: int,
    end_kelvin: int,
) -> tuple[float, int]:
    """Brightness % and kelvin for a sunrise ramp at progress [0, 1].

    Brightness follows a slow-start curve, because the eye is far more
    sensitive to changes in dim light: a linear ramp looks like it jumps
    straight to bright. Colour warms up a little ahead of brightness.
    """
    p = clamp(progress, 0.0, 1.0)
    brightness = lerp(start_brightness, end_brightness, ease("slow_start", p))
    kelvin = lerp(start_kelvin, end_kelvin, ease("fast_start", p))
    return brightness, int(round(kelvin))
