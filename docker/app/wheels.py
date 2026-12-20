"""Find a car's two near-side wheels, for its wheelbase.

A car's box includes bumpers, bonnet and roof, which sit above the road, so a length taken
from it is only rough. The tyres touch the road: the distance along the road between the
points where the front and back wheels meet it is a true ground distance, the same kind
the speed calibration is made of. Wheelbases also vary less than lengths (about 2.4 to
2.9 m; a typical UK car is about 2.7 m), so their middle value is a good check of the
calibration (ADR 0008).

The vehicle detector doesn't mark wheels, so a second model does: YOLOE "prompt-free",
which knows thousands of everyday things, wheels and tyres among them. It runs once per
car, by day, on the clearest picture of it (the one nearest the middle of the area),
enlarged so the wheels (about 25 px across) are big enough for it. A car counts only if
two wheel-sized finds sit low on it and well apart; otherwise it gets no wheelbase, which
is safer than a wrong one. In tests on this camera both wheels were found on about 60 %
of cars and every pair found was right.
"""

from __future__ import annotations

import logging
import os

log = logging.getLogger("wheels")

WHEEL_NAMES = ("wheel", "tire", "rim", "bicycle wheel", "wagon wheel")
SIZE = 640          # the car is enlarged to this width
MIN_CONF = 0.05     # the model is unsure of small wheels; the checks below do the sorting
PAD = 0.08          # room round the car's box, as a share of its width


class Snapshot:
    """The clearest picture of one car while it is tracked: the one whose box centre is
    nearest the middle of the counting area."""

    __slots__ = ("score", "image", "origin", "box")

    def __init__(self, score, image, origin, box):
        self.score, self.image, self.origin, self.box = score, image, origin, box


def snapshot(frame, box, middle_x: float):
    """A small copy of the frame round the box, with how central the box is (lower is better)."""
    x1, y1, x2, y2 = box
    w = x2 - x1
    px = PAD * w
    cx1, cy1 = int(max(0, x1 - px)), int(max(0, y1 - px))
    cx2, cy2 = int(min(frame.shape[1], x2 + px)), int(min(frame.shape[0], y2 + px))
    return Snapshot(abs((x1 + x2) / 2 - middle_x), frame[cy1:cy2, cx1:cx2].copy(), (cx1, cy1), box)


def pick_pair(finds, box):
    """From wheel finds (x centre, bottom y, width, confidence) in frame px, the near-side
    pair: wheel-sized, low on the car, the two most confident that sit well apart.
    Returns [(x, y), (x, y)] contact points, left first, or None."""
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    ok = [f for f in finds if 0.08 * w < f[2] < 0.35 * w and f[1] > y1 + 0.55 * h]
    ok.sort(key=lambda f: -f[3])
    keep = []
    for f in ok:  # one find per wheel ("wheel" and "tire" often both mark the same one)
        if all(abs(f[0] - g[0]) > 0.6 * max(f[2], g[2]) for g in keep):
            keep.append(f)
    for i in range(len(keep)):
        for j in range(i + 1, len(keep)):
            if abs(keep[i][0] - keep[j][0]) > 0.35 * w:
                a, b = sorted([keep[i], keep[j]])
                return [(round(a[0], 1), round(a[1], 1)), (round(b[0], 1), round(b[1], 1))]
    return None


class WheelFinder:
    """Loads the model on first use; if it is missing, wheels are simply never found."""

    def __init__(self, path: str):
        self.path = path
        self.model = None
        self.wanted: set[int] = set()
        self.failed = False

    def ready(self) -> bool:
        if self.model is None and not self.failed:
            if not os.path.exists(self.path):
                log.warning("wheel model %s not found: wheelbases won't be measured", self.path)
                self.failed = True
                return False
            from ultralytics import YOLO
            self.model = YOLO(self.path)
            self.wanted = {i for i, n in self.model.names.items() if n in WHEEL_NAMES}
            log.info("wheel model loaded (%d wheel classes)", len(self.wanted))
        return self.model is not None

    def find(self, snap: Snapshot):
        """The car's two near-side wheel contact points in frame px, or None."""
        if snap is None or snap.image.size == 0 or not self.ready():
            return None
        import cv2
        k = SIZE / snap.image.shape[1]
        big = cv2.resize(snap.image, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)
        res = self.model.predict(big, conf=MIN_CONF, imgsz=SIZE, verbose=False)[0]
        ox, oy = snap.origin
        finds = []
        for b, c, s in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.cls.int().tolist(),
                           res.boxes.conf.cpu().numpy()):
            if c in self.wanted:
                bx1, _, bx2, by2 = (float(v) / k for v in b)
                finds.append(((bx1 + bx2) / 2 + ox, by2 + oy, bx2 - bx1, float(s)))
        return pick_pair(finds, snap.box)
