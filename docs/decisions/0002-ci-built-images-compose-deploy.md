# 0002 — CI-built images, Compose deploy

- **Status:** Accepted
- **Date:** 2026-12-18

## Context

The owner's other server apps (e.g. klipper-cam-recorder) are built by GitHub Actions,
published to GHCR, and deployed by the owner with Compose Manager.

## Decision

Same here: push to `main` tests, smoke-tests and publishes `:latest` and `:sha-…`; `v*`
tags publish versions. The server holds only `docker-compose.yml` and `.env`.

## Consequences

- No source on the server; updates are "Update Stack".
- A local edit isn't deployable until pushed.
- The smoke test runs without a camera or GPU, so it checks the web app and the baked-in
  model, not detection.
