from app.config import DEFAULT_CROP, DEFAULT_ROAD
from app.tracking import TRACK_TIMEOUT, Tracker, movement, point_in_polygon

CROP = DEFAULT_CROP  # (40, 0, 470, 260)
ROAD = DEFAULT_ROAD


def run(tracker, frames, tid=1):
    """frames: list of boxes (x1, y1, x2, y2), one per 1/15 s. Returns counted vehicles."""
    out, t = [], 0.0
    for box in frames:
        out += tracker.update(t, [(tid, *box)])
        t += 1 / 15
    out += tracker.update(t + TRACK_TIMEOUT + 0.1, [])
    return out


def car_at(x, y_bottom=180, w=120, h=60):
    return (x, y_bottom - h, x + w, y_bottom)


def test_point_in_polygon():
    assert point_in_polygon(250, 150, ROAD)
    assert not point_in_polygon(250, 250, ROAD)  # the drive, below the road
    assert not point_in_polygon(250, 60, ROAD)   # hedge / far pavement, above it


def test_left_to_right_counts_once():
    got = run(Tracker(CROP, ROAD), [car_at(x) for x in range(110, 260, 15)])
    assert len(got) == 1 and got[0][1] == 1


def test_right_to_left():
    got = run(Tracker(CROP, ROAD), [car_at(x) for x in range(260, 110, -15)])
    assert len(got) == 1 and got[0][1] == -1


def test_parked_car_not_counted():
    assert run(Tracker(CROP, ROAD), [car_at(200)] * 30) == []


def test_off_road_not_counted():
    # Moving, but its wheels are on the drive below the road the whole time
    assert run(Tracker(CROP, ROAD), [car_at(x, y_bottom=255) for x in range(110, 260, 15)]) == []


def test_too_few_frames_not_counted():
    assert run(Tracker(CROP, ROAD), [car_at(110), car_at(200)]) == []


def test_clipped_edge_ignored_for_direction():
    # Car leaving to the right: its right edge is pinned at the side of the area and its
    # left edge keeps moving right. A naive box-centre measure still works here, but the
    # opposite case (entering from the right side, box growing leftwards) must read as
    # right-to-left even though the right edge never moves.
    edges = [(470 - w, 470) for w in range(20, 200, 20)]  # growing leftwards from the edge
    assert movement(edges, CROP) < 0


def test_two_cars_at_once():
    t = Tracker(CROP, ROAD)
    got = []
    for i, now in enumerate(x / 15 for x in range(10)):
        got += t.update(now, [(1, *car_at(110 + 15 * i)), (2, *car_at(260 - 15 * i))])
    got += t.update(10, [])
    assert sorted(p.sign for p in got) == [-1, 1]


# --- parked vehicles (standing still for STATIC_SECONDS) ---------------------------

from app.tracking import STATIC_SECONDS  # noqa: E402


def frames_for(seconds, box):
    return [box] * int(seconds * 15)


def test_stopped_over_10s_then_drives_off_not_counted():
    tr = Tracker(CROP, ROAD)
    still = frames_for(STATIC_SECONDS + 1, car_at(110))
    drive = [car_at(x) for x in range(110, 300, 15)]
    assert run(tr, still + drive) == []


def test_short_stop_still_counts():
    # Waits 5 s (e.g. for a car turning), then carries on: still traffic
    tr = Tracker(CROP, ROAD)
    frames = [car_at(x) for x in range(110, 180, 15)] + frames_for(5, car_at(180)) + \
             [car_at(x) for x in range(180, 300, 15)]
    got = run(tr, frames)
    assert len(got) == 1 and got[0][1] == 1


def test_small_wobble_counts_as_standing_still():
    tr = Tracker(CROP, ROAD)
    wobble = [car_at(200 + (i % 3) * 3) for i in range(int((STATIC_SECONDS + 1) * 15))]
    t = 0.0
    for box in wobble:
        tr.update(t, [(7, *box)])
        t += 1 / 15
    assert 7 in tr.parked_ids()


def test_parked_car_picked_up_again_with_new_id_not_counted():
    tr = Tracker(CROP, ROAD)
    t = 0.0
    for box in frames_for(STATIC_SECONDS + 1, car_at(200)):
        tr.update(t, [(1, *box)])
        t += 1 / 15
    # Lost for 3 s (a van passes in front), then found again under a new id, and its box
    # jumps along the road as the detector re-fits it
    t += 3
    for x in range(200, 290, 15):
        tr.update(t, [(2, *car_at(x))])
        t += 1 / 15
    assert tr.update(t + 5, []) == []


def test_parked_spot_forgotten_after_car_leaves():
    from app.tracking import PARKED_MEMORY
    tr = Tracker(CROP, ROAD)
    t = 0.0
    for box in frames_for(STATIC_SECONDS + 1, car_at(110)):
        tr.update(t, [(1, *box)])
        t += 1 / 15
    t += PARKED_MEMORY + 5
    got = []
    for x in range(110, 300, 15):
        got += tr.update(t, [(2, *car_at(x))])
        t += 1 / 15
    got += tr.update(t + 5, [])
    assert len(got) == 1


def test_passed_carries_speed_samples_and_heights():
    got = run(Tracker(CROP, ROAD), [car_at(x) for x in range(110, 260, 15)])
    p = got[0]
    assert p.first == got[0][0] and p.last > p.first
    # every box here is clear of the area's sides, so every frame is a sample
    assert len(p.samples) == 10 and p.samples[0][1:] == (170.0, 180)
    assert p.heights[0] == (170.0, 60)


def test_boxes_at_the_side_are_not_speed_samples():
    # starts cut off at the left side of the area (x1 at the crop edge)
    frames = [(CROP[0], 120, CROP[0] + 60 + i * 15, 180) for i in range(4)] + [car_at(x) for x in range(160, 260, 15)]
    p = run(Tracker(CROP, ROAD), frames)[0]
    assert len(p.samples) == len(frames) - 4


def test_vehicle_type_is_the_most_frequent_label():
    t = Tracker(CROP, ROAD)
    got, now = [], 0.0
    for i, x in enumerate(range(110, 260, 15)):
        got += t.update(now, [(1, *car_at(x), "van/lorry" if i < 3 else "car")])
        now += 1 / 15
    got += t.update(now + TRACK_TIMEOUT + 0.1, [])
    assert got[0].kind == "car"
    assert run(Tracker(CROP, ROAD), [car_at(x) for x in range(110, 260, 15)])[0].kind is None
