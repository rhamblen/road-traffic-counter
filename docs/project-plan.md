# Project plan

## Status

| Phase | Version | Status |
|---|---|---|
| 1 · Counter, live page, download | 0.1.0 | ◐ in progress |
| 2 · Accuracy and history | 0.2.0 | ☐ |

☐ not started · ◐ in progress · ☑ done

## Phase 1 — Counter, live page and download

- **Objective:** an always-on count of vehicles passing on the road, by hour and
  direction, viewable live and downloadable.
- **What we build:** RTSP reader; YOLO11m on the GPU limited to the road corner of the
  picture; tracker with the counting and direction rules; hourly SQLite table; FastAPI
  live page, API and CSV download; image with the model baked in; CI to GHCR; compose on
  br0 with the nvidia runtime.
- **Prerequisites:** the camera's RTSP stream enabled in Protect (Medium quality); the
  Nvidia Driver plugin and Compose Manager on UR1; a free br0 IP and MAC.
- **Deliverables:** `ghcr.io/rhamblen/road-traffic-counter:latest`; the stack running on UR1.
- **Why:** counting needs to run around the clock, so it belongs on the server, not a PC.
  Running YOLO frame by frame (about 10 ms a frame) is what catches a car that is in view
  for only about a second; a vision LLM in Ollama is far too slow for that.
- **Exit criteria:** `/health` shows `counter: running` and the GPU name; an hour's counts
  match a manual count of the same hour from Protect's recording within a few vehicles;
  the download opens in Excel with one row per hour.

## Phase 2 — Accuracy and history (ideas)

- **Objective:** confidence in the numbers and easier reading of trends.
- **What we build (candidates):** a check page of recent counted vehicles (first/middle/
  last frames) to spot mistakes; daily and weekly charts; an optional second check of each
  counted vehicle by a vision model in Ollama; counts as Home Assistant sensors.
- **Exit criteria:** chosen once Phase 1 has run for a week or two.

## Open decisions

- **Night accuracy.** At night only headlights and the lit part of a car are visible. The
  first evening test counted correctly, but this needs a manual check across a full
  evening and a wet night.
- **Which GPU.** The RTX 3090 by default (shared with ollama-3090); the RTX PRO 4000 is the
  alternative if memory gets tight.
