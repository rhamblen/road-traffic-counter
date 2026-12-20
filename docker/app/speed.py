"""Speed of a passing vehicle, from the positions of its wheels over time.

Pure Python (no numpy or OpenCV), so it can be tested on its own.

Calibration: four points on the road surface, picked on a frame from the camera and
measured on site with a tape:

    far kerb    C ─────────── D
                │             │
    near side   A ─────────── B

The distances A–B, C–D, A–C and B–D place the four corners on the ground in metres;
the diagonal A–D, if given, fixes the shape exactly. Without it the two kerbs are taken as
parallel, which with the four distances fixes the shape too: C–D can be longer than A–B
(points on the far kerb spread wider, where the picture covers more road). A perspective correction
(homography) from the four picture points to the four ground points then turns any
point on the road surface in the picture into metres. "Along the road" is the A→B
direction.

A vehicle's speed is the slope of a straight line fitted through its along-road
positions against the stream's own frame times. Its position is its wheels (box
bottom-centre), which is on the road surface; samples where the box touches the side of
the detection area are skipped, because a car half in view has a shifted centre.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MS_TO_MPH = 2.2369363

# Bands for a 30 mph road. The 28-33 "on the limit" band allows for measurement error.
UNDER_BELOW = 28.0      # < 28 is under
ON_UP_TO = 33.0         # 28 .. 33.0 is on the limit
OVER_UP_TO = 40.0       # > 33 .. 40.0 is over; > 40 is excessive
BANDS = ["under", "on", "over", "excessive"]
BAND_NAMES = {
    "under": "Under 28",
    "on": "On the limit (28–33)",
    "over": "Over (33–40)",
    "excessive": "Excessive (over 40)",
    "unmeasured": "Not measured",
}

# A speed is only given when the track is long and steady enough to trust
MIN_SAMPLES = 5         # clear frames
MIN_SECONDS = 0.3       # s between the first and last clear frame
MIN_METRES = 3.0        # m travelled along the road between them
MAX_RMS = 0.6           # m: worst allowed scatter of the positions about the fitted line
MAX_MPH = 120.0         # above this the track is a tracking mistake, not a car


def band_of(mph: float | None) -> str:
    if mph is None:
        return "unmeasured"
    if mph < UNDER_BELOW:
        return "under"
    if mph <= ON_UP_TO:
        return "on"
    if mph <= OVER_UP_TO:
        return "over"
    return "excessive"


# ------------------------------------------------------------------ geometry
def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting. Raises ValueError if singular."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(m[r][c]))
        if abs(m[p][c]) < 1e-12:
            raise ValueError("the points don't define a perspective (three in a line?)")
        m[c], m[p] = m[p], m[c]
        for r in range(n):
            if r != c:
                f = m[r][c] / m[c][c]
                for k in range(c, n + 1):
                    m[r][k] -= f * m[c][k]
    return [m[i][n] / m[i][i] for i in range(n)]


def homography(src: list[tuple[float, float]], dst: list[tuple[float, float]]) -> list[list[float]]:
    """3x3 matrix mapping the four src points onto the four dst points."""
    a, b = [], []
    for (x, y), (u, v) in zip(src, dst):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y]); b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y]); b.append(v)
    h = _solve(a, b)
    return [h[0:3], h[3:6], [h[6], h[7], 1.0]]


def apply(h: list[list[float]], x: float, y: float) -> tuple[float, float]:
    w = h[2][0] * x + h[2][1] * y + h[2][2]
    if abs(w) < 1e-12:
        raise ValueError("point at infinity")
    return ((h[0][0] * x + h[0][1] * y + h[0][2]) / w, (h[1][0] * x + h[1][1] * y + h[1][2]) / w)


def invert(h: list[list[float]]) -> list[list[float]]:
    (a, b, c), (d, e, f), (g, i, j) = h
    det = a * (e * j - f * i) - b * (d * j - f * g) + c * (d * i - e * g)
    if abs(det) < 1e-12:
        raise ValueError("not invertible")
    return [[(e * j - f * i) / det, (c * i - b * j) / det, (b * f - c * e) / det],
            [(f * g - d * j) / det, (a * j - c * g) / det, (c * d - a * f) / det],
            [(d * i - e * g) / det, (b * g - a * i) / det, (a * e - b * d) / det]]


def _third_point(p: tuple[float, float], q: tuple[float, float], dp: float, dq: float) -> tuple[float, float]:
    """The point dp from p and dq from q, on the +y side of the line p→q."""
    base = math.dist(p, q)
    if base <= 0 or dp + dq < base or abs(dp - dq) > base:
        raise ValueError("these distances can't form a triangle — check the measurements")
    along = (dp * dp - dq * dq + base * base) / (2 * base)
    up = math.sqrt(max(0.0, dp * dp - along * along))
    ux, uy = (q[0] - p[0]) / base, (q[1] - p[1]) / base
    # left-hand normal of p→q is (-uy, ux); choose the one with +y
    nx, ny = -uy, ux
    if ny < 0:
        nx, ny = -nx, -ny
    return (p[0] + along * ux + up * nx, p[1] + along * uy + up * ny)


def ground_points(m: dict) -> tuple[list[tuple[float, float]], dict]:
    """Ground positions (metres) of A, B, C, D from the measured distances, plus a check.

    A is (0, 0) and B is (ab, 0): x is along the road, y across it towards the far kerb.
    """
    ab, cd, ac, bd = (float(m[k]) for k in ("ab", "cd", "ac", "bd"))
    if min(ab, cd, ac, bd) <= 0:
        raise ValueError("every distance must be more than 0 m")
    a, b = (0.0, 0.0), (ab, 0.0)
    ad = m.get("ad")
    if ad:
        d = _third_point(a, b, float(ad), bd)
        c = _third_point(a, d, ac, cd)
        if c[1] < 0:  # must be across the road from A, like D
            raise ValueError("C comes out on the wrong side — check the measurements")
        check = {"measured": "C–D", "error_m": 0.0, "note": "shape fixed by the diagonal A–D"}
    elif abs(cd - ab) < 0.05:
        # Same length both sides and kerbs parallel: a rectangle (C across from A, D from B)
        c, d = (0.0, ac), (ab, bd)
        err = abs(math.dist(c, d) - cd)
        check = {"measured": "C–D", "error_m": round(err, 2),
                 "note": "no diagonal: kerbs taken as parallel, C across from A and D from B"}
    else:
        # Kerbs parallel: C = (cx, w), D = (cx + cd, w). A–C and B–D then fix cx and w:
        #   cx² + w² = ac²  and  (cx + cd - ab)² + w² = bd²
        k = cd - ab
        cx = (bd * bd - ac * ac - k * k) / (2 * k)
        if abs(cx) >= ac:
            raise ValueError("these distances can't fit two parallel kerbs — check A–C and B–D, "
                             "or measure the diagonal A–D")
        w = math.sqrt(ac * ac - cx * cx)
        c, d = (cx, w), (cx + cd, w)
        check = {"measured": "C–D", "error_m": 0.0,
                 "note": f"no diagonal: kerbs taken as parallel, road {w:.1f} m across"}
    return [a, b, c, d], check


@dataclass
class Calibration:
    points: list[tuple[float, float]]     # A, B, C, D in the picture (frame px)
    ground: list[tuple[float, float]]     # A, B, C, D on the ground (m)
    h: list[list[float]]                  # picture -> ground
    correction: float = 1.0               # multiply speeds by this (from drive-past checks)
    check: dict | None = None
    night_correction: float = 1.0         # and night (headlight) speeds by this as well

    @classmethod
    def from_dict(cls, d: dict) -> "Calibration":
        pts = [(float(x), float(y)) for x, y in d["points"]]
        if len(pts) != 4:
            raise ValueError("four points are needed: A, B, C, D")
        ground, check = ground_points(d)
        h = homography(pts, ground)
        pct = float(d.get("correction_pct") or 0)
        if not -30 <= pct <= 30:
            raise ValueError("the speed correction must be between -30 % and +30 %")
        npct = float(d.get("night_correction_pct") or 0)
        if not -30 <= npct <= 30:
            raise ValueError("the night speed correction must be between -30 % and +30 %")
        cal = cls(pts, ground, h, 1 + pct / 100, check, 1 + npct / 100)
        # The picture points must map back onto themselves (a sanity check of the maths)
        for (x, y), g in zip(pts, ground):
            if math.dist(cal.to_ground(x, y), g) > 0.05:
                raise ValueError("the points don't give a usable perspective — are A–D in order?")
        return cal

    def to_ground(self, x: float, y: float) -> tuple[float, float]:
        return apply(self.h, x, y)

    def along_at(self, x: float, across: float) -> float:
        """The along-road position (m) of the point on the line `across` m from the near
        kerb that shows at picture column x."""
        g = invert(self.h)          # ground -> picture
        c0 = g[0][1] * across + g[0][2]
        c2 = g[2][1] * across + g[2][2]
        d = x * g[2][0] - g[0][0]
        if abs(d) < 1e-12:
            raise ValueError("that column runs along the road")
        return (c0 - x * c2) / d

    def climbs_right(self) -> bool:
        """Whether the road rises to the right in the picture (further along = higher up)."""
        g = invert(self.h)
        (xa, ya), (xb, yb) = apply(g, 0, 0), apply(g, 1, 0)
        return (yb < ya) == (xb > xa)

    def ticks(self, step: float = 1.0) -> list[dict]:
        """Lines across the road every `step` m along it, in picture px, for checking by eye."""
        inv = invert(self.h)
        xs = [g[0] for g in self.ground]
        width = max(g[1] for g in self.ground)
        lo, hi = math.floor(min(xs) / step), math.ceil(max(xs) / step)
        out = []
        for k in range(lo, hi + 1):
            m = k * step
            try:
                p, q = apply(inv, m, 0.0), apply(inv, m, width)
            except ValueError:
                continue
            out.append({"m": round(m, 2), "from": [round(p[0], 1), round(p[1], 1)],
                        "to": [round(q[0], 1), round(q[1], 1)]})
        return out


def fit_speed(samples: list[tuple[float, float]]) -> tuple[float, float]:
    """Least-squares slope (m/s) of position against time, and the RMS scatter (m)."""
    n = len(samples)
    mt = sum(t for t, _ in samples) / n
    mu = sum(u for _, u in samples) / n
    stt = sum((t - mt) ** 2 for t, _ in samples)
    if stt <= 0:
        raise ValueError("no time between samples")
    slope = sum((t - mt) * (u - mu) for t, u in samples) / stt
    rms = math.sqrt(sum((u - (mu + slope * (t - mt))) ** 2 for t, u in samples) / n)
    return slope, rms


def measure(cal: Calibration | None, samples: list[tuple[float, float, float]]) -> tuple[float | None, str]:
    """Speed in mph from (time, wheels x, wheels y) samples, and how it went.

    The second value is "ok", or why there is no speed: "uncalibrated", "short" (too few
    clear frames or too little travel) or "noisy" (the positions don't fit a steady speed).
    """
    if cal is None:
        return None, "uncalibrated"
    pts = []
    for t, x, y in samples:
        try:
            pts.append((t, cal.to_ground(x, y)[0]))
        except ValueError:
            continue
    return measure_along(cal, pts)


def wheel_line_positions(cal: Calibration, boxes: list[tuple[float, float, float, float]]) -> list[tuple[float, float]]:
    """(time, m along the road) of the middle of the car on its near-side wheel line, from
    its boxes. The box's bottom-centre would do only on a level picture: where the road
    slopes in the picture, the box's bottom is the lower wheel's height, so its centre
    lies off the road nearer the camera, where each pixel covers fewer metres, and speeds
    read low (about 11 % on this camera)."""
    up = cal.climbs_right()
    out = []
    for t, x1, x2, y2 in boxes:
        w = x2 - x1
        try:
            across = cal.to_ground(x1 + 0.2 * w if up else x2 - 0.2 * w, y2)[1]
            out.append((t, cal.along_at((x1 + x2) / 2, across)))
        except (ValueError, ZeroDivisionError):
            continue
    return out


def measure_along(cal: Calibration, pts: list[tuple[float, float]]) -> tuple[float | None, str]:
    """Speed in mph from (time, m along the road) points; see measure()."""
    if len(pts) < MIN_SAMPLES or pts[-1][0] - pts[0][0] < MIN_SECONDS:
        return None, "short"
    if abs(max(u for _, u in pts) - min(u for _, u in pts)) < MIN_METRES:
        return None, "short"
    slope, rms = fit_speed(pts)
    mph = abs(slope) * MS_TO_MPH * cal.correction
    if rms > MAX_RMS or mph > MAX_MPH:
        return None, "noisy"
    return round(mph, 1), "ok"


class FrameClock:
    """Times frames by the stream's own timestamps, tied to the wall clock.

    Frames can arrive in bursts (a 1/30 s stream gave 10 frames in 0.1 s), so the time a
    frame is read is no good for speed. The stream's position (ms) is exact; it is anchored
    to the wall clock and re-anchored if it jumps back or drifts more than MAX_DRIFT s.
    With no usable stream time it falls back to the wall clock (source "clock").
    """

    MAX_DRIFT = 2.0

    def __init__(self):
        self._base: tuple[float, float] | None = None   # (wall, pos_s)
        self._last_pos: float | None = None
        self.source = "clock"

    def time(self, wall: float, pos_ms: float | None) -> float:
        if not pos_ms or pos_ms <= 0:
            self._base, self._last_pos, self.source = None, None, "clock"
            return wall
        pos = pos_ms / 1000
        if self._base is None or self._last_pos is None or pos <= self._last_pos:
            self._base = (wall, pos)
        t = self._base[0] + (pos - self._base[1])
        if abs(t - wall) > self.MAX_DRIFT:
            self._base, t = (wall, pos), wall
        self._last_pos, self.source = pos, "stream"
        return t


# ------------------------------------------------------------------ size and stored tracks
REFERENCE_CAR_M = 4.3   # a typical car's length (UK fleet), for the size check on the Calibrate page


def pack_track(boxes: list[tuple[float, float, float, float]]) -> dict | None:
    """A vehicle's (time, box left, box right, box bottom) per frame, compact for storage:
    times as ms after the first frame, positions as whole px."""
    if not boxes:
        return None
    t0 = boxes[0][0]
    return {"t0": round(t0, 3),
            "f": [[round((t - t0) * 1000), round(x1), round(x2), round(y2)] for t, x1, x2, y2 in boxes]}


def unpack_track(track: dict) -> list[tuple[float, float, float, float]]:
    t0 = float(track["t0"])
    return [(t0 + ms / 1000, float(x1), float(x2), float(y2)) for ms, x1, x2, y2 in track["f"]]


# ------------------------------------------------------------------ night speeds
# A headlight's centre sits about 0.65 m up a car about 1.5 m tall: this share of the car's
# height in the picture above its wheel line. The car's height there is learned by day
# (night.HeadlightBand). The dusk and dawn check on the Validation tab compares night
# speeds with day speeds either side of the switch; the night correction adjusts for it.
LIGHT_SHARE = 0.43


def night_speed(cal: Calibration | None, lights: list[list[tuple[float, float, float]]],
                car_height_at) -> tuple[float | None, str]:
    """Speed in mph of a vehicle seen only by its lights, and how it went (as measure()).

    Each light track's centre is dropped onto the car's wheel line (LIGHT_SHARE of the car's
    height at that point, car_height_at(x) px) before it is turned into metres along the
    road, as by day. The vehicle's speed is the average of its lights that give one (a car's
    headlights, side lights and reflections all move with it)."""
    if cal is None:
        return None, "uncalibrated"
    speeds, why = [], "short"
    for pts in lights:
        along = []
        for t, x, y in pts:
            try:
                along.append((t, cal.to_ground(x, y + LIGHT_SHARE * car_height_at(x))[0]))
            except ValueError:
                continue
        mph, q = measure_along(cal, along)
        if mph is not None:
            speeds.append(mph)
        elif q == "noisy":
            why = "noisy"
    if not speeds:
        return None, why
    return round(sum(speeds) / len(speeds) * cal.night_correction, 1), "ok"


def pack_night(lights: list[list[tuple[float, float, float]]]) -> dict | None:
    """A night vehicle's light tracks, compact: {"t0", "n": [[[ms, x, y], ...], ...]}."""
    if not lights or not any(lights):
        return None
    t0 = min(pts[0][0] for pts in lights if pts)
    return {"t0": round(t0, 3),
            "n": [[[round((t - t0) * 1000), round(x, 1), round(y, 1)] for t, x, y in pts] for pts in lights]}


