# Inventory — starting state the build assumes

Real addresses are deliberately not recorded here (public repo); they live in the server's
`.env`.

| Item | Assumed state |
|---|---|
| Camera | UniFi Protect "Drive", G6 Turret; Medium RTSP channel 1280×720 at 30 fps (HEVC); the road is in the top-left corner, running diagonally behind a hedge |
| Protect | UniFi console; RTSPS on 7441, plain RTSP on 7447 for the same alias. Its own vehicle detection only covers the drive, so it can't count road traffic |
| Server | UR1: Unraid with the Nvidia Driver plugin and the Compose Manager plugin, Compose ≥ 2.27, br0 macvlan network, appdata owned by `nobody:users` (99:100) |
| GPUs | RTX PRO 4000 Blackwell and RTX 3090; other users Ollama, ComfyUI, text-generation-webui |
| Network | Containers on br0 with static IPs and fixed MACs (`02:<server>:<GPUs>:<name>`) |
| Registry | GHCR under `rhamblen`, images built by GitHub Actions |
| Time zone | Europe/London |
