"""Night counting: follow headlights instead of looking for car shapes.

At night the camera switches to infrared and its light hardly reaches the road, so a
passing car is just headlights (and their reflection on a wet road) sweeping along. YOLO
recognises cars by shape, so it misses most of them. Here we follow the lights instead.

Day or night comes from the picture itself: an infrared picture is black and white, so
its colour channels differ only by a fixed tint (spread ~0.3); a colour picture's differ
by 20 or more. The mode changes only after MODE_HOLD seconds, so one odd frame can't flip it.

Each frame (night only):
  * bright pixels (> BRIGHT) that are also new (not in the background model, which
    learns the street lights and house lights) inside the night zone;
  * the night zone is the road polygon plus a band NIGHT_UP px above it: headlights sit
    higher than wheels, just above the road's top edge;
  * spots closer than MERGE_X px across are one light (a headlight and its reflection,
    or a pair of headlights).

Lights are followed across frames by nearest x. A light track that moved at least
MIN_TRAVEL px across in at least MIN_FRAMES frames is a vehicle; light tracks moving the
same way at the same time (one car's headlights and reflections) are one vehicle.

The track logic (LightTracker, ModeSwitch) is plain Python so it can be tested without
OpenCV; the picture functions import OpenCV and numpy only when called.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .tracking import MIN_TRAVEL

NIGHT_UP = 50         # px the night zone reaches above the road polygon
BRIGHT = 210          # grey level of a light (0-255)
MIN_SPOT = 20         # px area of a light spot, after a 5x5 dilation
MAX_SPOT_W = 80       # px wider than this is a lit kerb or hedge, not a light
MERGE_X = 25          # px across: spots closer than this are one light
MAX_JUMP = 45         # px a light can move between processed frames (15 fps)
LIGHT_GAP = 0.7       # s unseen before a light track ends
MIN_FRAMES = 4
GROUP_SLACK = 0.2     # s: light tracks this close in time, same direction, are one vehicle
MONO_SPREAD = 3.0     # colour-channel spread below this is a black-and-white picture
MODE_HOLD = 10.0      # s a new mode must persist before switching
BG_HISTORY = 450      # frames (30 s) the background model remembers
BG_WARMUP = 30        # frames after switching to night before lights are looked for


def night_zone(road: list[tuple[int, int]], up: int = NIGHT_UP) -> list[tuple[int, int]]:
    """The road polygon plus the band `up` px above it (convex hull of both)."""
    pts = sorted(set(road) | {(x, y - up) for x, y in road})
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def merge_spots(spots: list[tuple[float, float]], gap: float = MERGE_X) -> list[tuple[float, float]]:
    """Spots (x, y) closer than `gap` across become one light at their mean position."""
    out: list[list[tuple[float, float]]] = []
    for s in sorted(spots):
        if out and s[0] - out[-1][-1][0] < gap:
            out[-1].append(s)
        else:
            out.append([s])
    return [(sum(p[0] for p in c) / len(c), sum(p[1] for p in c) / len(c)) for c in out]


@dataclass
class Light:
    first: float
    last: float
    xs: list[float] = field(default_factory=list)
    y: float = 0.0

    @property
    def move(self) -> float:
        return self.xs[-1] - self.xs[0]

    def is_vehicle(self) -> bool:
        return len(self.xs) >= MIN_FRAMES and abs(self.move) >= MIN_TRAVEL


@dataclass
class _Vehicle:
    first: float
    last: float
    sign: int


class LightTracker:
    def __init__(self):
        self.lights: dict[int, Light] = {}
        self._next = 0
        self._pending: list[_Vehicle] = []
        self._now: float | None = None

    def current(self) -> list[tuple[float, float]]:
        """Positions of the lights seen in the latest frame, for the live picture."""
        return [(t.xs[-1], t.y) for t in self.lights.values() if t.last == self._now]

    def update(self, now: float, spots: list[tuple[float, float]]) -> list[tuple[float, int]]:
        """spots: merged lights (x, y) in frame coordinates for this frame.

        Returns the vehicles finished as (first_seen_time, direction), +1 for left-to-right.
        """
        self._now = now
        used: set[int] = set()
        for tid, t in list(self.lights.items()):
            near = [(abs(x - t.xs[-1]), j) for j, (x, _) in enumerate(spots) if j not in used]
            best = min(near, default=None)
            if best and best[0] < MAX_JUMP:
                used.add(best[1])
                t.xs.append(spots[best[1]][0])
                t.y = spots[best[1]][1]
                t.last = now
            elif now - t.last > LIGHT_GAP:
                self._close(self.lights.pop(tid))
        for j, (x, y) in enumerate(spots):
            if j not in used:
                self.lights[self._next] = Light(first=now, last=now, xs=[x], y=y)
                self._next += 1
        return self._release(now)

    def flush(self, now: float) -> list[tuple[float, int]]:
        """Close everything (switching back to day)."""
        for tid in list(self.lights):
            self._close(self.lights.pop(tid))
        return self._release(now, force=True)

    def _close(self, t: Light) -> None:
        if not t.is_vehicle():
            return
        sign = 1 if t.move > 0 else -1
        for v in self._pending:
            if v.sign == sign and t.first <= v.last + GROUP_SLACK and v.first <= t.last + GROUP_SLACK:
                v.first, v.last = min(v.first, t.first), max(v.last, t.last)
                return
        self._pending.append(_Vehicle(t.first, t.last, sign))

    def _release(self, now: float, force: bool = False) -> list[tuple[float, int]]:
        """A vehicle is final once no open light track could still join it."""
        done, keep = [], []
        for v in self._pending:
            joinable = any(t.first <= v.last + GROUP_SLACK for t in self.lights.values())
            if force or (now - v.last > LIGHT_GAP + GROUP_SLACK and not joinable):
                done.append((v.first, v.sign))
            else:
                keep.append(v)
        self._pending = keep
        return sorted(done)


class ModeSwitch:
    """'day' or 'night', changing only after the other has been seen for MODE_HOLD s."""

    def __init__(self, mode: str = "day", hold: float = MODE_HOLD):
        self.mode = mode
        self.hold = hold
        self._since: float | None = None

    def update(self, now: float, night_seen: bool) -> str:
        wanted = "night" if night_seen else "day"
        if wanted == self.mode:
            self._since = None
        elif self._since is None:
            self._since = now
        elif now - self._since >= self.hold:
            self.mode, self._since = wanted, None
        return self.mode


# ------------------------------------------------------------------ picture functions
def colour_spread(img) -> float:
    """How much the colour channels vary against each other (0 for black and white)."""
    import numpy as np

    small = img[::4, ::4].astype(np.int16)
    return float(max((small[..., 0] - small[..., 1]).std(), (small[..., 1] - small[..., 2]).std()))


def is_infrared(img) -> bool:
    return colour_spread(img) < MONO_SPREAD


class LightFinder:
    """Finds the lights in the crop: bright, new (not background), inside the night zone."""

    def __init__(self, crop: tuple[int, int, int, int], road: list[tuple[int, int]], up: int = NIGHT_UP):
        import cv2
        import numpy as np

        self.x0, self.y0, x1, y1 = crop
        self.zone = night_zone(road, up)
        self.mask = np.zeros((y1 - self.y0, x1 - self.x0), np.uint8)
        cv2.fillPoly(self.mask, [np.array(self.zone, np.int32) - (self.x0, self.y0)], 255)
        self.reset()

    def reset(self) -> None:
        import cv2

        self.bg = cv2.createBackgroundSubtractorMOG2(history=BG_HISTORY, varThreshold=40, detectShadows=False)
        self.frames = 0

    def find(self, crop_img) -> list[tuple[float, float]]:
        """Lights (x, y) in frame coordinates, merged as in merge_spots."""
        import cv2
        import numpy as np

        grey = cv2.cvtColor(crop_img, cv2.COLOR_BGR2GRAY)
        fg = self.bg.apply(grey)
        self.frames += 1
        if self.frames < BG_WARMUP:
            return []
        lit = ((grey > BRIGHT) & (fg > 0) & (self.mask > 0)).astype(np.uint8) * 255
        lit = cv2.dilate(lit, np.ones((5, 5), np.uint8))
        n, _, stats, centres = cv2.connectedComponentsWithStats(lit)
        spots = [(float(centres[k][0]) + self.x0, float(centres[k][1]) + self.y0)
                 for k in range(1, n)
                 if stats[k][cv2.CC_STAT_AREA] >= MIN_SPOT and stats[k][cv2.CC_STAT_WIDTH] <= MAX_SPOT_W]
        return merge_spots(spots)
