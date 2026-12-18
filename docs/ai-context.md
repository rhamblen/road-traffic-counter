# AI context (cold start)

- **What:** counts vehicles passing on the road in the top-left of the "Drive" UniFi
  Protect camera (G6 Turret), by hour and direction. Owner's home; road runs diagonally
  across the top-left, behind the drive and a hedge.
- **Directions:** left-to-right in the picture = towards Reading Road South
  (`to_reading_road`); right-to-left = towards Basingbourne Park (`to_basingbourne_park`).
- **Output the owner asked for:** one row per hour, `period` as `yymmdd-hhmm-hhmm`, then
  `to_reading_road`, `to_basingbourne_park`, `total`. Live web page with download.
- **Runs on:** UR1 (Unraid; RTX PRO 4000 Blackwell + RTX 3090; ollama-3090 shares the
  3090). Stack folder `/mnt/user/appdata/road-traffic-counter/`. Owner deploys via Compose
  Manager; CI publishes to GHCR (see CLAUDE.md).
- **Stream:** Protect gives `rtsps://<nvr>:7441/<alias>?enableSrtp`; `config.plain_rtsp`
  turns it into `rtsp://<nvr>:7447/<alias>` (Medium channel, 1280×720, 30 fps, HEVC).
- **Geometry (1280×720):** `TC_CROP` default (40, 0, 470, 260); `TC_ROAD` default the
  quadrilateral (100,158) (395,76) (400,146) (100,206) between the two kerbs.
- **Code map:** `counter.py` (thread, YOLO `model.track` with ByteTrack, classes 2/5/7,
  conf 0.30, every 2nd frame) → `tracking.py` (rules: on road, ≥3 frames, ≥60 px; direction
  from edges) → `store.py` (SQLite `hours`). `main.py` serves page/API.
- **Tests:** `pytest` from the repo root; no torch needed (`TC_AUTOSTART=0`).
- **History:** prototyped as a single script on the owner's PC (RTX 5070 Ti); a first
  motion-only version counted people and light flicker, which is why YOLO is used. Early
  direction errors came from boxes clipped at the area's edge; fixed by the edge rule.
