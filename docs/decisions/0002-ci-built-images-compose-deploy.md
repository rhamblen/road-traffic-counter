# 0002 — Build images in CI; the server holds only compose + .env

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

The owner's other server projects (e.g. klipper-cam-recorder, ADR 0002 there) settled on
images built by GitHub Actions and published to GHCR, with Unraid's Compose Manager
pulling them. Copying source onto the server, or building there, makes the running build
impossible to identify and leaves stray copies behind.

## Decision

- Push to `main` → tests → image smoke test → publish `:latest` and `:sha-<short>`.
  A `v*` tag also publishes `:X.Y.Z` and `:X.Y`.
- The server keeps only `docker-compose.yml` and `.env`, in one folder with the database:
  `/mnt/user/appdata/road-traffic-counter/`.
- The owner edits those files and runs Compose Up / Update Stack. The AI assistant says
  exactly what to change but doesn't deploy.
- The web page footer shows the version and commit.

## Consequences

- A local edit isn't deployable until it's pushed.
- A failing test suite never becomes the deployed image.
- The GHCR package must be public (or the server logged in to GHCR).
- amd64 only: the server is amd64, and nothing else runs the image.
- The smoke test runs without a camera or GPU, so it checks the web app, the data folder
  and the baked-in model, not detection.
