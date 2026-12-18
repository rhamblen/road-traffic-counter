"""Turn per-frame vehicle detections into counted vehicles with a direction.

Pure logic, no camera or model, so it can be tested on its own.

A vehicle is counted once, when its track ends, if:
  * its wheels (box bottom-centre) touched the road polygon at least once,
    which leaves out the pavements, the drive and cars parked on it;
  * it was seen in at least MIN_FRAMES frames;
  * it moved at least MIN_TRAVEL px along the road (parked cars never do).

Direction comes from the frame-to-frame movement of the box's left and right
edges, skipping any edge at the side of the detection area: a car half in view
grows or shrinks there, which would otherwise fool the direction.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MIN_FRAMES = 3
MIN_TRAVEL = 60       # px
EDGE_MARGIN = 6       # px
TRACK_TIMEOUT = 2.0   # s unseen before a track is closed


def point_in_polygon(x: float, y: float, poly: list[tuple[int, int]]) -> bool:
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


@dataclass
class Track:
    first: float
    last: float
    edges: list[tuple[float, float]] = field(default_factory=list)
    on_road: bool = False


def movement(edges: list[tuple[float, float]], crop: tuple[int, int, int, int]) -> float:
    """Signed px moved: + is left-to-right in the picture."""
    left_side, right_side = crop[0] + EDGE_MARGIN, crop[2] - EDGE_MARGIN
    move = 0.0
    for (a1, a2), (b1, b2) in zip(edges, edges[1:]):
        steps = []
        if a1 > left_side and b1 > left_side:
            steps.append(b1 - a1)
        if a2 < right_side and b2 < right_side:
            steps.append(b2 - a2)
        if steps:
            move += sum(steps) / len(steps)
    return move


class Tracker:
    def __init__(self, crop: tuple[int, int, int, int], road: list[tuple[int, int]]):
        self.crop = crop
        self.road = road
        self.tracks: dict[int, Track] = {}

    def update(self, now: float, detections: list[tuple[int, float, float, float, float]]) -> list[tuple[float, int]]:
        """detections: (track_id, x1, y1, x2, y2) in frame coordinates.

        Returns the vehicles finished this frame as (first_seen_time, direction), where
        direction is +1 for left-to-right and -1 for right-to-left.
        """
        for tid, x1, y1, x2, y2 in detections:
            t = self.tracks.get(tid)
            if t is None:
                t = self.tracks[tid] = Track(first=now, last=now)
            t.last = now
            t.edges.append((x1, x2))
            if point_in_polygon((x1 + x2) / 2, y2, self.road):
                t.on_road = True
        done = []
        for tid in [k for k, t in self.tracks.items() if now - t.last > TRACK_TIMEOUT]:
            t = self.tracks.pop(tid)
            if not t.on_road or len(t.edges) < MIN_FRAMES:
                continue
            move = movement(t.edges, self.crop)
            if abs(move) >= MIN_TRAVEL:
                done.append((t.first, 1 if move > 0 else -1))
        return done
