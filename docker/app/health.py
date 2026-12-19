"""Health checks. Each part is reported separately and never fails the server itself, so
/health always answers and shows exactly which link is broken."""

from __future__ import annotations

import os

from . import __version__
from .config import Settings

# Counter states that mean the camera is being read
_STREAM_OK = {"running"}


def _counter(c) -> dict:
    st = c.status()
    ok = st["state"] == "running"
    return {"status": "ok" if ok else st["state"], **{k: v for k, v in st.items() if k != "state"}}


def _camera(s: Settings, c) -> dict:
    if not s.rtsp_url:
        return {"status": "not set", "error": "RTSP_URL is not set"}
    if c.state in _STREAM_OK:
        return {"status": "ok", "fps": round(c.fps, 1)}
    if c.state == "starting":
        return {"status": "starting"}
    return {"status": "unreachable" if c.state == "no stream" else c.state, "error": c.detail or None}


def _gpu(c) -> dict:
    if not c.gpu:
        return {"status": "unknown"}  # not loaded yet (or the counter is off)
    if c.gpu.startswith("CPU"):
        return {"status": "missing", "device": c.gpu}
    return {"status": "ok", "device": c.gpu}


def _model(s: Settings) -> dict:
    if not os.path.isfile(s.model):
        return {"status": "missing", "path": s.model}
    return {"status": "ok", "path": s.model}


def _writable(path: str) -> dict:
    if not os.path.isdir(path):
        return {"status": "missing", "path": path}
    if not os.access(path, os.W_OK):
        return {"status": "read-only", "path": path}
    return {"status": "ok", "path": path}


def check(s: Settings, counter) -> dict:
    return {
        "server": "ok",
        "version": __version__,
        "build": s.app_build or None,
        "counter": _counter(counter),
        "camera": _camera(s, counter),
        "gpu": _gpu(counter),
        "model": _model(s),
        "data_dir": _writable(s.data_dir),
    }