def unpack_night(track: dict) -> list[list[tuple[float, float, float]]]:
    t0 = float(track["t0"])
    return [[(t0 + ms / 1000, float(x), float(y)) for ms, x, y in pts] for pts in track["n"]]


def _median(values: list[float]) -> float:
    v = sorted(values)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def box_length(cal: Calibration, x1: float, x2: float, y2: float) -> float:
    """A car's length (m) from its box, measured along the road.

    The box's lowest point is the near-side wheel at the lower end of the car (a fifth of
    the way in). The line along the road through it runs under both near-side wheels; the
    car's ends are where the box's left and right edges cross that line. (Measuring both
    ends at the height of the box's bottom instead cuts across the road wherever the road
    slopes in the picture, and reads cars far too short.)"""
    w = x2 - x1
    low = x1 + 0.2 * w if cal.climbs_right() else x2 - 0.2 * w
    across = cal.to_ground(low, y2)[1]
    return abs(cal.along_at(x2, across) - cal.along_at(x1, across))


def car_size(cal: Calibration | None, boxes: list[tuple[float, float, float, float]]) -> tuple[float | None, float | None]:
    """(box width in px, length in m) as medians over the frames. The length includes
    bumpers and body overhang and varies a lot between cars, so it is a rough size: good for
    checking the calibration over many cars, not for one car."""
    if not boxes:
        return None, None
    px = round(_median([x2 - x1 for _, x1, x2, _ in boxes]), 1)
    if cal is None:
        return px, None
    lengths = []
    for _, x1, x2, y2 in boxes:
        try:
            lengths.append(box_length(cal, x1, x2, y2) * cal.correction)
        except (ValueError, ZeroDivisionError):
            continue
    return px, (round(_median(lengths), 2) if lengths else None)


