import pytest

from app.config import DEFAULT_CROP, DEFAULT_ROAD
from app.night import (BG_WARMUP, LIGHT_GAP, MODE_HOLD, LightTracker, ModeSwitch, merge_spots,
                       night_zone)
from app.tracking import point_in_polygon

DT = 1 / 15


def run(frames):
    """frames: per frame, a list of light (x, y). Returns the counted vehicles."""
    tr, out, t = LightTracker(), [], 0.0
    for spots in frames:
        out += tr.update(t, spots)
        t += DT
    for _ in range(30):  # a couple of quiet seconds so everything is released
        out += tr.update(t, [])
        t += DT
    return out


def sweep(x_from, x_to, n=18, y=110):
    step = (x_to - x_from) / (n - 1)
    return [[(x_from + i * step, y)] for i in range(n)]


def test_zone_covers_road_and_band_above():
    zone = night_zone(DEFAULT_ROAD, 50)
    assert point_in_polygon(250, 150, zone)   # the road
    assert point_in_polygon(250, 90, zone)    # just above it: where headlights are
    assert not point_in_polygon(250, 250, zone)  # the drive
    assert not point_in_polygon(250, 20, zone)   # the houses opposite


def test_merge_spots():
    assert merge_spots([(100, 100), (110, 150), (300, 100)]) == [(105, 125), (300, 100)]


def test_light_left_to_right_counts_once():
    got = run(sweep(70, 350))
    assert [v.sign for v in got] == [1]


def test_light_right_to_left():
    got = run(sweep(350, 70))
    assert [v.sign for v in got] == [-1]


def test_headlight_and_reflection_are_one_vehicle():
    # Two lights 60 px apart moving together (too far apart to merge as spots)
    frames = [[(x, 100), (x - 60, 150)] for x in range(130, 400, 15)]
    assert len(run(frames)) == 1


def test_two_cars_a_few_seconds_apart():
    gap = [[] for _ in range(30)]
    got = run(sweep(70, 350) + gap + sweep(70, 350))
    assert [v.sign for v in got] == [1, 1]


def test_cars_passing_each_other():
    frames = [[(70 + i * 16, 110), (350 - i * 16, 120)] for i in range(8)]
    got = run(frames)
    assert sorted(v.sign for v in got) == [-1, 1]


def test_still_light_not_counted():
    assert run([[(200, 110)]] * 200) == []


def test_short_movement_not_counted():
    assert run(sweep(200, 240)) == []


def test_flicker_too_short_not_counted():
    assert run(sweep(70, 350, n=3)) == []


def test_vehicle_released_only_after_gap():
    tr = LightTracker()
    t = 0.0
    for spots in sweep(70, 350):
        assert tr.update(t, spots) == []
        t += DT
    assert tr.update(t + LIGHT_GAP / 2, []) == []
    assert len(tr.update(t + LIGHT_GAP + 1, [])) == 1


def test_flush_releases_open_lights():
    tr = LightTracker()
    for i, spots in enumerate(sweep(70, 350)):
        tr.update(i * DT, spots)
    assert len(tr.flush(2.0)) == 1


def test_mode_switch_waits_before_changing():
    m = ModeSwitch()
    assert m.update(0, True) == "day"
    assert m.update(MODE_HOLD - 1, True) == "day"
    assert m.update(MODE_HOLD + 0.1, True) == "night"
    assert m.update(MODE_HOLD + 1, False) == "night"   # one colour frame doesn't flip it back
    assert m.update(MODE_HOLD + 2, True) == "night"
    assert m.update(MODE_HOLD + 3, False) == "night"
    assert m.update(2 * MODE_HOLD + 4, False) == "day"


# ------------------------------------------------------------------ picture functions
np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")


def test_infrared_is_black_and_white():
    from app.night import is_infrared
    rng = np.random.default_rng(1)
    grey = rng.integers(0, 250, (260, 430), dtype=np.uint8)
    ir = np.dstack([grey, grey + 2, grey + 4]).astype(np.uint8)  # a fixed tint is still IR
    colour = rng.integers(0, 255, (260, 430, 3), dtype=np.uint8)
    assert is_infrared(ir)
    assert not is_infrared(colour)


def test_finder_sees_a_moving_light_not_a_still_one():
    from app.night import LightFinder
    x0, y0, x1, y1 = DEFAULT_CROP
    f = LightFinder(DEFAULT_CROP, DEFAULT_ROAD, 50)
    base = np.full((y1 - y0, x1 - x0, 3), 30, np.uint8)
    cv2.circle(base, (330, 15), 6, (255, 255, 255), -1)  # a house light, outside the zone
    tr, out = LightTracker(), []
    for i in range(BG_WARMUP + 60):
        img = base.copy()
        cv2.circle(img, (200 - x0, 115 - y0), 5, (255, 255, 255), -1)  # a still light in the zone
        moving = i >= BG_WARMUP + 20 and i < BG_WARMUP + 40
        if moving:
            x = 80 + (i - BG_WARMUP - 20) * 15
            cv2.circle(img, (x - x0 + 40, 120 - y0), 6, (255, 255, 255), -1)
        spots = f.find(img)
        if moving and i > BG_WARMUP + 21:
            assert spots, i
        out += tr.update(i * DT, spots)
    out += tr.update(100.0, [])
    assert [v.sign for v in out] == [1]


def test_lights_keep_their_points():
    got = run([[(x, 100), (x - 60, 150)] for x in range(130, 400, 15)])
    assert len(got) == 1 and len(got[0].lights) == 2
    pts = got[0].lights[0]
    assert len(pts) == 18 and pts[0][1:] in ((130, 100), (70, 150)) and pts[1][0] > pts[0][0]
