"""Background thread: camera stream -> YOLO (day) or headlights (night) -> hourly table
and one record per vehicle (with its speed by day).

By day YOLO finds vehicles on every frame and tracking.Tracker counts them; speed.measure
gives each its speed from the stream's own frame times. When the camera switches to
infrared (a black-and-white picture), night.py follows headlights instead, because YOLO
can't see a car's shape in the dark. It also keeps the latest annotated picture of the
counting area for the live page.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime

from . import layout as layout_mod
from .config import Settings
from .store import LEFT, RIGHT, Store, period_of
from .night import LightFinder, LightTracker, ModeSwitch, is_infrared
from .speed import FrameClock, assess, motion_of, night_speed, pack_night, pack_track, wheelbase
from .wheels import WheelFinder, snapshot
from .tracking import BlockWatch, Tracker

log = logging.getLogger("counter")

VEHICLES = {2: "car", 5: "bus", 7: "van/lorry"}  # COCO classes
MIN_CONF = 0.30
# Every frame is used, day and night: a car is in view for only about a second, and speed
# needs as many positions as possible (at night the GPU detector isn't used at all).
DAY_EVERY = 1
NIGHT_EVERY = 1
GAP_LIMIT = 600.0  # s: a longer gap since the previous vehicle the same way is not recorded
BAND_SAVE_EVERY = 10  # cars between saves of the learned night band


class Counter:
    def __init__(self, settings: Settings, store: Store):
        self.s = settings
        self.store = store
        self.state = "starting"
        self.detail = ""
        self.fps = 0.0
        self.last_vehicle: dict | None = None
        self.gpu = ""
        self.mode = "day"
        self.layout = layout_mod.load(settings, store)
        self.clock_source = "clock"
        self._reload = threading.Event()
        self._frame = None
        self._jpeg: bytes | None = None
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------ public
    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="counter", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=10)

    def latest_jpeg(self) -> bytes | None:
        return self._jpeg

    def frame_jpeg(self) -> bytes | None:
        """The latest whole camera picture, for the Calibrate page. Held in memory only."""
        frame = self._frame
        if frame is None:
            return None
        import cv2

        ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        return jpg.tobytes() if ok else None

    def reload(self) -> None:
        """Settings changed on the Calibrate page: pick them up (the loop rebuilds itself)."""
        self.layout = layout_mod.load(self.s, self.store)
        self._reload.set()

    def status(self) -> dict:
        return {
            "state": self.state,
            "detail": self.detail,
            "fps": round(self.fps, 1),
            "gpu": self.gpu,
            "mode": self.mode,
            "last_vehicle": self.last_vehicle,
            "speed": "calibrated" if self.layout.calibration else "not calibrated",
            "frame_times": self.clock_source,
        }

    # ------------------------------------------------------------ worker
    def _run(self) -> None:
        try:
            self._loop()
        except Exception as e:  # keep the web page up and say what went wrong
            log.exception("counter stopped")
            self.state, self.detail = "error", str(e)

    def _open(self, cv2):
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
        while not self._stop.is_set():
            cap = cv2.VideoCapture(self.s.rtsp_url, cv2.CAP_FFMPEG)
            if cap.isOpened():
                self.state, self.detail = "running", ""
                log.info("camera stream open")
                return cap
            self.state, self.detail = "no stream", "camera stream not available, retrying"
            log.warning("camera stream not available, retrying in 10 s")
            self._stop.wait(10)
        return None

    def _loop(self) -> None:
        import cv2
        import numpy as np
        import torch
        from ultralytics import YOLO

        if not self.s.rtsp_url:
            self.state, self.detail = "error", "RTSP_URL is not set"
            return
        self.gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU (no GPU found)"
        log.info("loading %s on %s", self.s.model, self.gpu)
        model = YOLO(self.s.model)
        switch = ModeSwitch()
        lights = LightTracker()
        clock = FrameClock()
        last_pass: dict[str, float] = {}
        watch = BlockWatch()
        band_new = 0
        finder_w = WheelFinder(self.s.wheel_model)
        snaps: dict = {}     # track id -> clearest picture of that car so far

        def build():
            lay = self.layout
            log.info("road outline from %s; speed %s; night band %s",
                     lay.road_source, "calibrated" if lay.calibration else "not calibrated",
                     "learned" if lay.band.ready else f"{self.s.night_up} px (not learned yet)")
            finder = LightFinder(lay.crop, lay.road, lay.night_ups)
            return (lay, Tracker(lay.crop, lay.road), finder,
                    np.array(lay.road, np.int32), np.array(finder.zone, np.int32))

        lay, tracker, finder, road, zone = build()
        x0, y0, x1, y1 = lay.crop

        cap = self._open(cv2)
        n, current, t_fps, n_fps = 0, None, time.time(), 0
        while cap is not None and not self._stop.is_set():
            ok, frame = cap.read()
            if not ok:
                log.warning("stream dropped, reconnecting")
                cap.release()
                cap = self._open(cv2)
                continue
            now = clock.time(time.time(), cap.get(cv2.CAP_PROP_POS_MSEC))
            self.clock_source = clock.source
            self._frame = frame
            n += 1
            if n % (NIGHT_EVERY if self.mode == "night" else DAY_EVERY):
                continue
            if self._reload.is_set():
                self._reload.clear()
                if self.mode == "night":
                    lights.flush(now)
                lay, tracker, finder, road, zone = build()
                x0, y0, x1, y1 = lay.crop
                if self.mode == "night":
                    finder.reset()
            period = period_of(datetime.now())
            if period != current:
                self.store.ensure(period)  # quiet hours still get a row of zeros
                current = period

            area = frame[y0:y1, x0:x1]
            was = self.mode
            self.mode = switch.update(now, is_infrared(area))
            finished: list = []
            if self.mode != was:
                log.info("switching to %s counting", self.mode)
                if self.mode == "night":
                    # Use the latest learned band for tonight
                    self.store.set_setting(layout_mod.BAND_KEY, lay.band.to_dict())
                    band_new = 0
                    lay = self.layout = layout_mod.load(self.s, self.store)
                    finder = LightFinder(lay.crop, lay.road, lay.night_ups)
                    zone = np.array(finder.zone, np.int32)
                    finder.reset()
                else:
                    finished += lights.flush(now)

            dets = []
            if self.mode == "night":
                finished += lights.update(now, finder.find(area))
            else:
                res = model.track(area, persist=True, imgsz=640, conf=MIN_CONF,
                                  classes=list(VEHICLES), tracker="bytetrack.yaml", verbose=False)[0]
                if res.boxes.id is not None:
                    for box, tid, cls in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.id.int().tolist(),
                                             res.boxes.cls.int().tolist()):
                        bx1, by1, bx2, by2 = (float(v) for v in box)
                        dets.append((tid, bx1 + x0, by1 + y0, bx2 + x0, by2 + y0, VEHICLES.get(cls)))
            # Day tracks still open at dusk close by timeout, so always update the tracker
            finished += tracker.update(now, dets)
            # Parked cars only show by day; at night nothing is known about them
            spell = watch.update(now, self.mode == "day" and tracker.parked_on_road(now))
            if spell is not None:
                self.store.add_blocked(*spell)
                log.info("road clear again after a parked car (%.0f s)", spell[1] - spell[0])
            # Keep each car's clearest picture (box nearest the middle and clear of the
            # area's sides) for finding its wheels when it has passed
            middle = (x0 + x1) / 2
            for tid, bx1, by1, bx2, by2, _ in dets:
                if bx1 > x0 + 6 and bx2 < x1 - 6:
                    old = snaps.get(tid)
                    if old is None or abs((bx1 + bx2) / 2 - middle) < old.score:
                        snaps[tid] = snapshot(frame, (bx1, by1, bx2, by2), middle)

            for passed in finished:
                first_seen, sign = passed[0], passed[1]
                direction = RIGHT if sign > 0 else LEFT
                when = datetime.fromtimestamp(first_seen)
                self.store.add(period_of(when), direction)
                samples = getattr(passed, "samples", None)
                track, px, length, kind = None, None, None, getattr(passed, "kind", None)
                wheels, wb, parked, motion = None, None, None, None
                if samples is None:  # a night vehicle, seen by its lights
                    mid = first_seen
                    lights_seen = getattr(passed, "lights", None) or []
                    mph, quality = night_speed(lay.calibration, lights_seen,
                                               lambda x: lay.band.car_height(x, self.s.night_up))
                    track = pack_night(lights_seen)
                else:
                    r = assess(lay.calibration, passed.boxes)
                    mph, quality, px, length = r["speed_mph"], r["quality"], r["px_width"], r["length_m"]
                    track = pack_track(passed.boxes)
                    parked = watch.during(passed.first, passed.last)
                    motion = motion_of(lay.calibration, passed.boxes, (lay.steady or {}).get(direction),
                                       direction, parked)
                    snap = snaps.pop(getattr(passed, "tid", None), None)
                    if kind == "car" and snap is not None:
                        try:
                            wheels = finder_w.find(snap)
                        except Exception:  # never let the wheel check stop the counting
                            log.exception("wheel finder failed")
                        wb = wheelbase(lay.calibration, wheels)
                    mid = (passed.first + passed.last) / 2
                    lay.band.add(passed.heights)
                    band_new += 1
                    if band_new >= BAND_SAVE_EVERY:
                        self.store.set_setting(layout_mod.BAND_KEY, lay.band.to_dict())
                        band_new = 0
                prev = last_pass.get(direction)
                gap = mid - prev if prev is not None and 0 <= mid - prev <= GAP_LIMIT else None
                last_pass[direction] = mid
                self.store.add_vehicle(first_seen, direction, self.mode if samples is None else "day",
                                       mph, quality, gap, px, length, track, kind, wheels, wb, parked, motion)
                name = self.s.right_name if sign > 0 else self.s.left_name
                self.last_vehicle = {"time": when.strftime("%H:%M:%S"), "towards": name, "mph": mph,
                                     "length_m": length, "kind": kind, "wheelbase_m": wb}
                log.info("vehicle towards %s (%s)%s", name, self.mode,
                         f" {mph} mph" if mph is not None else f" [{quality}]")

            # Pictures of cars no longer tracked (not counted, or already done) aren't needed
            for tid in [k for k in snaps if k not in tracker.tracks]:
                del snaps[tid]

            # Live picture of the counting area: counting outline + current detections
            view = area.copy()
            if self.mode == "night":
                cv2.polylines(view, [zone - (x0, y0)], True, (0, 0, 255), 2)
                for lx, ly in lights.current():
                    cv2.circle(view, (int(lx - x0), int(ly - y0)), 7, (0, 255, 255), 2)
                cv2.putText(view, "night", (view.shape[1] - 52, view.shape[0] - 8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
            else:
                cv2.polylines(view, [road - (x0, y0)], True, (0, 0, 255), 2)
            parked = tracker.parked_ids()
            for tid, bx1, by1, bx2, by2, _ in dets:
                p1, p2 = (int(bx1 - x0), int(by1 - y0)), (int(bx2 - x0), int(by2 - y0))
                if tid in parked:  # grey, labelled: seen but never counted
                    cv2.rectangle(view, p1, p2, (160, 160, 160), 1)
                    cv2.putText(view, "parked", (p1[0], max(10, p1[1] - 4)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.4, (200, 200, 200), 1, cv2.LINE_AA)
                else:
                    cv2.rectangle(view, p1, p2, (0, 255, 0), 2)
            ok, jpg = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                self._jpeg = jpg.tobytes()

            n_fps += 1
            if now - t_fps >= 5:
                self.fps, t_fps, n_fps = n_fps / (now - t_fps), now, 0
        if cap is not None:
            cap.release()
