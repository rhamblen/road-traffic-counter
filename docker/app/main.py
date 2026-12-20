"""Web app entry point: live page, stats, speed, calibration, CSV downloads, health."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import __version__, config, health as health_check, layout, speedstats, stats, validation
from .counter import Counter
from .speed import (BAND_NAMES, Calibration, assess, motion_of, night_speed, size_check, unpack_night, unpack_track,
                    wheelbase)
from .store import Store, day_key, period_of

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _Quiet(logging.Filter):
    # The health check and the live page's polling run constantly: keep them out of the log
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return not any(p in msg for p in ("/health", "/api/status", "/live.jpg", "/frame.jpg"))


logging.getLogger("uvicorn.access").addFilter(_Quiet())

HERE = Path(__file__).parent
settings = config.load()


@asynccontextmanager
async def lifespan(app: FastAPI):
    os.makedirs(settings.data_dir, exist_ok=True)
    store = Store(settings.db_path)
    counter = Counter(settings, store)
    app.state.store, app.state.counter = store, counter
    if settings.autostart:
        counter.start()
    else:
        counter.state = "off"
    yield
    counter.stop()
    store.close()


app = FastAPI(title="Road traffic counter", version=__version__, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals.update(
    app_version=__version__,
    app_build=settings.app_build,
    right_name=settings.right_name,
    left_name=settings.left_name,
)


def _day(value: str | None, name: str) -> str | None:
    if not value:
        return None
    try:
        return day_key(value)
    except ValueError:
        raise HTTPException(400, f"{name} must be a date as YYYY-MM-DD") from None


@app.get("/health")
async def health(request: Request) -> dict:
    return health_check.check(settings, request.app.state.counter)


@app.get("/", response_class=HTMLResponse)
async def live(request: Request):
    return templates.TemplateResponse(request, "live.html", {"active": "live"})


@app.get("/stats", response_class=HTMLResponse)
async def stats_page(request: Request):
    return templates.TemplateResponse(request, "stats.html", {"active": "stats"})


@app.get("/speed", response_class=HTMLResponse)
async def speed_page(request: Request):
    return templates.TemplateResponse(request, "speed.html", {"active": "speed", "band_names": BAND_NAMES})


@app.get("/validation", response_class=HTMLResponse)
async def validation_page(request: Request):
    return templates.TemplateResponse(request, "validation.html", {"active": "validation"})


@app.get("/api/validation")
async def api_validation(request: Request, period: str = "7d") -> dict:
    try:
        return validation.build(request.app.state.store, period, since=_size_since(request))
    except ValueError:
        raise HTTPException(400, "period must be since, today, 7d, 30d or all") from None


@app.get("/api/validation/switches")
async def api_switches(request: Request) -> dict:
    """Night speeds against day speeds either side of each dusk and dawn switch."""
    cal = request.app.state.counter.layout.calibration
    return validation.switches(request.app.state.store, cal.night_correction if cal else 1.0)


@app.get("/calibrate", response_class=HTMLResponse)
async def calibrate_page(request: Request):
    return templates.TemplateResponse(request, "calibrate.html", {"active": "calibrate"})


def _parse(fn, value: str | None, fmt: str):
    try:
        return fn(value)
    except ValueError:
        raise HTTPException(400, f"date must be {fmt}") from None


@app.get("/api/stats/day")
async def api_stats_day(request: Request, date: str | None = None) -> dict:
    return stats.day(request.app.state.store, _parse(stats.parse_day, date, "YYYY-MM-DD"))


@app.get("/api/stats/week")
async def api_stats_week(request: Request, date: str | None = None) -> dict:
    return stats.week(request.app.state.store, _parse(stats.parse_day, date, "YYYY-MM-DD"))


@app.get("/api/stats/month")
async def api_stats_month(request: Request, month: str | None = None) -> dict:
    return stats.month(request.app.state.store, _parse(stats.parse_month, month, "YYYY-MM"))


def _calibrated(request: Request) -> bool:
    return request.app.state.counter.layout.calibration is not None


def _mode(mode: str) -> str:
    if mode not in speedstats.MODES:
        raise HTTPException(400, "mode must be all, day or night")
    return mode


def _road(road: str) -> str:
    if road not in speedstats.ROADS:
        raise HTTPException(400, "road must be any, clear or parked")
    return road


@app.get("/api/speed/day")
async def api_speed_day(request: Request, date: str | None = None, mode: str = "all", road: str = "any") -> dict:
    return speedstats.day(request.app.state.store, _parse(stats.parse_day, date, "YYYY-MM-DD"),
                          _calibrated(request), _mode(mode), _road(road))


@app.get("/api/speed/week")
async def api_speed_week(request: Request, date: str | None = None, mode: str = "all", road: str = "any") -> dict:
    return speedstats.week(request.app.state.store, _parse(stats.parse_day, date, "YYYY-MM-DD"),
                           _calibrated(request), _mode(mode), _road(road))


def _size_since(request: Request) -> float | None:
    return request.app.state.store.get_setting(layout.SIZE_SINCE_KEY)


def _since_text(ts: float | None) -> str | None:
    return datetime.fromtimestamp(ts).strftime("%d %b %H:%M") if ts else None


def _calibration_view(request: Request) -> dict:
    lay = request.app.state.counter.layout
    cal = lay.calibration
    return {
        "road": lay.road,
        "road_source": lay.road_source,
        "road_default": settings.road,
        "crop": lay.crop,
        "crop_env": settings.crop,
        "speed": lay.calibration_raw,
        "speed_error": lay.calibration_error,
        "calibrated": cal is not None,
        "check": cal.check if cal else None,
        "ticks": cal.ticks() if cal else [],
        "size_check": size_check(request.app.state.store.recent_wheelbases(since=_size_since(request)),
                                 cal.correction) if cal else None,
        "size_since": _since_text(_size_since(request)),
        "steady": {d: {"mph_s": None if lay.steady is None or lay.steady.get(d) is None else round(lay.steady[d], 2),
                       "cars": [{**c, "time": _clock(request, c["id"])} for c in (lay.steady_cars or {}).get(d, [])]}
                   for d in layout.DIRECTIONS},
        "recent": [{**v, "time": datetime.fromtimestamp(v["ts"]).strftime("%d %b %H:%M:%S")}
                   for v in request.app.state.store.recent_day_vehicles()],
        "night_band": {
            "learned": lay.band.ready,
            "cars": lay.band.cars,
            "ups": lay.night_ups,
            "fallback": settings.night_up,
        },
    }


def _clock(request: Request, vid: int) -> str | None:
    ts = request.app.state.store.vehicle_time(vid)
    return datetime.fromtimestamp(ts).strftime("%d %b %H:%M:%S") if ts else None


def _changed(request: Request) -> dict:
    request.app.state.counter.reload()
    return _calibration_view(request)


@app.get("/api/calibration")
async def api_calibration(request: Request) -> dict:
    return _calibration_view(request)


@app.put("/api/calibration/road")
async def api_set_road(request: Request) -> dict:
    body = await request.json()
    try:
        road = layout.check_road(body.get("road") if isinstance(body, dict) else None)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    store: Store = request.app.state.store
    if [list(p) for p in road] != store.get_setting(layout.ROAD_KEY):
        store.set_setting(layout.ROAD_KEY, [list(p) for p in road])
        # A new outline usually means the camera moved: car sizes must be learned again
        store.set_setting(layout.BAND_KEY, None)
    return _changed(request)


@app.delete("/api/calibration/road")
async def api_reset_road(request: Request) -> dict:
    store: Store = request.app.state.store
    store.set_setting(layout.ROAD_KEY, None)
    store.set_setting(layout.BAND_KEY, None)
    return _changed(request)


async def _speed_body(request: Request) -> tuple[dict, Calibration]:
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "expected the points and distances")
    keep = {k: body.get(k) for k in ("points", "ab", "cd", "ac", "bd", "ad", "correction_pct",
                                     "night_correction_pct")}
    try:
        return keep, Calibration.from_dict(keep)
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, str(e) or "incomplete calibration") from None


@app.post("/api/calibration/preview")
async def api_preview_speed(request: Request) -> dict:
    """Metre lines and the check for points not yet saved, to judge them by eye."""
    _, cal = await _speed_body(request)
    return {"ticks": cal.ticks(), "check": cal.check}


async def _recalculate(request: Request) -> int:
    lay = request.app.state.counter.layout
    cal = lay.calibration

    def work(track, wheels, direction, parked):
        if "n" in track:  # a night vehicle: its light tracks
            mph, quality = night_speed(cal, unpack_night(track), lambda x: lay.band.car_height(x, settings.night_up))
            return {"speed_mph": mph, "quality": quality, "length_m": None, "wheelbase_m": None}
        boxes = unpack_track(track)
        return {**assess(cal, boxes), "wheelbase_m": wheelbase(cal, wheels),
                **motion_of(cal, boxes, (lay.steady or {}).get(direction), direction, parked)}

    return await asyncio.to_thread(request.app.state.store.recalculate, work)


@app.put("/api/calibration/speed")
async def api_set_speed(request: Request) -> dict:
    """Save new speed points. With "recalculate": true every stored track is worked out again
    with them; otherwise the car-size check starts again from now, since lengths measured
    with the old values no longer compare."""
    keep, _ = await _speed_body(request)
    recalc = bool((await request.json()).get("recalculate"))
    store: Store = request.app.state.store
    store.set_setting(layout.SPEED_KEY, keep)
    request.app.state.counter.reload()
    n = None
    if recalc:
        n = await _recalculate(request)
    else:
        store.set_setting(layout.SIZE_SINCE_KEY, datetime.now().timestamp())
    return {"recalculated": n, **_calibration_view(request)}


@app.post("/api/calibration/size-check/reset")
async def api_reset_size_check(request: Request) -> dict:
    """Start the car-size check again: only cars passing from now on count."""
    request.app.state.store.set_setting(layout.SIZE_SINCE_KEY, datetime.now().timestamp())
    return _calibration_view(request)


@app.delete("/api/calibration/speed")
async def api_reset_speed(request: Request) -> dict:
    request.app.state.store.set_setting(layout.SPEED_KEY, None)
    return _changed(request)


@app.put("/api/calibration/steady")
async def api_set_steady(request: Request) -> dict:
    """Pick or drop drive-pasts at a steady speed: {"add": id} or {"remove": id}, or
    {"clear": direction}. Every stored vehicle is then recalculated, since its slowing or
    speeding up is measured against them (ADR 0010)."""
    body = await request.json()
    if not isinstance(body, dict):
        raise HTTPException(400, "expected add, remove or clear")
    store: Store = request.app.state.store
    picked = {d: list(v) for d, v in (store.get_setting(layout.STEADY_KEY) or {}).items()}
    if "add" in body:
        found = store.day_tracks([body["add"]])
        if not found:
            raise HTTPException(400, "that vehicle has no daytime track")
        vid, direction, _ = found[0]
        if vid not in picked.setdefault(direction, []):
            picked[direction].append(vid)
    elif "remove" in body:
        for d in picked:
            picked[d] = [i for i in picked[d] if i != body["remove"]]
    elif body.get("clear") in layout.DIRECTIONS:
        picked[body["clear"]] = []
    else:
        raise HTTPException(400, "expected add, remove or clear")
    store.set_setting(layout.STEADY_KEY, {d: v for d, v in picked.items() if v} or None)
    request.app.state.counter.reload()
    n = await _recalculate(request)
    return {"recalculated": n, **_calibration_view(request)}


@app.post("/api/calibration/recalculate")
async def api_recalculate(request: Request) -> dict:
    """Work out every stored vehicle's speed and length again with the saved calibration."""
    n = await _recalculate(request)
    return {"recalculated": n, **_calibration_view(request)}