def assess(cal: Calibration | None, boxes: list[tuple[float, float, float, float]]) -> dict:
    """Everything worked out for one vehicle from its boxes: speed, why not, width, length."""
    mph, quality = (measure_along(cal, wheel_line_positions(cal, boxes)) if cal is not None
                    else (None, "uncalibrated"))
    px, length = car_size(cal, boxes)
    return {"speed_mph": mph, "quality": quality, "px_width": px, "length_m": length}


TYPICAL_WHEELBASE_M = 2.7   # a typical UK car (most are 2.4-2.9 m)


def wheelbase(cal: Calibration | None, wheels) -> float | None:
    """Distance along the road (m) between a car's two wheel contact points [(x, y), (x, y)]
    in frame px. They are on the road, so unlike the box length this is a true ground distance."""
    if cal is None or not wheels or len(wheels) != 2:
        return None
    try:
        a, b = (cal.to_ground(x, y)[0] for x, y in wheels)
    except ValueError:
        return None
    return round(abs(b - a) * cal.correction, 2)


def size_check(values: list[float], correction: float, reference: float = TYPICAL_WHEELBASE_M) -> dict | None:
    """How the measured wheelbases (or lengths, with reference=REFERENCE_CAR_M) compare with
    a typical car, and the correction (%) that would bring their median to the reference."""
    if len(values) < 10:
        return None
    med = _median(values)
    pct = (correction * reference / med - 1) * 100
    return {"cars": len(values), "median_m": round(med, 2), "reference_m": reference,
            "suggested_pct": round(max(-30.0, min(30.0, pct)), 1)}


