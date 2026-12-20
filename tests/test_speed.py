import math

import pytest

from app.night import BAND_LIMITS, BAND_MIN_CARS, HeadlightBand, night_zone
from app.speed import (MS_TO_MPH, Calibration, FrameClock, apply, band_of, ground_points,
                       homography, invert, measure)

# A calibration like the Drive camera's: A, B on the near side, C, D on the far kerb
PTS = [(120, 200), (390, 140), (130, 160), (385, 84)]
MEAS = {"ab": 14.0, "cd": 14.0, "ac": 6.0, "bd": 6.0}


def cal(**extra):
    return Calibration.from_dict({"points": PTS, **MEAS, **extra})


def test_bands_edges():
    assert band_of(None) == "unmeasured"
    assert band_of(27.9) == "under"
    assert band_of(28.0) == "on" and band_of(33.0) == "on"
    assert band_of(33.1) == "over" and band_of(40.0) == "over"
    assert band_of(40.1) == "excessive"


def test_homography_maps_the_four_points():
    dst = [(0, 0), (10, 0), (0, 5), (10, 5)]
    h = homography(PTS, dst)
    for p, q in zip(PTS, dst):
        assert math.dist(apply(h, *p), q) < 1e-6
    back = invert(h)
    for p, q in zip(PTS, dst):
        assert math.dist(apply(back, *q), p) < 1e-6


def test_ground_points_without_diagonal_is_a_rectangle():
    g, check = ground_points(MEAS)
    assert g == [(0, 0), (14, 0), (0, 6), (14, 6)]
    assert check["error_m"] == 0


def test_ground_points_with_diagonal():
    g, _ = ground_points({**MEAS, "ad": math.hypot(14, 6)})
    for p, q in zip(g, [(0, 0), (14, 0), (0, 6), (14, 6)]):
        assert math.dist(p, q) < 1e-6


def test_impossible_measurements_rejected():
    with pytest.raises(ValueError):
        ground_points({**MEAS, "ad": 30.0})  # longer than A-B plus B-D
    with pytest.raises(ValueError):
        Calibration.from_dict({"points": PTS[:3], **MEAS})
    with pytest.raises(ValueError):
        Calibration.from_dict({"points": PTS, **MEAS, "correction_pct": 50})


def drive(c, mph, lane_y=2.0, fps=30.0, start=-2.0, end=16.0, jitter=0.0):
    """Picture samples (t, x, y) of a car at a steady speed along the road."""
    v = mph / MS_TO_MPH
    inv = invert(c.h)
    out, t, u = [], 0.0, start
    k = 0
    while u <= end:
        x, y = apply(inv, u, lane_y)
        dx = jitter * (1 if k % 2 else -1)
        out.append((t, x + dx, y))
        t += 1 / fps
        u += v / fps
        k += 1
    return out


@pytest.mark.parametrize("mph", [20, 30, 45])
def test_measure_steady_car(mph):
    got, q = measure(cal(), drive(cal(), mph))
    assert q == "ok" and abs(got - mph) < 0.2


def test_measure_either_direction_and_far_lane():
    samples = drive(cal(), 30, lane_y=4.5)
    t0 = samples[-1][0]
    backwards = [(t0 - t, x, y) for t, x, y in reversed(samples)]
    got, q = measure(cal(), backwards)
    assert q == "ok" and abs(got - 30) < 0.2


def test_measure_with_pixel_jitter_still_close():
    got, q = measure(cal(), drive(cal(), 30, jitter=2.0))
    assert q == "ok" and abs(got - 30) < 1.5


def test_correction_applied():
    got, _ = measure(cal(correction_pct=-5), drive(cal(), 30))
    assert abs(got - 28.5) < 0.2


def test_measure_refuses_short_or_uncalibrated():
    assert measure(None, drive(cal(), 30)) == (None, "uncalibrated")
    assert measure(cal(), drive(cal(), 30)[:3])[1] == "short"
    assert measure(cal(), drive(cal(), 30, start=0, end=1.5))[1] == "short"


def test_measure_rejects_jumpy_track():
    s = drive(cal(), 30)
    mid = len(s) // 2
    # a track swap half way: the second half jumps back 8 m
    inv = invert(cal().h)
    jumped = s[:mid] + [(t, *apply(inv, cal().to_ground(x, y)[0] - 8, 2.0)) for t, x, y in s[mid:]]
    assert measure(cal(), jumped)[1] == "noisy"


def test_ticks_cover_the_road():
    ticks = cal().ticks()
    assert [t["m"] for t in ticks][:3] == [0, 1, 2] and ticks[-1]["m"] == 14


