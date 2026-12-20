"""Settings, all from environment variables (set in deploy/.env on the server)."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass


def _env(name: str, default: str = "") -> str:
    # Blank counts as unset: compose passes `NAME=` from .env as an empty string
    return os.environ.get(name, "").strip() or default


def _json(name: str, default):
    raw = _env(name)
    if not raw:
        return default
    try:
        return json.loads(raw)
    except ValueError:
        return default


def plain_rtsp(url: str) -> str:
    """UniFi Protect gives rtsps://host:7441/<alias>?enableSrtp. OpenCV's ffmpeg can't do
    SRTP, so use Protect's plain RTSP port 7447 for the same stream. Anything else is
    returned unchanged."""
    m = re.match(r"rtsps://([^:/]+):7441/([^?]+)", url)
    return f"rtsp://{m.group(1)}:7447/{m.group(2)}" if m else url


@dataclass(frozen=True)
class Settings:
    # The camera stream (RTSP). Protect's rtsps:// URL is accepted as copied from Protect.
    rtsp_url: str
    # Folder for the database (inside the container; host side chosen in compose)
    data_dir: str
    # YOLO weights. The image bakes yolo11m.pt in, so no download at run time.
    model: str
    wheel_model: str
    # Picture area given to the detector, and the road polygon (1280x720 frame coords).
    # A vehicle counts only if its wheels (box bottom-centre) touch the road polygon.
    crop: tuple[int, int, int, int]
    road: list[tuple[int, int]]
    # Night (infrared picture): headlights are followed in the road polygon plus a band
    # this many px above it, because headlights sit higher than wheels.
    night_up: int
    # Names for the two directions: vehicles moving left-to-right / right-to-left in the picture
    right_name: str
    left_name: str
    # Stamped by CI (the git commit the image was built from); blank for local runs.
    app_build: str
    # Off in tests: don't open the camera or load the model
    autostart: bool

    @property
    def db_path(self) -> str:
        return os.path.join(self.data_dir, "counts.db")


DEFAULT_CROP = (40, 0, 470, 260)
DEFAULT_ROAD = [(100, 158), (395, 70), (400, 128), (100, 230)]


def load() -> Settings:
    return Settings(
        rtsp_url=plain_rtsp(_env("RTSP_URL")),
        data_dir=_env("TC_DATA_DIR", "/data"),
        model=_env("YOLO_MODEL", "/srv/models/yolo11m.pt"),
        wheel_model=_env("WHEEL_MODEL", "/srv/models/yoloe-11s-seg-pf.pt"),
        crop=tuple(_json("TC_CROP", DEFAULT_CROP)),
        road=[tuple(p) for p in _json("TC_ROAD", DEFAULT_ROAD)],
        night_up=int(_env("TC_NIGHT_UP", "50")),
        right_name=_env("TC_RIGHT_NAME", "Reading Road"),
        left_name=_env("TC_LEFT_NAME", "Basingbourne Park"),
        app_build=_env("APP_BUILD")[:7],
        autostart=_env("TC_AUTOSTART", "1") not in ("0", "false", "no"),
    )
