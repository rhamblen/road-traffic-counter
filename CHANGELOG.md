# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). Phases map to minor versions (Phase 1 → 0.1.0).

## [Unreleased]

### Fixed

- Car length and speed are measured on the car's near-side wheel line, following the road
  (ADR 0008). Both ends of the box used to be taken at the height of its bottom edge,
  which cuts across the road where it slopes in the picture: lengths read about 40 %
  short and speeds about 11 % low. Recalculate to update stored vehicles.
- Speed page: every percentage counts timed vehicles only (a vehicle without a speed
  can't be put in a band). The share bar now shows "not measured" as its own grey part,
  with the band percentages of timed vehicles in it and in the line below; tooltips give
  each band's share of the timed vehicles, and the table adds "Over the limit (% of
  timed)".

### Added

- Speed page: "The day, car by car" graph at the top. One dot per timed vehicle at the
  time it passed and its speed, coloured red slowing, green steady, blue speeding up and
  grey unclear (vehicles with no label, at night or from before tracks were kept, as grey rings). Labelled cars get a thin line from their
  speed coming into view to their speed leaving it. Likely Linkway cars are ringed amber and
  parked-car spells shaded, with the hourly average as a white line and the 30 mph limit
  dashed. It has the same direction, day/night and road filters as the other charts, and
  each key toggles its dots. `/api/speed/day` adds `cars` and `blocked_spans`.

- **Slowing, speeding up, the Linkway and parked cars** (ADR 0010). By day each vehicle
  gets its change of speed across the view (a curve through its wheel-line positions) and a
  label: slowing, steady, speeding up or unclear, only where the change is clear. A
  `linkway` guess for the clear cases: "into Linkway" (to Reading Road, slowing, leaving at
  15 mph or less) or "from Linkway" (to Basingbourne Park, entering at 15 mph or less and
  speeding up). Everything stays "unclear" until a steady drive-past has been picked for
  that direction on the Calibrate page (new card listing the latest vehicles); its reading
  is taken off every car going that way, so a perspective error doesn't pass for braking.
  Parked cars on the road are now noticed: each daytime vehicle records whether one was
  there as it passed (`parked`), and spells are stored (`blocked` table). Speed page: Road
  filter (any / clear / parked car), motion and Linkway counts, and the blocked spells.
  Vehicles CSV: `parked_car, motion, change_mph_s, entry_mph, exit_mph, linkway,
  change_raw, change_se`. `PUT /api/calibration/steady` (`add` / `remove` / `clear`);
  `/api/speed/day|week?road=any|clear|parked`.
- **Night speeds** from headlights (ADR 0009): each light's centre is followed at every
  frame, dropped to the car's wheel line by the car height learned by day, and fitted as
  by day; the light tracks are stored, so night speeds recalculate too. A night
  correction (%) on the Calibrate page; a dusk and dawn check on the Validation tab
  compares night and daylight speeds either side of each switch and suggests it. Speed
  page: Day and night / Daylight / Night filter. Night now processes every frame.
- **Wheelbase** for each car by day (`wheelbase_m`, and the wheel contact points): YOLOE
  prompt-free finds the near-side wheels on the car's clearest picture. The size check
  and the Validation tab now compare the middle wheelbase with a typical 2.7 m; length is
  shown alongside. The wheel model is baked into the image.

- **Phase 4 — daytime speed bands** (ADR 0006, 0007).
  - Each counted vehicle gets a record (`vehicles` table): time, direction, day/night,
    speed, why there's no speed (`night`, `uncalibrated`, `short`, `noisy`) and the gap
    since the previous vehicle the same way. No pictures or plates.
  - Speed (`app/speed.py`): the wheels' positions mapped to metres on the road by a
    perspective correction from four measured points, and a straight line fitted against
    the stream's own frame times (frames arrive in bursts, so read times are no good).
    Boxes touching the side of the area are skipped. A ± % correction is applied for
    drive-past results.
  - By day YOLO now runs on every frame (30 fps, was 15): a car is in view for only about
    a second. Night stays at 15 fps.
  - **Speed** page: daily (by hour) and weekly (by day) stacked charts of the bands Under
    28 · On the limit 28–33 · Over 33–40 · Excessive over 40 · Not measured, both ways or
    either direction, with each band's share, the average and 85th-percentile speed, and
    a table view. Per-vehicle CSV download (`/download/vehicles.csv`).
  - **Calibrate** page: the camera's latest picture with the road outline's corners to
    drag onto the kerbs (double-click to add or remove a corner), and points A–D to drag
    onto the measured spots, with metre lines across the road to check the perspective
    before saving. Saved in the database and applied at once without a restart;
    `TC_ROAD` / `TC_CROP` are the defaults until an outline is saved there.
  - The night headlight band is learned from daytime car sizes: 0.7 × the median box
    height at each point along the road, once 20 vehicles have been seen (`TC_NIGHT_UP`
    until then). A new road outline restarts the learning.
  - Without the diagonal A–D, the calibration takes the two kerbs as parallel and uses
    C–D, so far-kerb points can be spread wider than the near ones. (At first C and D
    were forced straight across from A and B, which ignored C–D and read far-lane cars
    at about half speed.)
  - Each vehicle's row also keeps its box width (px), its rough length (m) and its track
    (box left/right/bottom and time at each frame, no picture). The Calibrate page compares
    the middle length of recent vehicles with a typical car (4.3 m) and suggests a
    correction, and **Recalculate** works out every stored track's speed and length again
    with the saved calibration. Existing databases get the new columns on start.
    A tick box by **Save calibration** recalculates them in the same step, so a new
    correction applies to past vehicles as well as new ones.
  - Each vehicle's row records its type as the detector saw it most often (`kind`: car,
    bus or van/lorry; in the CSV too).
  - **Validation** tab: the average measured car length overall and by direction (cars
    only: vans, lorries and buses left out, and counted), with the middle value, the usual
    range, the average box width in px and how far it is from a typical car; a histogram
    of car lengths by direction against the typical 4.3 m; and the latest vehicles. Today,
    last 7 days, last 30 days, all time, or **since calibration**. The Calibrate page's
    size check uses cars only.
  - The car-size check starts again when new speed points are saved (lengths measured with
    the old values no longer compare), unless the stored vehicles are recalculated in the
    same step; **Reset the check** starts it again by hand. Validation's "Since
    calibration" uses the same start.
  - Live page: the last vehicle's speed in the status line; `/api/status` says whether
    speed is calibrated and whether frame times come from the stream.
