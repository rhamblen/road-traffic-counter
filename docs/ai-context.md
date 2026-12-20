# AI context — read this first

Cold-start map for the next AI session. Dense and factual, not for end users.

## Purpose

Counts vehicles passing on the road in the top-left of the "Drive" UniFi Protect camera
(G6 Turret), by hour and direction, with a live web page and CSV download. Owner:
rhamblen. Public repo.

- **Directions:** left-to-right in the picture = towards Reading Road South
  (`to_reading_road`); right-to-left = towards Basingbourne Park (`to_basingbourne_park`).
- **Output the owner asked for:** one row per hour, `period` as `yymmdd-hhmm-hhmm`, then
  `to_reading_road`, `to_basingbourne_park`, `total`.

## How to work here

- Conventions: [../CLAUDE.md](../CLAUDE.md). Plan and status: [project-plan.md](project-plan.md).
- **Never commit real IPs, MACs, hostnames, keys or the camera stream URL.** Placeholders
  only. The Protect RTSP alias works like a password.
- **The user deploys.** Push to `main` → CI publishes to GHCR → tell the user exactly what to
  change in the server's `docker-compose.yml` / `.env` and to run Update Stack. Don't deploy
  or build on the server yourself.
- **No camera pictures in the repo** (public road: passers-by and number plates).
- No Docker on the dev PC: the image is only built and smoke-tested in CI. Run `pytest`
  locally (no torch needed). The app can be run locally against the camera with
  `TC_DATA_DIR`, `YOLO_MODEL` and `RTSP_URL` set (dev PC has an RTX 5070 Ti).

## Environment

| Thing | Where |
|---|---|
| App code | `docker/app/` (FastAPI). Entry `app.main:app`, port 8080. `counter.py` thread (OpenCV → YOLO `model.track`, ByteTrack, classes 2/5/7, conf 0.30, every frame by day, every 2nd at night; frame times from `CAP_PROP_POS_MSEC` via `speed.FrameClock`) → `tracking.py` rules (on road, ≥3 frames, ≥60 px, never still for 10 s — parked spots remembered 2 min) → `store.py` SQLite; `health.py`. Night (picture black and white for 10 s): `night.py` instead of YOLO — bright new lights (MOG2 background) in the road polygon + a band above it, learned per point from daytime car heights (`night.HeadlightBand`, 0.7 × median box height after 20 cars; `TC_NIGHT_UP` 50 px until then), followed by x, ≥ 60 px in ≥ 4 frames, overlapping same-direction lights = one vehicle (ADR 0005) |
| Pages | `/` Live, `/stats` Stats (three SVG bar charts drawn in `static/app.js`), `/speed` Speed (stacked band charts, `app/speedstats.py`), `/calibrate` Calibrate (SVG over `/frame.jpg`, draggable road outline and speed points A–D), `/validation` Validation (middle wheelbase by direction against 2.7 m, length alongside, cars only, `app/validation.py`, `GET /api/validation?period=today|7d|30d|all`). Plain JS (no framework, no chart library, no build) |
| API | `GET /api/status`, `GET /api/hours?start=&end=`, `GET /download.csv?start=&end=` (YYYY-MM-DD), `GET /api/stats/day?date=`, `/api/stats/week?date=` (week from Monday, 6-hour blocks), `/api/stats/month?month=YYYY-MM` (`app/stats.py`; unrecorded buckets are `null`; month has `offday` = weekend or England bank holiday from the `holidays` package), `GET /live.mjpg`, `GET /live.jpg`, `GET /health`, `GET /api/speed/{day,week}?date=`, `GET /download/vehicles.csv?start=&end=`, `GET /frame.jpg` (whole latest picture, memory only), `GET /api/calibration`, `PUT`/`DELETE /api/calibration/road`, `PUT`/`DELETE /api/calibration/speed`, `POST /api/calibration/preview`, `POST /api/calibration/recalculate` (re-runs `speed.assess` on every stored track), `POST /api/calibration/size-check/reset`, `PUT /api/calibration/steady` (`{add|remove: id}` / `{clear: direction}`, then recalculates all); `PUT /api/calibration/speed` takes `recalculate: true`, otherwise sets setting `size_check_since` (size check and Validation `period=since` count cars from then) |
| Data | `/data/counts.db`: `hours` (`period` PK, `to_reading_road`, `to_basingbourne_park`, `total`); `vehicles` (`ts`, `period`, `direction`, `mode`, `speed_mph`, `quality`, `gap_s`, `kind` (car / bus / van/lorry, majority of YOLO labels over the track), `px_width`, `length_m`, `track` JSON `{t0, f:[[ms,x1,x2,y2],…]}` — ADR 0006; `parked` 1/0/NULL, `change_raw`, `change_se`, `change_mph_s`, `entry_mph`, `exit_mph`, `motion`, `linkway` — ADR 0010; columns added to old databases on start); `blocked` (`start`, `end`: parked car on the road); `settings` (key → JSON: `road`, `speed_calibration`, `night_band` — ADR 0007, `steady_cars` {direction: [vehicle ids]} — ADR 0010) |
| Version | `docker/app/__init__.py` `__version__` (footer); `tests/test_version.py` checks CHANGELOG |
| Settings | env vars, read in `docker/app/config.py`: `RTSP_URL`, `TC_DATA_DIR` (/data), `YOLO_MODEL`, `TC_CROP`, `TC_ROAD`, `TC_NIGHT_UP` (50), `TC_RIGHT_NAME`, `TC_LEFT_NAME`, `TC_AUTOSTART`, `APP_BUILD` |
| Image | `ghcr.io/rhamblen/road-traffic-counter` (`:latest`, `:sha-xxxxxxx`, `:X.Y.Z`); model baked in at `/srv/models/yolo11m.pt` |
| CI | `.github/workflows/docker-publish.yml`: pytest → build → smoke test → push (amd64) |
| Server stack | UR1, Compose Manager project `road-traffic-counter`, folder `/mnt/user/appdata/road-traffic-counter/` (compose + .env + data/) |
| GPU | nvidia runtime, one GPU by UUID in `NVIDIA_GPU` (the RTX 3090, shared with ollama-3090) |