# ------------------------------------------------------------------ slowing and speeding up
# ADR 0010. Each car's change of speed across the view, from a curve (not a straight line)
# fitted through the same wheel-line positions. A car is seen for only about 0.6 s, so one
# car's figure is good to only about ±3-4 mph/s, and an error in the calibration's
# perspective makes cars driving away look as if they slow down and cars coming closer as
# if they speed up. So nothing is labelled until a drive-past at a steady speed, with the
# road clear, has been picked for that direction on the Calibrate page: what that steady
# car showed is taken off every car going the same way.
MOTION_MIN_SAMPLES = 8    # clear frames needed to fit a curve
STEADY_LIMIT = 2.0        # mph/s: lifting off the accelerator loses about 1; more is braking
LINKWAY_MPH = 15.0        # mph: slow enough to be turning into or out of the Linkway
MOTIONS = ["slowing", "steady", "speeding up", "unclear"]
MOTION_NAMES = {"slowing": "Slowing", "steady": "Steady", "speeding up": "Speeding up",
                "unclear": "Unclear"}


def fit_curve(pts: list[tuple[float, float]], scale: float) -> dict | None:
    """Change of speed of a car from (time, m along the road) points, before any steady-car
    correction: {"change": mph/s (+ speeding up, - slowing), "se": its standard error,
    "mid": mph halfway, "t0", "tm", "t1": first, middle and last times}. None if too few
    points or a degenerate fit. scale turns m/s into mph (the calibration's correction)."""
    if len(pts) < MOTION_MIN_SAMPLES:
        return None
    t0, t1 = pts[0][0], pts[-1][0]
    tm = (t0 + t1) / 2
    ts = [t - tm for t, _ in pts]
    us = [u for _, u in pts]
    n = len(ts)
    s = [sum(t ** k for t in ts) for k in range(5)]
    su = [sum(u * t ** k for t, u in zip(ts, us)) for k in range(3)]
    try:
        a, b, c = _solve([[s[0], s[1], s[2]], [s[1], s[2], s[3]], [s[2], s[3], s[4]]], su)
    except (ZeroDivisionError, ValueError):
        return None
    resid = [u - (a + b * t + c * t * t) for t, u in zip(ts, us)]
    var = sum(r * r for r in resid) / max(1, n - 3)
    # Standard error of c: the scatter over the part of t² that a straight line can't explain
    mt = s[1] / n
    stt = sum((t - mt) ** 2 for t in ts)
    q = [t * t for t in ts]
    mq = sum(q) / n
    if stt <= 0:
        return None
    bq = sum((t - mt) * (x - mq) for t, x in zip(ts, q)) / stt
    sqq = sum((x - mq - bq * (t - mt)) ** 2 for t, x in zip(ts, q))
    if sqq <= 0 or b == 0:
        return None
    sign = 1 if b > 0 else -1           # which way along the road it travels
    k = MS_TO_MPH * scale
    return {"change": 2 * c * sign * k, "se": 2 * math.sqrt(var / sqq) * k, "mid": abs(b) * k,
            "t0": t0, "tm": tm, "t1": t1}


