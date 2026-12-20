# 0006 — Keep one record per vehicle, with its speed

- **Status:** Accepted (narrows ADR 0004)
- **Date:** 2026-12-20

## Context

The owner wants to know how drivers on this 30 mph road split into under, on the limit
(28–33 mph, allowing for measurement error), over (33–40) and excessive (over 40), in
which direction, at what time of day, and whether a quiet road means faster driving. An
hourly count per band can't answer new questions later (a different threshold, the
85th-percentile speed, speed against how busy the road was), and past data couldn't be
re-sliced. ADR 0004 kept the hourly table only, partly so that nothing personal is stored.

## Decision

Keep a `vehicles` table, one row per counted vehicle: time, direction, day or night, the
speed (or why there is none: `night`, `uncalibrated`, `short`, `noisy`) and the gap in
seconds since the previous vehicle going the same way. Bands, shares and averages are
worked out from these rows when a page asks. Still no pictures, no number plates and no
tracks, so nothing identifies a vehicle. The hourly table is unchanged and still drives
the Live and Stats pages.

## Consequences

- Any new question about speed or direction applies to all past data.
- The gap lets free-flowing vehicles (gap over ~5 s) be told from ones held up in traffic,
  so "can't speed at rush hour" isn't mistaken for "chooses not to".
- The database grows by one short row per vehicle (tens of bytes; ~1 MB a year at
  current traffic).
- Speeds are by day only for now. Night vehicles are recorded with `quality = night` and
  no speed until headlight speeds are added and proven.
