# road-traffic-counter

**Counts the cars, vans, lorries and buses passing on the road seen by a UniFi Protect
camera — by hour and by direction — with a live web page and a CSV download.**

Built to measure traffic on the road outside over time: towards Reading Road, towards
Basingbourne Park, and the total, one row per hour. People, pets and the parked cars on
the drive are never counted.

## What it does

| Phase | Feature | Status |
|---|---|---|
| 0 | Repo, CI-published image, `/health`, deployed on UR1 | ◐ |
| 1 | YOLO on the GPU counts vehicles on the road by direction into an hourly table (headlights followed at night); live page with this hour's counts, the counting area and today's table; CSV download by date range | ◐ |
| 2 | Stats tab: daily (by hour), weekly (6-hour blocks, Monday–Sunday) and monthly (by day) bar charts, total or either direction | ◐ |
| 3 | Optional: accuracy check page, Home Assistant sensors | ☐ |
| 4 | Daytime speed of each vehicle in bands (under 28 · 28–33 · 33–40 · over 40 mph) by hour and direction; Calibrate page for the road outline and four measured points; night band learned from daytime car sizes; each car slowing / steady / speeding up, a Linkway guess, and whether a parked car narrowed the road | ◐ |

The full roadmap is in [docs/project-plan.md](docs/project-plan.md).

## How it works

```
Protect camera ──RTSP──► counter: YOLO11m (GPU) ──► tracker ──► hourly table (SQLite)
                              │                   wheels on the road?        │
                              ▼                   moved? which way?          ▼
Browser ──► Live: this hour · counting area · today by hour · CSV download
            Stats: daily · weekly · monthly bar charts, total or by direction
            Speed: speed bands by hour / day · per-vehicle CSV
            Calibrate: drag the road outline and the 4 measured points onto the picture
            Validation: average measured car length by direction, against a typical car
```

- **Vehicles only** — YOLO's car, bus and truck classes; people, pets and bikes are
  ignored.
- **Road only** — a vehicle counts only if its wheels touch the road, so the pavement and
  the drive are left out.
- **Direction** — from the way the vehicle's box moves across the picture.
- **Hourly table** — `period, to_reading_road, to_basingbourne_park, total`, with `period`
  as `yymmdd-hhmm-hhmm`.

More in [docs/architecture.md](docs/architecture.md).

## Stack

Python 3.13 · FastAPI · Jinja2 · Ultralytics YOLO11 · PyTorch (CUDA 12.8) · OpenCV ·
SQLite · Docker, published to GHCR by GitHub Actions · deployed with Unraid's Compose
Manager (nvidia runtime, br0).

## Install (Unraid)

The server needs only two files, [`deploy/docker-compose.yml`](deploy/docker-compose.yml)
and a `.env` made from [`deploy/.env.example`](deploy/.env.example). Put both in
`/mnt/user/appdata/road-traffic-counter/`, then **Compose Up** in Compose Manager. Update
later with **Update Stack**. Step by step: [docs/deployment.md](docs/deployment.md).

## Repo layout

```
docker/            image: Dockerfile + app/ (FastAPI, counter, templates, static)
deploy/            docker-compose.yml + .env.example — all the server needs
tests/             pytest suite (gates the image publish; no GPU or camera needed)
docs/              plan, architecture, deployment, ai-context, decisions/, phases/
.github/workflows/ build, smoke-test and publish to GHCR
```

## Status

Phase 0 and Phase 1 built and tested against the live camera; deploying to UR1 next. See
[CHANGELOG.md](CHANGELOG.md).

## Licence

MIT — see [LICENSE](LICENSE).
