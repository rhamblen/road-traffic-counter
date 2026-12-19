"""Background thread: camera stream -> YOLO (day) or headlights (night) -> hourly table.

By day YOLO finds vehicles and tracking.Tracker counts them. When the camera switches to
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

from .config import Settings
from .store import LEFT, RIGHT, Store, period_of
from .night import LightFinder, LightTracker, ModeSwitch, is_infrared
from .tracking import Tracker

log = logging.getLogger("counter")

VEHICLES = {2: "car", 5: "bus", 7: "van/lorry"}  # COCO classes
MIN_CONF = 0.30
PROCESS_EVERY = 2  # run the detector on every 2nd frame (15 fps from a 30 fps stream)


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

    def status(self) -> dict:
        return {
            "state": self.state,
            "detail": self.detail,
            "fps": round(self.fps, 1),
            "gpu": self.gpu,
            "mode": self.mode,
            "last_vehicle": self.last_vehicle,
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
        tracker = Tracker(self.s.crop, self.s.road)
        x0, y0, x1, y1 = self.s.crop
        road = np.array(self.s.road, np.int32)
        switch = ModeSwitch()
        finder = LightFinder(self.s.crop, self.s.road, self.s.night_up)
        lights = LightTracker()
        zone = np.array(finder.zone, np.int32)

        cap = self._open(cv2)
        n, current, t_fps, n_fps = 0, None, time.time(), 0
        while cap is not None and not self._stop.is_set():
            ok, frame = cap.read()
            if not ok:
                log.warning("stream dropped, reconnecting")
                cap.release()
                cap = self._open(cv2)
                continue
            n += 1
            if n % PROCESS_EVERY:
                continue
            now = time.time()
            period = period_of(datetime.now())
            if period != current:
                self.store.ensure(period)  # quiet hours still get a row of zeros
                current = period

            area = frame[y0:y1, x0:x1]
            was = self.mode
            self.mode = switch.update(now, is_infrared(area))
            finished: list[tuple[float, int]] = []
            if self.mode != was:
                log.info("switching to %s counting", self.mode)
                if self.mode == "night":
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
                    for box, tid in zip(res.boxes.xyxy.cpu().numpy(), res.boxes.id.int().tolist()):
                        bx1, by1, bx2, by2 = (float(v) for v in box)
                        dets.append((tid, bx1 + x0, by1 + y0, bx2 + x0, by2 + y0))
            # Day tracks still open at dusk close by timeout, so always update the tracker
            finished += tracker.update(now, dets)

            for first_seen, sign in finished:
                direction = RIGHT if sign > 0 else LEFT
                when = datetime.fromtimestamp(first_seen)
                self.store.add(period_of(when), direction)
                name = self.s.right_name if sign > 0 else self.s.left_name
                self.last_vehicle = {"time": when.strftime("%H:%M:%S"), "towards": name}
                log.info("vehicle towards %s (%s)", name, self.mode)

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
            for tid, bx1, by1, bx2, by2 in dets:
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
