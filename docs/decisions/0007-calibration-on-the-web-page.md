# 0007 — Calibrate from the web page, not .env

- **Status:** Accepted
- **Date:** 2026-12-20

## Context

Speeds need a perspective calibration: four points on the road surface picked on a
camera frame, with distances measured on site. The road outline (kerb alignment) was set
in `.env` (`TC_ROAD`, `TC_CROP`) by reading pixel positions off a saved frame and
redeploying. If the camera is moved or knocked, both need redoing, and that should not
need a redeploy or a pixel-measuring session.

## Decision

A **Calibrate** page shows the camera's latest whole picture (held in memory, never
saved) with draggable handles: the road outline's corners onto the kerbs, and points
A, B (near side) and C, D (far kerb) with boxes for the measured distances A–B, C–D,
A–C, B–D and, optionally, the diagonal A–D. Yellow lines every metre along the road
show whether the perspective is right before saving. Saved values go in the database's
`settings` table and take effect straight away; the counter rebuilds its tracker without
a restart. `TC_ROAD` / `TC_CROP` remain the defaults until an outline is saved on the
page; the detection area grows to take in an outline drawn outside it.

The night band (how far above the road headlights are looked for) is learned instead of
set: 0.7 × the median daytime car box height at each point along the road, after 20
vehicles. `TC_NIGHT_UP` applies until then. Saving a new outline restarts the learning,
since a moved camera changes car sizes.

## Consequences

- Re-calibrating after a camera move is a few minutes on the page plus a tape measure.
- The server's `.env` no longer fully describes the counter: the outline and calibration
  live in `counts.db`. Backing up `/data` backs them up too.
- The page serves the whole camera picture on the LAN, like the Live page's crop.
