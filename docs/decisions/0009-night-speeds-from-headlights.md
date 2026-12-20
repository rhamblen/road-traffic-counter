# 0009 — Night speeds from headlights

- **Status:** Accepted
- **Date:** 2026-12-20

## Context

At night the camera is in infrared and a passing car is little more than its lights, so
the vehicle detector can't see it; night vehicles were counted by their lights (ADR 0005)
but had no speed. A stand-alone test showed the lights' centres can be followed cleanly,
15–25 positions per light across the view, and that one car's two lights give speeds
within about 10 % of each other. Used as they are, the centres read about 30 % fast:
they sit well above the road, where each pixel covers more road than at wheel level.

## Decision

- The night tracker keeps each light's centre (time, x, y) at every frame, and every
  frame is processed at night (the GPU detector isn't used then).
- Each light's centre is dropped onto the car's wheel line before it is turned into
  metres along the road: a headlight sits about `speed.LIGHT_SHARE` (0.43) of the car's
  height up, and the car's height there is learned by day (the night band). The fit is
  the daytime one; the vehicle's speed is the average of its lights that give one.
- The light tracks are stored with the vehicle (`track` = `{"t0", "n": [...]}`), so night
  speeds are recalculated with the rest.
- A **night correction** (%), on top of the speed calibration, is set on the Calibrate
  page. The Validation tab compares, either side of each dusk and dawn switch (45 min),
  the middle daylight speed with the middle night speed — traffic is much the same just
  before and after — and suggests the night correction from at least two switches.
- Vehicles keep `mode` day or night; the Speed page can show either alone.

## Consequences

- Night speeds are rougher than daytime ones (about ±10–15 % before the dusk/dawn check
  settles the correction): fine for bands and for "how many over 40", less so for one car.
- Wet roads add reflections that move with the car; they are grouped with it, and
  dropping them to the wheel line puts them below the road, so a wet night may read a
  little differently. The dusk and dawn check shows if it does.
- Night vehicles from before this change have no light track and stay unmeasured.