def test_frame_clock_uses_stream_time_through_bursts():
    c = FrameClock()
    # 10 frames read in a 0.1 s burst, but 1/30 s apart in the stream
    times = [c.time(1000 + 0.01 * i, 5000 + 1000 / 30 * i) for i in range(10)]
    steps = [b - a for a, b in zip(times, times[1:])]
    assert all(abs(s - 1 / 30) < 1e-9 for s in steps) and c.source == "stream"


def test_frame_clock_falls_back_and_reanchors():
    c = FrameClock()
    assert c.time(1000.0, 0) == 1000.0 and c.source == "clock"
    c.time(1000.0, 5000)
    assert c.time(1010.0, 5100) == 1010.0  # 10 s drift: re-anchored to the wall clock
    assert c.time(1010.5, 1000) == 1010.5  # stream position went back: re-anchored


def test_headlight_band_learns_per_strip():
    road = [(100, 158), (395, 76), (400, 146), (100, 206)]
    b = HeadlightBand()
    assert b.ups(road, 50) == [50, 50, 50, 50]  # nothing learned yet
    for _ in range(BAND_MIN_CARS):
        # near the camera (left) cars look 90 px tall, far (right) 50 px
        b.add([(110, 90), (120, 90), (390, 50), (395, 50)])
    ups = b.ups(road, 50)
    assert ups[0] == round(0.7 * 90) and ups[1] == round(0.7 * 50)
    assert HeadlightBand(b.to_dict()).ups(road, 50) == ups  # survives a restart
    assert all(BAND_LIMITS[0] <= u <= BAND_LIMITS[1] for u in ups)


def test_night_zone_per_corner():
    road = [(0, 100), (100, 100), (100, 150), (0, 150)]
    zone = night_zone(road, [10, 40, 40, 10])
    assert (0, 90) in zone and (100, 60) in zone


def test_ground_points_parallel_kerbs_use_cd():
    # far kerb points spread wider than the near ones: C and D sit beyond A and B
    g, check = ground_points({"ab": 3.7, "cd": 7.2, "ac": 6, "bd": 6})
    a, b, c, d = g
    assert math.dist(c, d) == pytest.approx(7.2) and c[1] == pytest.approx(d[1])
    assert math.dist(a, c) == pytest.approx(6) and math.dist(b, d) == pytest.approx(6)
    assert c[0] == pytest.approx(-1.75) and check["error_m"] == 0
    with pytest.raises(ValueError):
        ground_points({"ab": 3.7, "cd": 20, "ac": 6, "bd": 6})  # can't reach


def boxes_for(c, mph, car_m=4.3, lane_y=3.0):
    """Boxes (t, left, right, bottom) of a car of car_m metres driving at mph."""
    from app.speed import invert as inv_
    inv = inv_(c.h)
    out = []
    for t, x, y in drive(c, mph, lane_y=lane_y):
        u = c.to_ground(x, y)[0]
        lx, ly = apply(inv, u - car_m / 2, lane_y)
        rx, _ = apply(inv, u + car_m / 2, lane_y)
        out.append((t, lx, rx, ly))
    return out


def test_assess_gives_speed_width_and_length():
    from app.speed import assess
    r = assess(cal(), boxes_for(cal(), 30))
    assert r["quality"] == "ok" and abs(r["speed_mph"] - 30) < 0.5
    assert abs(r["length_m"] - 4.3) < 0.3 and r["px_width"] > 50
    assert assess(None, boxes_for(cal(), 30))["length_m"] is None


def test_pack_and_unpack_track_and_recalculate():
    from app.speed import assess, pack_track, unpack_track
    boxes = boxes_for(cal(), 30)
    track = pack_track(boxes)
    again = unpack_track(track)
    assert len(again) == len(boxes) and abs(again[-1][0] - boxes[-1][0]) < 0.001
    # a calibration with A-B, C-D twice as long reads twice the speed and length
    double = Calibration.from_dict({"points": PTS, "ab": 28, "cd": 28, "ac": 6, "bd": 6})
    r = assess(double, again)
    assert abs(r["speed_mph"] - 60) < 1.5 and abs(r["length_m"] - 8.6) < 0.6


def test_size_check_suggests_correction():
    from app.speed import size_check
    assert size_check([4.0] * 5, 1.0) is None  # too few cars
    s = size_check([4.0] * 20, 1.0)
    assert s["median_m"] == 4.0 and s["suggested_pct"] == 7.5
    assert size_check([4.3] * 20, 1.08)["suggested_pct"] == 8.0  # already corrected
    assert size_check([2.0] * 20, 1.0)["suggested_pct"] == 30.0   # capped
