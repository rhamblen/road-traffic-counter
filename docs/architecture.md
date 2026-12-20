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
- **Store only what the owner asked for.** Three counts per hour, and one short record per
  vehicle (time, direction, speed, gap). No pictures or number plates are kept (ADR 0004,
  0006).
- **Calibrate on the page, not in config.** The road outline and speed calibration are set
  on the camera picture in the browser and stored in the database (ADR 0007).
- **One process, no queue.** One camera, one GPU, a thread and a web server in one
  container. A restart loses at most the vehicles in view at that moment.
- **The server holds config, not code.** The image comes from GHCR; the server has only
  `docker-compose.yml` and `.env` (ADR 0002).
- **Health tells you which link is broken.** `/health` reports the counter, camera, GPU,
  model and data folder on their own and always answers.

## Key trade-offs

| Choice | Alternative | Why |
|---|---|---|
| YOLO11m + ByteTrack on the GPU | A vision LLM in Ollama | A vehicle is in view for about a second; YOLO runs on every frame by day (30 fps) in ~10 ms and gives boxes to track for direction. An LLM takes seconds per image and gives no positions (ADR 0001) |
| Plain RTSP (7447) | RTSPS (7441) | OpenCV's ffmpeg can't do SRTP; the plain stream stays on the LAN |
| Detector area larger than the road | Detect on the road only | Whole vehicles fit in the area; counting uses only the wheels' position, which is what separates road from pavement |
| Parked = still for 10 s, never counted | Count anything that eventually moves | A car parked opposite or on a drive can jump or swap track ids when traffic passes in front; the owner chose to exclude anything static for 10 s, so a car that waits that long and drives off isn't counted either |
| Headlights at night, not YOLO | YOLO at a lower confidence | In infrared the road is barely lit and a car is just headlights; YOLO found 3–4 of 12 at any confidence. Lights can't tell a car from a lit bicycle, which the owner accepted (ADR 0005) |
| Direction from box edges | Box centre | A car half hidden by the hedge or cut off at the side changes box size; edges at the side of the area are skipped |
| Hourly table plus per-vehicle rows (no pictures) | Hourly band counts only | New speed questions apply to past data; still nothing identifies a vehicle (ADR 0004, 0006) |
| Speed from a homography of 4 measured road points, fitted over the stream's frame times | Two timing lines; wall-clock times | Uses every frame a car is in view; frames arrive in bursts, so the read time is no good for speed |
| Every frame by day (30 fps), every 2nd at night | Every 2nd frame always | The visible stretch is short, about a second at 30 mph; more positions per car means a steadier speed. Night tuning (ADR 0005) assumes 15 fps |
| PyTorch + CUDA in the image | ONNX Runtime | Several GB bigger, but no export step; one container |
| br0 static IP + fixed MAC | Published port on the host | Matches the rest of the estate; one named client in UniFi (ADR 0003) |
