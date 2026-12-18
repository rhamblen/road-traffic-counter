# Architecture

```
Protect NVR --RTSP (plain, 7447)--> road-traffic-counter (UR1, br0, GPU)
                                       |-- counter thread: OpenCV -> YOLO11m (track) -> Tracker -> Store
                                       |-- FastAPI: /  /api/status  /api/hours  /download.csv  /live.mjpg  /health
                                       `-- /data/counts.db (SQLite, one row per hour)
browser <---------- http://<TC_IP>:8080 ---------'
```

## Principles

- **Count only what is clearly traffic.** Only vehicle classes; only tracks whose wheels
  touch the road; only tracks that travel. Better to miss an odd vehicle than to count
  people, pets or the parked cars on the drive.
- **Store only what the user asked for.** Three counts per hour. No pictures or number
  plates are kept: the live view is in memory only.
- **One process, no queue.** One camera, one GPU, a thread and a web server in one
  container. Restarting it loses at most the vehicles in view at that moment.

## Trade-offs

- **YOLO vs a vision LLM (Ollama).** YOLO runs every 2nd frame (15 fps) in ~10 ms and
  gives boxes that can be tracked for direction. A vision LLM takes seconds per image and
  gives no positions. An LLM could later double-check counted vehicles (Phase 2).
- **Plain RTSP (7447) vs RTSPS (7441).** OpenCV's ffmpeg build can't do SRTP. The plain
  stream stays on the LAN.
- **Detector area vs road polygon.** The detector sees a larger area so whole vehicles fit;
  counting uses only the wheels' position, which is what separates road from pavement.
- **Direction from box edges.** A car half hidden by the hedge or cut off at the side of
  the area changes box size. Edges at the side of the area are skipped; the other edge
  still moves the right way.
- **Image size.** PyTorch with CUDA makes the image several GB. ONNX Runtime would be
  smaller but adds an export step; not worth it for one container.
