# Project plan

## Status

| Phase | Version | Status |
|---|---|---|
| 0 · Repo, CI, deploy | — | ◐ image published; deploy on UR1 pending |
| 1 · Counter, live page, download | 0.1.0 | ◐ built and tested locally against the live camera |
| 2 · Stats page | 0.2.0 | ◐ built and checked locally |
| 3 · Optional extras | 0.3.0+ | ☐ |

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

## Open decisions

| Decision | Default | Decide by |
|---|---|---|
| br0 static IP | UR1 app block, value in the server's `.env` | Before Compose Up |
| ~~MAC~~ | Decided: `02:<server>:<GPUs>:<name>` scheme (ADR 0003; value in the server's `.env`) | done |
| ~~Which GPU~~ | Decided: the RTX 3090 (shared with ollama-3090; YOLO needs ~1 GB); the RTX PRO 4000 if memory gets tight | done |
| Night accuracy | Decided: follow headlights at night (ADR 0005); 12 of 12 on a wet evening with street lights | Check after midnight (street lights off), a dry night, and the switch back each morning |
