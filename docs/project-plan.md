# Project plan

## Status

| Phase | Version | Status |
|---|---|---|
| 0 · Repo, CI, deploy | — | ◐ image published; deploy on UR1 pending |
| 1 · Counter, live page, download | 0.1.0 | ◐ built and tested locally against the live camera |
| 2 · Stats page | 0.2.0 | ◐ built and checked locally |
| 3 · Optional extras | 0.3.0+ | ☐ |
| 4 · Daytime speed bands | 0.4.0 | ◐ built and checked locally; needs on-site calibration and drive-past checks |

☐ not started · ◐ in progress · ☑ done

## Phase 0 — Repo, CI and deployment

- **Objective:** a published image running on UR1 with the GPU, proving the camera stream,
  the GPU and the network path before trusting any counts.
- **What we build:** repo skeleton and docs; FastAPI app with `/health` and a Live page;
  Dockerfile with PyTorch (CUDA) and the model baked in; CI that tests, smoke-tests and
  publishes to GHCR; compose + `.env.example` for br0 and the nvidia runtime.
- **Prerequisites:** GitHub repo; the camera's RTSP stream enabled in Protect (Medium);
  the Nvidia Driver plugin and Compose Manager on UR1.
- **Deliverables:** `ghcr.io/rhamblen/road-traffic-counter:latest`; the stack running on br0.
- **Why:** deployment and networking (br0, MAC, GHCR visibility, GPU passthrough) are where
  these projects usually stall. Settling them first keeps Phase 1 about counting.
- **Exit criteria:** `/health` on the server shows `counter`, `camera`, `gpu`, `model` and
  `data_dir` all `ok`; the Live page shows the counting area; the footer shows the commit
  CI built.

## Phase 1 — Counter, live page and download

- **Objective:** an always-on count of vehicles passing on the road, by hour and
  direction, viewable live and downloadable.
