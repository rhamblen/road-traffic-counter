# 0010 — Slowing and speeding up, a Linkway guess, and parked cars

- **Status:** Accepted
- **Date:** 2026-12-20

## Context

The user expects cars heading to Reading Road to brake for the Linkway (less than 50 m
beyond the drive): either for cars turning out of it, or because they are about to turn
into it. They also expect cars heading to Basingbourne Park to speed up after turning in
from it. Brake lights can't be seen reliably, but each car's track is stored. A first look
at a day's tracks showed:

- a car is seen for only about 0.6 s over about 6 m, so one car's change of speed is good
  to about ±3–4 mph/s;
- raw figures were implausible (median −9.9 mph/s towards Reading Road, −3.6 towards
  Basingbourne Park). The speed points cover only the middle of the tracked stretch, and any
  perspective error makes cars driving away look as if they slow down and cars coming
  closer as if they speed up: exactly the difference between directions the user is
  looking for.

The user also pointed out that guests sometimes park on the road, which makes it single
file and slows everyone either side, nothing to do with the Linkway.

## Decision

- **Change of speed** (`speed.fit_curve`): a curve (position = a + bt + ct²) through the same
  wheel-line positions as the speed, giving the change in mph/s (+ speeding up), its standard
  error, and the speed halfway. Stored as `change_raw`, `change_se`.
- **Steady drive-pasts** correct it per direction: on the Calibrate page the user picks
  their own drive-past at a steady speed with the road clear (setting `steady_cars`, vehicle
  ids by direction, several averaged). What they show is taken off every car going that way
  (`change_mph_s`, `entry_mph`, `exit_mph`). They are kept as vehicles, not figures, so a new
  calibration re-measures them. Picking one recalculates every stored vehicle.
- **Label** (`speed.classify`): *slowing* if the change is −2 mph/s or more and clearly below
  zero (two standard errors); *speeding up* likewise; *steady* if under 2 mph/s and measured
  to ±1; otherwise *unclear*. Until a direction has a drive-past, its cars are all *unclear*.
  2 mph/s is beyond lifting off the accelerator (about 1 mph/s).
- **Linkway guess** (`speed.linkway`), clear cases only: to Reading Road, slowing and leaving
  the view at ≤ 15 mph → "into Linkway"; to Basingbourne Park, coming into view at ≤ 15 mph
  and speeding up → "from Linkway". Never when a parked car was on the road.
- **Parked cars**: the tracker already marks a car standing still for 10 s as parked.
  `Tracker.parked_on_road` says whether one seen in the last 5 s has its wheels in the road
  outline; `BlockWatch` turns that into spells (from 10 s before it was seen parked, to the
  last sighting once 30 s pass with none), stored in table `blocked`. Each daytime vehicle
  gets `parked` 1/0 (NULL at night and before this version).
- Speed page: a Road filter (any / clear / parked car), the motion and Linkway counts, and
  the day's or week's blocked spells. The vehicles CSV gains the new columns.

## Consequences

- Nothing is labelled until the user's drive-pasts are picked; afterwards most single cars
  will still be *unclear*, and the useful figures are the shares over many cars.
- The Linkway column is a guess from speeds alone: the camera doesn't see the Linkway.
- Vehicles from before this version have no `parked` value, so "Road clear" leaves them out.
- A parked car seen only after a passing car was finished isn't noticed for that car.
- Vehicles stored before tracks were kept get no change of speed.
