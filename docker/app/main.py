"""Web app entry point: live page, hourly table, CSV download, health."""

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

from . import __version__, config, health as health_check, stats
from .counter import Counter
from .store import Store, day_key, period_of

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _Quiet(logging.Filter):
    # The health check and the live page's polling run constantly: keep them out of the log
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return not any(p in msg for p in ("/health", "/api/status", "/live.jpg"))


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