- **Phase 1 — counter and live page.**
  - Reads the Drive camera's UniFi Protect stream (the `rtsps://…:7441` URL as copied from
    Protect is switched to plain RTSP on 7447, which OpenCV can read).
  - YOLO11m on the GPU over the top-left of the picture, counting only cars, vans/lorries
    and buses (COCO classes 2, 7, 5). People, pets and bikes are never counted.
  - Tracking (`app/tracking.py`): a vehicle counts once, when its track ends, if its wheels
    touched the road polygon, it was seen in ≥ 3 frames and it moved ≥ 60 px. Parked cars
    and cars on the drive or pavement are left out. Direction comes from the box edges'
    movement, ignoring an edge cut off at the side of the area.
  - **Parked vehicles are never counted:** a vehicle that stands still (wheels within
    12 px) for 10 s is marked parked and left out, even if it later drives off. Its spot
    is remembered for 2 minutes, so the same car picked up again under a new track (after
    traffic passes in front of it) is parked from the start. The live view shows parked
    vehicles in grey, labelled "parked".
  - **Night counting by headlights** (`app/night.py`, ADR 0005). When the camera's picture
    is black and white (infrared) for 10 s, YOLO is switched off and the counter follows
    headlights instead: bright, moving lights in the road box plus a band 50 px above it
    (`TC_NIGHT_UP`), where headlights sit. A light that moves ≥ 60 px across is a vehicle;
    a car's headlights and their reflections on a wet road, moving together, count once.
    Colour back for 10 s switches to YOLO again. On a wet evening's 4-minute recording,
    YOLO counted 3 of 12 vehicles; the headlight counter gets all 12. The live view draws
    the raised outline and circles the lights in yellow, with "night" in the corner; the
    status line and `/health` say `day` or `night`.
  - The page asks for its script and styles by build (`?v=<commit>`), so a browser no
    longer keeps showing an old version after an update (the Stats lines were missing
    until a hard refresh).
  - Live page: a key under the picture for the red road outline, green tracked vehicles
    and grey parked vehicles, saying what makes a vehicle count.
  - Hourly table in SQLite (`/data/counts.db`): `period` (`yymmdd-hhmm-hhmm`),
    `to_reading_road`, `to_basingbourne_park`, `total`. Quiet hours get a row of zeros.
  - Live page: this hour's three counts and today's total, the counting area with the
    road outlined and vehicles boxed, today's table by hour, and CSV download by date range.
  - `GET /api/status`, `GET /api/hours`, `GET /download.csv`, `GET /live.mjpg`,
    `GET /live.jpg`. Page script in `static/app.js`.

- **Phase 2 — Stats page.**
  - New **Stats** tab with three bar charts, each switchable between Total (default), To
    Reading Road and To Basingbourne Park, with previous / next / current and a date
    picker: **daily** by hour, **weekly** Monday to Sunday in 6-hour blocks, **monthly**
    by day.
  - `GET /api/stats/day?date=YYYY-MM-DD`, `GET /api/stats/week?date=YYYY-MM-DD`,
    `GET /api/stats/month?month=YYYY-MM` (`app/stats.py`). Periods the counter wasn't
    running are gaps (`null`), not zeros.
  - Charts are plain SVG (no chart library): whole-number axis, a hover tooltip per bar,
    keyboard focus, and a table view under each chart.
  - With **Total** selected, a line per direction is drawn over the bars — red for Reading
    Road, green for Basingbourne Park — with a key, and the tooltip lists all three counts.
    Choosing one direction shows its bars in the same colour.
  - The monthly chart shades **weekends and bank holidays** in a lighter version of the
    bar colour, with both shades in the key and the holiday's name in the tooltip.
    England's bank holidays come from the `holidays` package (offline; one-off holidays
    arrive with package updates, so with a rebuild).
  - The weekly chart marks **midnight** (solid line between days) and **midday** (dotted
    line within each day), with both in the key.

### Changed

- Road outline redrawn to follow the near kerb, checked by eye on a gridded frame: corners
  (100,158) (395,70) (400,128) (100,230). The night outline follows it.

### Phase 0

- Phase 0 skeleton: FastAPI app with `/health` (reports the counter, camera stream, GPU,
  model and data folder separately, plus version and build) and a Live page, with the
  running version and commit in the footer.
- Docker image (Python 3.13, PyTorch with CUDA 12.8, the YOLO11m model baked in, runs as
  99:100) and a GitHub Actions workflow that tests, smoke-tests the image and publishes it
  to GHCR.
- `deploy/docker-compose.yml` and `.env.example` for Unraid Compose Manager on br0 with a
  static IP and a MAC per the `02:<server>:<GPUs>:<name>` scheme, the nvidia runtime and
  one GPU chosen by UUID.
- Docs: project plan, architecture, deployment, ai-context, inventory and ADRs 0001–0004.
