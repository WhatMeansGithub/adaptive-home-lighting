import datetime as dt
from zoneinfo import ZoneInfo

from custom_components.adaptive_home import curves

TZ = ZoneInfo("Europe/Berlin")


def at(h, m=0, day=17):
    return dt.datetime(2026, 12, day, h, m, tzinfo=TZ)


def sched(now, curve="linear", dim="21:00", dim_m=90, up="06:30", up_m=60):
    return curves.scheduled_brightness(
        now,
        brighten_start=dt.time.fromisoformat(up),
        brighten_minutes=up_m,
        dim_start=dt.time.fromisoformat(dim),
        dim_minutes=dim_m,
        min_brightness=20,
        max_brightness=100,
        curve=curve,
    )


def test_schedule_day_and_night():
    assert sched(at(18)) == 100  # 6 pm: still full brightness
    assert sched(at(12)) == 100
    assert sched(at(23)) == 20
    assert sched(at(3)) == 20
    assert sched(at(6, 0)) == 20


def test_schedule_ramps():
    assert sched(at(21, 45)) == 60  # halfway down
    assert sched(at(7, 0)) == 60  # halfway up
    assert sched(at(22, 30)) == 20


def test_schedule_ramp_across_midnight():
    v = sched(at(0, 0, 18), dim="23:30", dim_m=60)
    assert v == 60


def test_curves_shape():
    # slow_start keeps it brighter during dimming than linear
    assert sched(at(21, 45), "slow_start") > sched(at(21, 45), "linear")
    for name in curves.CURVE_FUNCS:
        assert curves.ease(name, 0) == 0
        assert abs(curves.ease(name, 1) - 1) < 1e-9


def test_sun_position_and_color():
    base = 1_000_000.0
    hour = 3600
    events = []
    for d in (-1, 0, 1):
        o = base + d * 24 * hour
        events += [
            ("sunrise", o + 8 * hour),
            ("noon", o + 12 * hour),
            ("sunset", o + 16 * hour),
            ("midnight", o + 24 * hour),
        ]
    assert abs(curves.sun_position(base + 12 * hour, events) - 1) < 1e-9
    assert abs(curves.sun_position(base + 8 * hour, events)) < 1e-9
    assert curves.sun_position(base + 20 * hour, events) < 0
    assert curves.color_temp_from_sun(1, 2200, 5000) == 5000
    assert curves.color_temp_from_sun(-0.5, 2200, 5000) == 2200


def test_calibration():
    assert curves.calibrated_color_temp(2700, 200, 2200, 4000) == 2900
    assert curves.calibrated_color_temp(2200, -300, 2200, 4000) == 2200
    assert curves.calibrated_brightness(50, 80) == 40
    assert curves.calibrated_brightness(80, 150) == 100
    assert curves.pct_to_255(100) == 255
    assert curves.pct_to_255(0.1) == 1


def test_wake_values():
    b0, k0 = curves.wake_up_values(0, start_brightness=1, end_brightness=100, start_kelvin=2000, end_kelvin=4000)
    b1, k1 = curves.wake_up_values(1, start_brightness=1, end_brightness=100, start_kelvin=2000, end_kelvin=4000)
    bh, _ = curves.wake_up_values(0.5, start_brightness=1, end_brightness=100, start_kelvin=2000, end_kelvin=4000)
    assert (b0, k0) == (1, 2000)
    assert (b1, k1) == (100, 4000)
    assert bh < 50
