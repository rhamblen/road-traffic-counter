"""What the counter looks at, from the settings saved on the Calibrate page.

The road outline (kerb alignment) and the speed calibration are set on the web page and
saved in the database, so a moved camera is re-calibrated there with no redeploy. Until
the outline is set there, TC_ROAD / TC_CROP from .env apply (ADR 0007).

Pure logic: no camera, model or OpenCV.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import Settings
from .night import HeadlightBand
from .speed import Calibration, fit_curve, unpack_track, wheel_line_positions

FRAME_W, FRAME_H = 1280, 720
ROAD_KEY, SPEED_KEY, BAND_KEY = "road", "speed_calibration", "night_band"
# When the car-size check (and the Validation tab's "since calibration") starts counting:
# set on saving new speed points (unless stored vehicles are recalculated) and by Reset
SIZE_SINCE_KEY = "size_check_since"
# Drive-pasts at a steady speed picked on the Calibrate page: {direction: [vehicle ids]}.
# Kept as vehicles, not figures, so a new calibration re-measures them too (ADR 0010).
STEADY_KEY = "steady_cars"
DIRECTIONS = ("to_reading_road", "to_basingbourne_park")
# Detection area round a road outline set on the page: room for car bodies above the
# wheels and for a whole car beyond each end, so its direction and speed can be read
PAD_X, PAD_UP, PAD_DOWN = 60, 160, 20


def check_road(points) -> list[tuple[int, int]]:
    """A road outline from the page: 3 to 12 corners inside the frame."""
    try:
        road = [(int(round(float(x))), int(round(float(y)))) for x, y in points]
    except (TypeError, ValueError):
        raise ValueError("the road outline must be a list of [x, y] points") from None
    if not 3 <= len(road) <= 12:
        raise ValueError("the road outline needs 3 to 12 corners")
    if any(not (0 <= x < FRAME_W and 0 <= y < FRAME_H) for x, y in road):
        raise ValueError(f"every corner must be inside the {FRAME_W}x{FRAME_H} picture")
    area = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(road, road[1:] + road[:1])) / 2
    if abs(area) < 200:
        raise ValueError("the road outline is too small")
    return road


def crop_for(road: list[tuple[int, int]], base: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """The .env detection area, grown if needed to take in the road plus room round it."""
    xs, ys = [x for x, _ in road], [y for _, y in road]
    x0 = max(0, min(base[0], min(xs) - PAD_X))
    y0 = max(0, min(base[1], min(ys) - PAD_UP))
    x1 = min(FRAME_W, max(base[2], max(xs) + PAD_X))
    y1 = min(FRAME_H, max(base[3], max(ys) + PAD_DOWN))
    return (x0, y0, x1, y1)


@dataclass
class Layout:
    road: list[tuple[int, int]]
    road_source: str                       # "page" or ".env"
    crop: tuple[int, int, int, int]
    calibration: Calibration | None
    calibration_raw: dict | None
    calibration_error: str | None
    band: HeadlightBand
    night_ups: list[int]                   # night band height at each road corner (px)
    steady: dict | None = None             # direction -> mph/s a steady car showed, or None
    steady_cars: dict | None = None        # direction -> [{"id", "change"}] picked drive-pasts


def steady_from(cal: Calibration | None, store) -> tuple[dict, dict]:
    """What the picked steady drive-pasts show with this calibration: for each direction the
    average change of speed (mph/s) and each car's own figure."""
    picked = store.get_setting(STEADY_KEY) or {}
    steady = {d: None for d in DIRECTIONS}
    cars = {d: [] for d in DIRECTIONS}
    if cal is None:
        return steady, cars
    for vid, direction, track in store.day_tracks([i for d in DIRECTIONS for i in picked.get(d, [])]):
        f = fit_curve(wheel_line_positions(cal, unpack_track(track)), cal.correction)
        if f is not None and direction in cars and vid in picked.get(direction, []):
            cars[direction].append({"id": vid, "change": round(f["change"], 2), "se": round(f["se"], 2)})
    for d in DIRECTIONS:
        if cars[d]:
            steady[d] = sum(c["change"] for c in cars[d]) / len(cars[d])
    return steady, cars


def load(settings: Settings, store) -> Layout:
    saved_road = store.get_setting(ROAD_KEY)
    road, source = list(settings.road), ".env"
    if saved_road:
        try:
            road, source = check_road(saved_road), "page"
        except ValueError:
            pass
    crop = crop_for(road, settings.crop) if source == "page" else settings.crop
    raw = store.get_setting(SPEED_KEY)
    cal, err = None, None
    if raw:
        try:
            cal = Calibration.from_dict(raw)
        except (ValueError, KeyError, TypeError) as e:
            err = str(e)
    band = HeadlightBand(store.get_setting(BAND_KEY))
    steady, cars = steady_from(cal, store)
    return Layout(road, source, crop, cal, raw, err, band, band.ups(road, settings.night_up), steady, cars)