- **What we build:**
  - RTSP reader (Protect's `rtsps://…:7441` URL switched to plain RTSP on 7447), reconnecting
    on its own.
  - YOLO11m with ByteTrack on the GPU over the road corner of the picture, every 2nd frame,
    classes car / bus / truck.
  - Tracker rules: wheels touch the road polygon; seen in ≥ 3 frames; moved ≥ 60 px;
    direction from the box edges, skipping an edge cut off at the side of the area.
  - Night: when the picture goes black and white (infrared), follow headlights in the road
    box plus a band above it instead of YOLO (ADR 0005).
  - Hourly SQLite table `period, to_reading_road, to_basingbourne_park, total`; quiet
    hours get zeros.
  - Live page (this hour's counts, today's total, counting area, today by hour), API and
    CSV download by date range.
- **Prerequisites:** Phase 0 deployed and healthy.
- **Deliverables:** `/data/counts.db` filling hour by hour; the page and download.
- **Why:** this is the core value; counting needs to run around the clock, so it belongs on
  the server, not a PC.
- **Exit criteria:** an hour's counts match a manual count of the same hour from Protect's
  recording within a few vehicles, in daylight and after dark; the download opens in Excel
  with one row per hour.

## Phase 2 — Stats page

- **Objective:** see the traffic pattern at a glance, not just the hourly table.
- **What we build:** a **Stats** tab with three bar charts, each with Total (default) / To
  Reading Road / To Basingbourne Park and previous / next / current navigation:
  - **Daily** — vehicles per hour (24 bars).
  - **Weekly** — Monday to Sunday in 6-hour blocks (00–06, 06–12, 12–18, 18–24: 28 bars).
  - **Monthly** — vehicles per day; weekends and England bank holidays in a lighter shade.

  Built from the hourly table (`app/stats.py`, `GET /api/stats/{day,week,month}`); charts
  are plain SVG drawn in `static/app.js` (no chart library). Hours the counter wasn't
  running are gaps, not zeros. Each chart has a hover tooltip and a table view.
  With Total selected, a red (Reading Road) and green (Basingbourne Park) line per
  direction is overlaid on the bars.
- **Prerequisites:** Phase 1 counting.
- **Why:** the owner asked for daily, weekly and monthly graphs by direction.
- **Exit criteria:** each chart matches the downloaded CSV for the same period; works on a
  phone.

## Phase 3 — Optional extras

- A check page of recent counted vehicles (first/middle/last frames) to spot mistakes.
- An optional second check of each counted vehicle by a vision model in Ollama.
- Counts as Home Assistant sensors.

Chosen once Phase 1 has run for a week or two.

## Phase 4 — Daytime speed bands

- **Objective:** on this 30 mph road, how many drivers go under, on and over the limit,
  in which direction, at what time of day, and whether a quiet road means faster driving.
- **What we build:**
  - **Speed per car, daylight only** (night from headlights later, once daytime figures
    are proven). Positions mapped to metres on the road surface by a perspective
    correction from four measured points (wheels' ground position, not box centre);
    speed = a line fitted through all positions; times from the stream's own frame
    timestamps, not the processing clock.
  - **Bands:** Under (< 28) · On the limit (28–33.0) · Over (> 33 – 40.0) · Excessive
    (> 40). Every measured car is in exactly one band; cars that couldn't be timed are
    counted as `unmeasured`, so the bands plus unmeasured equal the count.
  - **One record per car:** time, direction, speed, measurement quality, gap to the car in
    front. Every graph is a slice of these records, so new thresholds or questions apply
    to past data too. The hourly count table stays as it is (ADR 0006).
  - **Calibrate page** (ADR 0007): the road outline (kerb alignment) and the four speed
    points dragged onto the camera's latest picture, distances typed in, metre lines to
    check by eye, a ± % correction for drive-past results. Saved in the database and
    applied at once, so a moved camera is re-calibrated with no redeploy.
  - **Night band learned by day:** 0.7 × the median car box height at each point along the
    road, after 20 vehicles; `TC_NIGHT_UP` until then.
  - **Speed page:** daily (by hour) and weekly (by day) stacked band charts, both ways or
    either direction, with the share of each band, average and 85th-percentile speed;
    per-vehicle CSV download.
  - **Graphs, in order:** band split per day/week → by direction → by hour of day with
    traffic volume → speed against how busy the road was (cars in the surrounding
    5–10 min), with free-flowing cars (gap > ~5 s) shown separately so "can't speed in
    traffic" isn't mistaken for "chooses not to".
  - **Slowing and the Linkway** (ADR 0010): each car's change of speed across the view,
    labelled slowing / steady / speeding up / unclear, corrected per direction by picked
    steady drive-pasts; a "into Linkway" / "from Linkway" guess for clear cases; whether a
    parked car narrowed the road as it passed, and when the road was blocked; Speed page
    Road filter.
- **Prerequisites:** Phase 1 counting; four calibration points measured on site (below).
- **Not yet:** speed against how busy the road was (the gap is recorded; the chart comes
  once there is data); headlight speeds at night.
- **Calibration (on site):** a rectangle on the road surface — A, B on the near kerb and
  C, D on the far kerb, spread as wide as the view allows. Measure A–B, C–D, A–C, B–D and
  the diagonal A–D as a check; optionally a fifth point mid-way to test accuracy. Points
  must be identifiable in a frame (existing features, or temporary cones with the time
  noted).
- **Short view:** the visible stretch runs only from the fence (left) to the planter and
  bulk bags (right), so a car at 30 mph is in view for about a second. Run the detector on
  every frame (30 fps) inside the road area for speed, and clear the right-hand end of the
  view if possible.
- **Why:** expected accuracy is ±5–10 % per car with a measured calibration, ±15–25 % with
  estimated distances; hourly band counts are more trustworthy than single readings.
- **Exit criteria:** several drive-pasts each way at known speeds (cruise control / GPS)
  read within ±3 mph with no consistent bias in either direction; any bias corrected
  before band counts are trusted. The same steady drive-pasts, picked on the Calibrate page
  (road clear), set the slowing correction for each direction.

## Open decisions

| Decision | Default | Decide by |
|---|---|---|
| br0 static IP | UR1 app block, value in the server's `.env` | Before Compose Up |
| ~~MAC~~ | Decided: `02:<server>:<GPUs>:<name>` scheme (ADR 0003; value in the server's `.env`) | done |
| ~~Which GPU~~ | Decided: the RTX 3090 (shared with ollama-3090; YOLO needs ~1 GB); the RTX PRO 4000 if memory gets tight | done |
| ~~Speed at night~~ | Decided: daylight only first; headlight speeds later, flagged lower accuracy, once daytime is proven | done |
| ~~Speed: direction in the charts~~ | Decided: both ways by default, either direction from a switch | done |
| ~~Calibration in .env~~ | Decided: set on the Calibrate page, stored in the database (ADR 0007) | done |
| Linkway thresholds | Slowing/speeding up past ±2 mph/s and two standard errors; Linkway at ≤ 15 mph (ADR 0010) | After a week of corrected data: check the split by eye against the Speed page |
| Night accuracy | Decided: follow headlights at night (ADR 0005); 12 of 12 on a wet evening with street lights | Check after midnight (street lights off), a dry night, and the switch back each morning |
