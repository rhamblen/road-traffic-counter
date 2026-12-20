"""Slowing / steady / speeding up, the Linkway guess and parked-car spells (ADR 0010)."""

from app.speed import (MS_TO_MPH, Calibration, apply, classify, fit_curve, invert, linkway, motion_of,
                       wheel_line_positions)
from app.tracking import BLOCK_END, STATIC_SECONDS, BlockWatch, Tracker

PTS = [(120, 200), (390, 140), (130, 160), (385, 84)]
MEAS = {"ab": 14.0, "cd": 14.0, "ac": 6.0, "bd": 6.0}


def cal():
    return Calibration.from_dict({"points": PTS, **MEAS})


def boxes(c, mph, change=0.0, car_m=4.3, lane_y=3.0, fps=30.0, start=1.0, metres=10.0, reverse=False):
    """Boxes of a car starting at mph and changing speed by `change` mph/s, driving along
    the road (or back along it)."""
    inv = invert(c.h)
    v, a = mph / MS_TO_MPH, change / MS_TO_MPH
    out, t, s = [], 0.0, 0.0
    while s <= metres and v + a * t > 0:
        u = (start + metres - s) if reverse else (start + s)
        lx, ly = apply(inv, u - car_m / 2, lane_y)
        rx, _ = apply(inv, u + car_m / 2, lane_y)
        out.append((t, lx, rx, ly))
        t += 1 / fps
        s = v * t + a * t * t / 2
    return out


def test_fit_curve_reads_a_steady_car_and_a_braking_one():
    c = cal()
    f = fit_curve(wheel_line_positions(c, boxes(c, 25)), c.correction)
    assert abs(f["change"]) < 0.2 and abs(f["mid"] - 25) < 0.5
    f = fit_curve(wheel_line_positions(c, boxes(c, 25, change=-6)), c.correction)
    assert abs(f["change"] + 6) < 0.5
    f = fit_curve(wheel_line_positions(c, boxes(c, 15, change=5, reverse=True)), c.correction)
    assert abs(f["change"] - 5) < 0.5           # either way along the road
    assert fit_curve([(0, 0), (1, 1)], 1.0) is None


def test_classify_only_labels_clear_changes():
    assert classify(-5, 1) == "slowing"
    assert classify(-5, 3) == "unclear"          # could be nothing
    assert classify(4, 1) == "speeding up"
    assert classify(0.5, 0.5) == "steady"
    assert classify(0.5, 3) == "unclear"         # too rough to call steady
    assert classify(-1.5, 0.4) == "steady"       # lifting off, not braking


def test_linkway_guess():
    assert linkway("to_reading_road", "slowing", 22, 12, False) == "into Linkway"
    assert linkway("to_reading_road", "slowing", 28, 20, False) is None     # still at 20
    assert linkway("to_reading_road", "slowing", 22, 12, True) is None      # parked car
    assert linkway("to_basingbourne_park", "speeding up", 12, 20, False) == "from Linkway"
    assert linkway("to_basingbourne_park", "speeding up", 18, 24, None) is None
    assert linkway("to_basingbourne_park", "slowing", 12, 8, False) is None


def test_motion_needs_a_steady_drive_past_and_takes_it_off():
    c = cal()
    car = boxes(c, 22, change=-8)
    m = motion_of(c, car, None, "to_reading_road", False)
    assert m["motion"] == "unclear" and m["change_mph_s"] is None and abs(m["change_raw"] + 8) < 0.5
    # a steady car going the same way showed -2: that much is the camera, not the car
    m = motion_of(c, car, -2.0, "to_reading_road", False)
    assert abs(m["change_mph_s"] + 6) < 0.5 and m["motion"] == "slowing"
    assert m["entry_mph"] > m["exit_mph"] and m["exit_mph"] < 20
    assert motion_of(None, car, 0.0, "to_reading_road", False)["motion"] is None


def test_block_watch_spells():
    w = BlockWatch()
    assert w.update(100, True) is None
    assert w.start == 100 - STATIC_SECONDS
    assert w.during(95, 97)                                   # before it was known to be parked
    assert w.update(150, True) is None and w.update(160, False) is None
    assert w.during(155, 158)                                 # still open
    spell = w.update(150 + BLOCK_END + 1, False)
    assert spell == (100 - STATIC_SECONDS, 150)
    assert w.during(149, 152) and not w.during(170, 175)


def test_parked_on_road_only_counts_the_road():
    road = [(100, 158), (395, 70), (400, 128), (100, 230)]
    t = Tracker((40, 0, 470, 260), road)
    t.parked_spots = [[(200, 80, 320, 140), 10.0]]            # wheels on the road
    assert t.parked_on_road(12.0) and not t.parked_on_road(20.0)  # not seen for too long
    t.parked_spots = [[(200, 190, 320, 250), 10.0]]           # on the drive
    assert not t.parked_on_road(12.0)