## Camera facts the counter relies on

- Protect gives `rtsps://<console>:7441/<alias>?enableSrtp`; `config.plain_rtsp` turns it into
  `rtsp://<console>:7447/<alias>`. OpenCV can't read SRTP.
- Medium channel: 1280×720, 30 fps, HEVC.
- Geometry (1280×720): `TC_CROP` default (40, 0, 470, 260); `TC_ROAD` default the
  quadrilateral (100,158) (395,70) (400,128) (100,230) between the kerbs. The road runs
  diagonally; a hedge hides the lower part of passing cars.
- Protect's own vehicle detections cover only the drive, not the road.

## Build phases

| Phase | Status | Log |
|---|---|---|
| 0 Repo, CI, deploy | ◐ | — |
| 1 Counter, live page, download | ◐ | — |
| 2 Stats page | ◐ | — |
| 3 Extras | ☐ | — |
| 4 Daytime speed bands | ◐ | — |

## Gotchas

- Speed: `app/speed.py` (homography from A, B near side / C, D far kerb + measured distances; least-squares slope of along-road metres vs stream time over clear frames, positions and lengths taken on the near-side wheel line (`wheel_line_positions`, `box_length`, ADR 0008); `short`/`noisy` give no speed). Bands < 28 · 28–33.0 · > 33–40.0 · > 40. `app/layout.py` merges page settings over `.env`; `Counter.reload()` rebuilds the tracker live. Saving a new road outline clears the learned night band. Night speeds (ADR 0009): `night.LightTracker` keeps each light's (t, x, y) and returns `NightPassed(first, sign, last, lights)`; `speed.night_speed` drops each light by `LIGHT_SHARE` (0.43) × `HeadlightBand.car_height(x)` and averages its lights; tracks stored as `{"t0","n"}` (`pack_night`); `night_correction_pct` in the speed calibration; `GET /api/validation/switches` (dusk/dawn comparison, 45 min windows); `/api/speed/day|week?mode=all|day|night`. Wheelbase: `app/wheels.py` (YOLOE prompt-free `WHEEL_MODEL`, default `/srv/models/yoloe-11s-seg-pf.pt`, on each car's most central snapshot; `speed.wheelbase`, typical 2.7 m; size check uses `store.recent_wheelbases`). Slowing (ADR 0010): `speed.fit_curve` (quadratic, change mph/s + SE), `classify` (±2 mph/s, 2 SE), `linkway` (≤ 15 mph), `motion_of`; per-direction offset from picked steady drive-pasts (`layout.steady_from`, `Layout.steady`); all "unclear" until picked. Parked: `Tracker.parked_on_road` (spot seen ≤ 5 s, wheels in road outline) → `tracking.BlockWatch` spells (start −10 s, end after 30 s clear) → `store.add_blocked`; `/api/speed/*?road=any|clear|parked`. `/api/speed/day` also returns `cars` (t = seconds since midnight, mph, dir, mode, motion, linkway, entry, exit, change, parked; timed vehicles only) and `blocked_spans` for the Speed page's car-by-car graph (`drawCars` in app.js). First real day: raw change median −9.9 mph/s to Reading Road, −3.6 to Basingbourne Park (perspective artefact suspected), per-car SE ±3–4 mph/s, tracks ~0.6 s / 6 m.

- `mac_address` must be on the br0 endpoint next to `ipv4_address`; the service-level key
  is dropped by Docker Engine ≥ 25 when an IP is pinned.
- Compose Manager: don't run `docker compose` from a shell in the stack folder; `name:` is
  pinned anyway.
- The GHCR package must be public, or the server must `docker login ghcr.io`.
- Blank `.env` values reach the app as empty strings: `config._env` treats blank as unset.
- Compose Manager folder mode: stack is `compose.yaml` + `.env` in the appdata folder; the
  UI edits them separately. MAC scheme `02:<server>:<GPU count>:<ASCII name>`, CPU-only → `00`.
- ultralytics pulls in full `opencv-python`; the Dockerfile swaps it for the headless build.
- History: a first motion-only prototype counted people and light flicker (why YOLO). Early
  direction errors came from boxes clipped at the area's edge; fixed by the edge rule.
