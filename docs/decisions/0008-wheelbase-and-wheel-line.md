# 0008 — Wheelbase check and measuring on the wheel line

- **Status:** Accepted
- **Date:** 2026-12-20

## Context

The size check compared each car's length, taken from its detection box, with a typical
car (4.3 m). Cars kept reading far too short (about 2.4 m), which suggested a calibration
nearly twice too small. A test that found each car's wheels showed otherwise: the
wheelbase came out about the same as the "length", where a real car is about 1.6 times
its wheelbase. The method was wrong, not the calibration:

- The road climbs to the right in this camera's picture. Both ends of the box were mapped
  at the height of its bottom edge (the lower wheel), a line that cuts across the road
  rather than running along it, so the front of the car landed near its back.
- Speed used the box's bottom-centre for the same reason: a point below the car's real
  wheel line, nearer the camera, where each pixel covers fewer metres. On this camera that
  read speeds about 11 % low.
- Even measured properly, a box includes bumpers and bodywork above the road, and car
  lengths vary a lot (3.5–5 m), so length is a rough check.

## Decision

- **Measure on the wheel line.** The line along the road through the box's lowest point
  (the lower near-side wheel, a fifth of the way in from that end) runs under both
  near-side wheels. A car's length is the distance between where the box's left and right
  edges cross it; its position for speed is where the box's centre crosses it
  (`speed.box_length`, `speed.wheel_line_positions`).
- **Check the calibration by wheelbase.** By day, each car's clearest picture (box
  nearest the middle of the area) is kept while it is tracked; when it has passed, YOLOE
  "prompt-free" (`yoloe-11s-seg-pf.pt`, baked into the image next to the vehicle model)
  looks for wheels in it, enlarged. Two wheel-sized finds low on the car and well apart
  give the contact points (stored as `wheels`, frame px) and the wheelbase (`wheelbase_m`)
  — a true ground distance. A car without a clear pair gets none. The size check, the
  suggested correction and the Validation tab use the middle wheelbase against a typical
  2.7 m; length is shown alongside.

## Consequences

- Speeds read about 11 % higher than before for the same calibration, and lengths
  realistic (3.8–4.7 m on a live test). Stored tracks and wheel points are recalculated
  with the rest when asked.
- In tests on 30 cars both wheels were found on 17, and every pair found was right; dark
  or blurred wheels are skipped. Wheelbases are daytime only, and only for cars counted
  after this change (older cars kept no picture).
- One extra small-model detection per car (milliseconds on the GPU); the image grows by
  about 28 MB. If the wheel model is missing, wheelbases are simply not measured.
