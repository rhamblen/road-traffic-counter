# Inventory (starting state)

- **Camera:** UniFi Protect "Drive", G6 Turret, 4K main channel; Medium RTSP channel
  1280×720 at 30 fps (HEVC). Protect's own vehicle detection only sees the drive, not the
  road, so it can't be used for counting.
- **NVR:** the UniFi console; RTSPS on 7441, plain RTSP on 7447.
- **Server:** UR1, Unraid with the Nvidia Driver plugin and Compose Manager. GPUs: RTX PRO
  4000 Blackwell, RTX 3090. Other GPU users: Ollama, ComfyUI, text-generation-webui.
- **Network:** containers on br0 (macvlan) with static IPs and fixed MACs.
- **Time zone:** Europe/London.