@app.get("/frame.jpg")
async def frame_jpg(request: Request):
    jpg = await asyncio.to_thread(request.app.state.counter.frame_jpeg)
    if jpg is None:
        raise HTTPException(404, "no picture yet")
    return Response(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/download/vehicles.csv")
async def download_vehicles(request: Request, start: str | None = None, end: str | None = None):
    first, last = _day(start, "start"), _day(end, "end")
    body = request.app.state.store.vehicles_csv(first, last)
    name = "traffic-vehicles" + (f"_{first or 'start'}-{last or 'now'}" if (first or last) else "") + ".csv"
    return Response(body, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/status")
async def api_status(request: Request) -> dict:
    store: Store = request.app.state.store
    now = datetime.now()
    today = store.rows(day_key(now), day_key(now))
    current = next((r for r in today if r["period"] == period_of(now)), None)
    return {
        "counter": request.app.state.counter.status(),
        "current": current,
        "today": today,
        "today_total": sum(r["total"] for r in today),
    }


@app.get("/api/hours")
async def api_hours(request: Request, start: str | None = None, end: str | None = None) -> list[dict]:
    return request.app.state.store.rows(_day(start, "start"), _day(end, "end"))


@app.get("/download.csv")
async def download(request: Request, start: str | None = None, end: str | None = None):
    first, last = _day(start, "start"), _day(end, "end")
    body = request.app.state.store.csv(first, last)
    name = "traffic-counts" + (f"_{first or 'start'}-{last or 'now'}" if (first or last) else "") + ".csv"
    return Response(body, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/live.jpg")
async def live_jpg(request: Request):
    jpg = request.app.state.counter.latest_jpeg()
    if jpg is None:
        raise HTTPException(404, "no picture yet")
    return Response(jpg, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@app.get("/live.mjpg")
async def live_mjpg(request: Request):
    counter: Counter = request.app.state.counter

    async def frames():
        while not await request.is_disconnected():
            jpg = counter.latest_jpeg()
            if jpg:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n"
            await asyncio.sleep(0.2)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")
