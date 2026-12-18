# Deployment (UR1)

1. In Protect: **Drive → Settings → Advanced → RTSP**, enable **Medium** and copy the URL.
2. Make the folder `/mnt/user/appdata/road-traffic-counter/` and put in it
   `deploy/docker-compose.yml` and a `.env` made from `deploy/.env.example`:
   - `RTSP_URL` — the URL from step 1, as copied.
   - `NVIDIA_GPU` — the UUID of the GPU to use (`nvidia-smi -L`).
   - `TC_IP` / `TC_MAC` — a free br0 IP outside the DHCP pool, and a locally
     administered MAC.
3. Compose Manager → **Compose Up**. The first pull is several GB (PyTorch + CUDA).
4. Check `http://<TC_IP>:8080/health`: `"counter": "running"` and the GPU name. The Live
   page should show the counting area with the road outlined in red.

**Updating:** Compose Manager → **Update Stack**. The footer shows the running version.

**If the GHCR package is private,** run `docker login ghcr.io` on UR1 first, or make the
package public in GitHub.
