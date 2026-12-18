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
    assert sorted(d for _, d in got) == [-1, 1]
