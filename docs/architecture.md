# Architecture

## Topology

```
┌──────── UniFi Protect (console) ────────┐        ┌──────────── server UR1 (Unraid) ─────────────┐
│ Drive camera (G6 Turret)                 │        │ road-traffic-counter  (br0 IP, one GPU)       │
│ Medium channel 1280×720 30 fps ── RTSP ──┼───────►│   counter thread: OpenCV → YOLO11m (track)    │
│ (plain RTSP :7447)                       │        │     → Tracker (rules) → Store                 │
└──────────────────────────────────────────┘        │   web :8080  Live · API · CSV · /health       │
                                                    │   /data/counts.db (SQLite, one row per hour)  │
                     browser ── http://<ip>:8080 ──►└───────────────────────────────────────────────┘
```

The live view on the page is the counting area as the counter sees it, served from the
container's memory; it is never saved.

## Design principles

- **Count only what is clearly traffic.** Only vehicle classes; only tracks whose wheels
  touch the road; only tracks that travel. Better to miss an odd vehicle than to count
  people, pets or the parked cars on the drive.
- **Store only what the owner asked for.** Three counts per hour. No pictures or number
  plates are kept (ADR 0004).
- **One process, no queue.** One camera, one GPU, a thread and a web server in one
  container. A restart loses at most the vehicles in view at that moment.
- **The server holds config, not code.** The image comes from GHCR; the server has only
  `docker-compose.yml` and `.env` (ADR 0002).
- **Health tells you which link is broken.** `/health` reports the counter, camera, GPU,
  model and data folder on their own and always answers.

## Key trade-offs

| Choice | Alternative | Why |
|---|---|---|
| YOLO11m + ByteTrack on the GPU | A vision LLM in Ollama | A vehicle is in view for about a second; YOLO runs every 2nd frame (15 fps) in ~10 ms and gives boxes to track for direction. An LLM takes seconds per image and gives no positions (ADR 0001) |
| Plain RTSP (7447) | RTSPS (7441) | OpenCV's ffmpeg can't do SRTP; the plain stream stays on the LAN |
| Detector area larger than the road | Detect on the road only | Whole vehicles fit in the area; counting uses only the wheels' position, which is what separates road from pavement |
| Parked = still for 10 s, never counted | Count anything that eventually moves | A car parked opposite or on a drive can jump or swap track ids when traffic passes in front; the owner chose to exclude anything static for 10 s, so a car that waits that long and drives off isn't counted either |
| Headlights at night, not YOLO | YOLO at a lower confidence | In infrared the road is barely lit and a car is just headlights; YOLO found 3–4 of 12 at any confidence. Lights can't tell a car from a lit bicycle, which the owner accepted (ADR 0005) |
| Direction from box edges | Box centre | A car half hidden by the hedge or cut off at the side changes box size; edges at the side of the area are skipped |
| Hourly table only | Per-vehicle log with pictures | It's what was asked for; nothing personal is stored (ADR 0004) |
| PyTorch + CUDA in the image | ONNX Runtime | Several GB bigger, but no export step; one container |
| br0 static IP + fixed MAC | Published port on the host | Matches the rest of the estate; one named client in UniFi (ADR 0003) |
