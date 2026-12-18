# road-traffic-counter

Counts the cars, vans, lorries and buses passing on the road seen by a UniFi Protect
camera, by hour and direction, with a live web page and CSV download, so traffic on the
road can be measured over time.

## Features

- **Phase 1 (0.1.0):** YOLO on the GPU counts vehicles only (people, pets and parked cars
  are ignored) and which way each goes. Hourly table:
  `period, to_reading_road, to_basingbourne_park, total`, with `period` as
  `yymmdd-hhmm-hhmm`. Live page with this hour's counts, the counting area, today's table
  and a CSV download by date range.

## Stack

Python 3.12 · FastAPI · Ultralytics YOLO11 · PyTorch (CUDA 12.8) · OpenCV · SQLite ·
Docker on Unraid (nvidia runtime, br0) · GitHub Actions → GHCR.

## Layout

```
docker/            image: Dockerfile, requirements, app/
  app/config.py    settings from env
  app/counter.py   camera -> YOLO -> tracker -> store (background thread)
  app/tracking.py  counting and direction rules (pure, tested)
  app/store.py     hourly table (SQLite) and CSV
  app/main.py      web page and API
deploy/            docker-compose.yml + .env.example (all the server needs)
docs/              plan, architecture, decisions, deployment, AI context
tests/             pytest (no GPU, camera or PyTorch needed)
```

## Status

Phase 1 in progress — see [docs/project-plan.md](docs/project-plan.md). Deploying:
[docs/deployment.md](docs/deployment.md).

## Licence

MIT — see [LICENSE](LICENSE).
