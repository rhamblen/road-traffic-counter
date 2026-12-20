# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). Phases map to minor versions (Phase 1 → 0.1.0).

## [Unreleased]

### Added

- **Phase 1 — counter and live page.**
  - Reads the Drive camera's UniFi Protect stream (the `rtsps://…:7441` URL as copied from
    Protect is switched to plain RTSP on 7447, which OpenCV can read).
  - YOLO11m on the GPU over the top-left of the picture, counting only cars, vans/lorries
    and buses (COCO classes 2, 7, 5). People, pets and bikes are never counted.
  - Tracking (`app/tracking.py`): a vehicle counts once, when its track ends, if its wheels
    touched the road polygon, it was seen in ≥ 3 frames and it moved ≥ 60 px. Parked cars
    and cars on the drive or pavement are left out. Direction comes from the box edges'
    movement, ignoring an edge cut off at the side of the area.
  - **Parked vehicles are never counted:** a vehicle that stands still (wheels within
    12 px) for 10 s is marked parked and left out, even if it later drives off. Its spot
    is remembered for 2 minutes, so the same car picked up again under a new track (after
    traffic passes in front of it) is parked from the start. The live view shows parked
    vehicles in grey, labelled "parked".
  - **Night counting by headlights** (`app/night.py`, ADR 0005). When the camera's picture
    is black and white (infrared) for 10 s, YOLO is switched off and the counter follows
    headlights instead: bright, moving lights in the road box plus a band 50 px above it
    (`TC_NIGHT_UP`), where headlights sit. A light that moves ≥ 60 px across is a vehicle;
    a car's headlights and their reflections on a wet road, moving together, count once.
    Colour back for 10 s switches to YOLO again. On a wet evening's 4-minute recording,
    YOLO counted 3 of 12 vehicles; the headlight counter gets all 12. The live view draws
    the raised outline and circles the lights in yellow, with "night" in the corner; the
    status line and `/health` say `day` or `night`.
  - The page asks for its script and styles by build (`?v=<commit>`), so a browser no
    longer keeps showing an old version after an update (the Stats lines were missing
    until a hard refresh).
  - Live page: a key under the picture for the red road outline, green tracked vehicles
    and grey parked vehicles, saying what makes a vehicle count.
  - Hourly table in SQLite (`/data/counts.db`): `period` (`yymmdd-hhmm-hhmm`),
    `to_reading_road`, `to_basingbourne_park`, `total`. Quiet hours get a row of zeros.
  - Live page: this hour's three counts and today's total, the counting area with the
    road outlined and vehicles boxed, today's table by hour, and CSV download by date range.
  - `GET /api/status`, `GET /api/hours`, `GET /download.csv`, `GET /live.mjpg`,
    `GET /live.jpg`. Page script in `static/app.js`.

- **Phase 2 — Stats page.**
  - New **Stats** tab with three bar charts, each switchable between Total (default), To
    Reading Road and To Basingbourne Park, with previous / next / current and a date
    picker: **daily** by hour, **weekly** Monday to Sunday in 6-hour blocks, **monthly**
    by day.
  - `GET /api/stats/day?date=YYYY-MM-DD`, `GET /api/stats/week?date=YYYY-MM-DD`,
    `GET /api/stats/month?month=YYYY-MM` (`app/stats.py`). Periods the counter wasn't
    running are gaps (`null`), not zeros.
  - Charts are plain SVG (no chart library): whole-number axis, a hover tooltip per bar,
    keyboard focus, and a table view under each chart.
  - With **Total** selected, a line per direction is drawn over the bars — red for Reading
    Road, green for Basingbourne Park — with a key, and the tooltip lists all three counts.
    Choosing one direction shows its bars in the same colour.
  - The monthly chart shades **weekends and bank holidays** in a lighter version of the
    bar colour, with both shades in the key and the holiday's name in the tooltip.
    England's bank holidays come from the `holidays` package (offline; one-off holidays
    arrive with package updates, so with a rebuild).
  - The weekly chart marks **midnight** (solid line between days) and **midday** (dotted
    line within each day), with both in the key.

### Changed

- Road outline redrawn to follow the near kerb, checked by eye on a gridded frame: corners
  (100,158) (395,70) (400,128) (100,230). The night outline follows it.

### Phase 0

- Phase 0 skeleton: FastAPI app with `/health` (reports the counter, camera stream, GPU,
  model and data folder separately, plus version and build) and a Live page, with the
  running version and commit in the footer.
- Docker image (Python 3.13, PyTorch with CUDA 12.8, the YOLO11m model baked in, runs as
  99:100) and a GitHub Actions workflow that tests, smoke-tests the image and publishes it
  to GHCR.
- `deploy/docker-compose.yml` and `.env.example` for Unraid Compose Manager on br0 with a
  static IP and a MAC per the `02:<server>:<GPUs>:<name>` scheme, the nvidia runtime and
  one GPU chosen by UUID.
- Docs: project plan, architecture, deployment, ai-context, inventory and ADRs 0001–0004.
