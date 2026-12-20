"""Turn per-frame vehicle detections into counted vehicles with a direction.

Pure logic, no camera or model, so it can be tested on its own.

A vehicle is counted once, when its track ends, if:
  * its wheels (box bottom-centre) touched the road polygon at least once,
    which leaves out the pavements, the drive and cars parked on it;
  * it was seen in at least MIN_FRAMES frames;
  * it moved at least MIN_TRAVEL px along the road (parked cars never do);
  * it never stood still for STATIC_SECONDS: a vehicle whose wheels stay within
    STATIC_RADIUS px for that long is marked parked and never counted, even if it later
    moves (a parked car's box can jump, or its track can be swapped, when traffic passes
    in front of it). Where it stood is remembered for PARKED_MEMORY seconds, so the same
    car picked up again under a new track id is parked from the start.

Direction comes from the frame-to-frame movement of the box's left and right
edges, skipping any edge at the side of the detection area: a car half in view
grows or shrinks there, which would otherwise fool the direction.

Parked cars on the road (ADR 0010): a parked car's spot whose wheels are inside the road
outline narrows the road. BlockWatch turns "is one there now" into spells (start, end), and
says whether a passing vehicle went by during one, so its slowing isn't put down to the
Linkway.

For speed, each track also keeps its wheels' position at every frame where the whole box
is clear of the sides of the area (speed.measure turns these into mph), and its box
heights (night.HeadlightBand learns from them how high headlights sit).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import NamedTuple

MIN_FRAMES = 3
MIN_TRAVEL = 60       # px
EDGE_MARGIN = 6       # px
TRACK_TIMEOUT = 2.0   # s unseen before a track is closed
STATIC_SECONDS = 10.0 # s standing still before a vehicle is treated as parked
STATIC_RADIUS = 12    # px the wheels may wander and still count as standing still
PARKED_MEMORY = 120.0 # s a parked spot is remembered after its car was last seen
PARKED_IOU = 0.5      # overlap with a parked spot that makes a new track parked
BLOCK_SEEN = 5.0      # s: a parked spot seen this recently still blocks the road
BLOCK_END = 30.0      # s with no parked car on the road before a blocked spell ends
BLOCK_KEEP = 900.0    # s ended spells are kept for checking vehicles still being finished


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
    parked: bool = False
    # (time, wheels x, wheels y) over the last STATIC_SECONDS or so
    recent: list[tuple[float, float, float]] = field(default_factory=list)
    # (time, wheels x, wheels y) at frames where the box is clear of the area's sides
    samples: list[tuple[float, float, float]] = field(default_factory=list)
    # (wheels x, box height) at the same frames
    heights: list[tuple[float, float]] = field(default_factory=list)
    # (time, box left, box right, box bottom) at the same frames: kept with the vehicle's
    # record, so its size and speed can be worked out again after a new calibration
    boxes: list[tuple[float, float, float, float]] = field(default_factory=list)
    # what the detector called it at each frame ("car", "bus", "van/lorry")
    kinds: dict[str, int] = field(default_factory=dict)


class Passed(NamedTuple):
    """A counted vehicle. Indexes 0 and 1 are (first_seen, direction) as before."""
    first: float
    sign: int
    last: float
    samples: list[tuple[float, float, float]]
    heights: list[tuple[float, float]]
    boxes: list[tuple[float, float, float, float]] = []
    kind: str | None = None   # the detector's most frequent label for it
    tid: int | None = None    # its track id, to match it with the counter's picture of it


def iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def stood_still(recent: list[tuple[float, float, float]], now: float) -> bool:
    """True when the samples cover STATIC_SECONDS and all stay within STATIC_RADIUS of the latest."""
    if not recent or now - recent[0][0] < STATIC_SECONDS:
        return False
    _, x, y = recent[-1]
    return all((px - x) ** 2 + (py - y) ** 2 <= STATIC_RADIUS ** 2 for _, px, py in recent)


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
        # Where parked vehicles stand: [box, last seen]
        self.parked_spots: list[list] = []

    def parked_ids(self) -> set[int]:
        return {tid for tid, t in self.tracks.items() if t.parked}

    def parked_on_road(self, now: float) -> bool:
        """Whether a parked car seen in the last BLOCK_SEEN s has its wheels on the road (the
        box's bottom middle, or a little above it for a car tight against the near kerb)."""
        for (x1, y1, x2, y2), seen in self.parked_spots:
            if now - seen > BLOCK_SEEN:
                continue
            cx = (x1 + x2) / 2
            if point_in_polygon(cx, y2, self.road) or point_in_polygon(cx, y2 - 0.2 * (y2 - y1), self.road):
                return True
        return False

    def _at_parked_spot(self, box, now: float) -> bool:
        return any(now - seen <= PARKED_MEMORY and iou(box, spot) >= PARKED_IOU
                   for spot, seen in self.parked_spots)

    def update(self, now: float, detections: list[tuple]) -> list[Passed]:
        """detections: (track_id, x1, y1, x2, y2) in frame coordinates, optionally followed by
        the detector's label ("car", "bus", "van/lorry").

        Returns the vehicles finished this frame (Passed: first_seen_time, direction, ...),
        where direction is +1 for left-to-right and -1 for right-to-left.
        """
        self.parked_spots = [s for s in self.parked_spots if now - s[1] <= PARKED_MEMORY]
        for det in detections:
            tid, x1, y1, x2, y2 = det[:5]
            box = (x1, y1, x2, y2)
            t = self.tracks.get(tid)
            if t is None:
                t = self.tracks[tid] = Track(first=now, last=now)
                t.parked = self._at_parked_spot(box, now)
            t.last = now
            t.edges.append((x1, x2))
            if len(det) > 5 and det[5]:
                t.kinds[det[5]] = t.kinds.get(det[5], 0) + 1
            cx = (x1 + x2) / 2
            if point_in_polygon(cx, y2, self.road):
                t.on_road = True
            if x1 > self.crop[0] + EDGE_MARGIN and x2 < self.crop[2] - EDGE_MARGIN:
                t.samples.append((now, cx, y2))
                t.heights.append((cx, y2 - y1))
                t.boxes.append((now, x1, x2, y2))
            if not t.parked:
                t.recent.append((now, cx, y2))
                # Keep just over STATIC_SECONDS of history
                while len(t.recent) > 1 and now - t.recent[1][0] >= STATIC_SECONDS:
                    t.recent.pop(0)
                t.parked = stood_still(t.recent, now)
            if t.parked:
                t.recent = []
                for spot in self.parked_spots:
                    if iou(box, spot[0]) >= PARKED_IOU:
                        spot[0], spot[1] = box, now
                        break
                else:
                    self.parked_spots.append([box, now])
        done = []
        for tid in [k for k, t in self.tracks.items() if now - t.last > TRACK_TIMEOUT]:
            t = self.tracks.pop(tid)
            if t.parked or not t.on_road or len(t.edges) < MIN_FRAMES:
                continue
            move = movement(t.edges, self.crop)
            if abs(move) >= MIN_TRAVEL:
                done.append(Passed(t.first, 1 if move > 0 else -1, t.last, t.samples, t.heights, t.boxes,
                                   max(t.kinds, key=t.kinds.get) if t.kinds else None, tid))
        return done


class BlockWatch:
    """Spells when a parked car stood on the road, from a yes/no each frame.

    A spell starts STATIC_SECONDS before the car was first seen parked (it takes that long
    to tell it is parked) and ends at the last time one was seen, once BLOCK_END s pass
    with none. update() returns a spell when it ends, to be stored."""

    def __init__(self):
        self.start: float | None = None
        self.last: float | None = None
        self.ended: list[tuple[float, float]] = []

    def update(self, now: float, blocked: bool) -> tuple[float, float] | None:
        self.ended = [s for s in self.ended if now - s[1] <= BLOCK_KEEP]
        if blocked:
            if self.start is None:
                self.start = now - STATIC_SECONDS
            self.last = now
            return None
        if self.start is not None and now - self.last > BLOCK_END:
            spell = (self.start, self.last)
            self.ended.append(spell)
            self.start = self.last = None
            return spell
        return None

    def during(self, first: float, last: float) -> bool:
        """Whether a vehicle seen from first to last passed while the road was blocked. A spell
        not yet ended counts as still going (the parked car may only be hidden for a moment)."""
        spells = self.ended + ([(self.start, float("inf"))] if self.start is not None else [])
        return any(a <= last and first <= b for a, b in spells)
