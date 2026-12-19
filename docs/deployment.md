# Deployment

Runs as a published image from GHCR, with Unraid's Compose Manager on UR1. Nothing is
built on the server. Why: [ADR 0002](decisions/0002-ci-built-images-compose-deploy.md).

## First install

1. **Make the GHCR package public** (once, after the first CI build): GitHub → the repo →
   Packages → `road-traffic-counter` → Package settings → Change visibility → Public.
   Otherwise the server needs `docker login ghcr.io` first.
2. **Create the folders** on the server:

   ```bash
   mkdir -p /mnt/user/appdata/road-traffic-counter/data
   chown -R 99:100 /mnt/user/appdata/road-traffic-counter
   ```

3. **Add the stack** in Compose Manager (Docker tab → Add New Stack), named
   `road-traffic-counter`, with its folder set to `/mnt/user/appdata/road-traffic-counter`.
   Compose Manager saves the stack as `compose.yaml` + `.env` in that folder.
   - **Edit Stack → Compose File:** paste the whole of
     [`docker-compose.yml`](../deploy/docker-compose.yml), replacing the blank `services:`.
   - **Edit Stack → Env File:** paste a `.env` made from
     [`.env.example`](../deploy/.env.example). Don't mix the two up: env lines in the
     compose file fail with "top-level object must be a mapping".

   Set at least:
   - `RTSP_URL` — Protect → Drive → Settings → Advanced → RTSP, **Medium**, pasted as
     shown (`rtsps://…:7441/…?enableSrtp`; the app switches it to plain RTSP itself)
   - `NVIDIA_GPU` — the UUID of the GPU to use (`nvidia-smi -L`)
   - `TC_IP` / `TC_MAC` — a free static IP, and a fixed MAC per the server scheme
     `02:<server>:<GPU count>:<first 3 letters of the container name, ASCII hex>`
     (the real value lives only in `.env`)
4. **Compose Up.** The first pull is several GB (PyTorch + CUDA).
5. **Check** `http://<TC_IP>:8080/health`. `counter`, `camera`, `gpu`, `model` and
   `data_dir` should all say `ok`, and `gpu` should name the card you chose. Then open
   `http://<TC_IP>:8080/` for the live page (the road outlined in red) and check the
   footer shows the commit.

The compose file stops with a named error if `RTSP_URL`, `NVIDIA_GPU`, `TC_IP` or
`TC_MAC` is missing.

## Updating

Push to `main` (CI publishes `:latest`), then Compose Manager → **Update Stack**. The footer
shows which commit is running. To pin a release, set `IMAGE_TAG=0.1.0` in `.env`.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Pull fails: `denied` / `unauthorized` | GHCR package still private | Make it public (step 1) |
| `counter: no stream` | Wrong `RTSP_URL`, or RTSP not enabled on the camera | Re-copy it from Protect (Medium) |
| `gpu` blank / CPU in `/health` | `NVIDIA_GPU` wrong, or the Nvidia Driver plugin missing | Check the UUID with `nvidia-smi -L` |
| `unable to open database file` | Data folder owned by root | `chown -R 99:100` the folder |
| Compose error about `mac_address` | Compose plugin older than 2.27 | Update the Compose Manager plugin |
| Counts look wrong after the camera moved | Counting area no longer on the road | Redraw `TC_CROP` / `TC_ROAD` (see CLAUDE.md) |
