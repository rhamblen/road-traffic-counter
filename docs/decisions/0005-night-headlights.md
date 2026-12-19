# 0005 — At night, follow headlights instead of YOLO

- **Status:** Accepted
- **Date:** 2026-12-19

## Context

After dark the Drive camera switches to infrared. Its light reaches the drive and hedge
but hardly the road, so a passing car is headlight glare, plus streaks of reflection on
a wet road, sweeping along above the road box. On a 4-minute recording on a wet evening
(street lights on), 12 vehicles passed. YOLO counted 3 at its normal confidence (0.30)
and 4 at 0.08; lowering the confidence doesn't help, because there's no car shape to
find. The counts fell to half of the evening before as soon as it got dark. After
midnight the street lights go off and only the headlights are left.

## Decision

When the picture is black and white (the colour channels differ only by a fixed tint)
for 10 s, stop running YOLO and follow lights instead (`app/night.py`): bright, new
pixels (against a 30 s background model that learns the street and house lights) in the
road polygon plus a band 50 px above it (`TC_NIGHT_UP`). Lights are followed by nearest
x; one that moves ≥ 60 px across in ≥ 4 frames is a vehicle, and light tracks moving the
same way at the same time are one vehicle (a car's headlights and their reflections).
When colour returns for 10 s, YOLO takes over again.

## Consequences

- The same recording counts 12 of 12, in the right directions.
- At night a vehicle is anything with lights: a bicycle with a bright lamp counts, a car
  with no lights doesn't, and two cars passing each other at the same moment in the same
  direction count as one. Cars, vans and buses can't be told apart at night.
- Night counting uses the CPU only; the GPU is idle at night.
- It needs checking after midnight (no street lights) and on a dry night, and the switch
  back to day each morning.