def classify(change: float, se: float) -> str:
    """slowing / speeding up only when the change is past STEADY_LIMIT and clearly on that
    side of zero; steady only when it is small and measured well enough to say so."""
    if change <= -STEADY_LIMIT and change + 2 * se < 0:
        return "slowing"
    if change >= STEADY_LIMIT and change - 2 * se > 0:
        return "speeding up"
    if abs(change) < STEADY_LIMIT and se <= STEADY_LIMIT / 2:
        return "steady"
    return "unclear"


def linkway(direction: str, motion: str | None, entry: float | None, exit_: float | None,
            parked: bool | None) -> str | None:
    """A guess, for the clear cases only: a car heading to Reading Road that slows hard and
    leaves the view slowly is probably turning into the Linkway; one heading to Basingbourne
    Park that comes into view slowly and speeds up probably came out of it. Never when a
    parked car narrowed the road (that slows everyone)."""
    if parked or entry is None or exit_ is None:
        return None
    if direction == "to_reading_road" and motion == "slowing" and exit_ <= LINKWAY_MPH:
        return "into Linkway"
    if direction == "to_basingbourne_park" and motion == "speeding up" and entry <= LINKWAY_MPH:
        return "from Linkway"
    return None


def motion_of(cal: Calibration | None, boxes: list[tuple[float, float, float, float]],
              steady: float | None, direction: str, parked: bool | None) -> dict:
    """Everything about a day vehicle's change of speed. steady is what a steady car going
    the same way showed (mph/s), or None if no drive-past has been picked yet: then only the
    raw figure is kept and the car is "unclear"."""
    out = {"change_raw": None, "change_mph_s": None, "change_se": None, "entry_mph": None,
           "exit_mph": None, "motion": None, "linkway": None}
    if cal is None:
        return out
    f = fit_curve(wheel_line_positions(cal, boxes), cal.correction)
    if f is None:
        out["motion"] = "unclear"
        return out
    out["change_raw"], out["change_se"] = round(f["change"], 2), round(f["se"], 2)
    if steady is None:
        out["motion"] = "unclear"
        return out
    change = f["change"] - steady
    half = (f["t1"] - f["t0"]) / 2
    entry, exit_ = f["mid"] - change * half, f["mid"] + change * half
    out.update(change_mph_s=round(change, 2), entry_mph=round(entry, 1), exit_mph=round(exit_, 1),
               motion=classify(change, f["se"]))
    out["linkway"] = linkway(direction, out["motion"], entry, exit_, parked)
    return out
