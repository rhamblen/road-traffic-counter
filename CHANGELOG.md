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
  - Hourly table in SQLite (`/data/counts.db`): `period` (`yymmdd-hhmm-hhmm`),
    `to_reading_road`, `to_basingbourne_park`, `total`. Quiet hours get a row of zeros.
  - Live page: this hour's three counts and today's total, the counting area with the
    road outlined and vehicles boxed, today's table by hour, and CSV download by date range.
  - `GET /api/status`, `GET /api/hours?start=&end=`, `GET /download.csv?start=&end=`,
    `GET /live.mjpg`, `GET /live.jpg`, `GET /health`.
  - Image with PyTorch (CUDA 12.8) and the model baked in; runs as 99:100; compose on br0
    with the nvidia runtime and one GPU chosen by UUID.
  - CI: tests, image smoke test (no camera or GPU), publish to GHCR.
