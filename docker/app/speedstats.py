"""Chart data for the Speed page, built from the vehicle records.

Each bucket holds a count per speed band (plus "unmeasured": night, not calibrated, or a
track too short or unsteady to time), for the total and each direction, so the page can
switch without asking again. A bucket in which the counter wasn't running is None, so the
chart shows a gap.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta

from .speed import BAND_NAMES, BANDS, MOTION_NAMES, MOTIONS, band_of
from .stats import DAYS, KEYS, _hours
from .store import LEFT, RIGHT, Store

ALL_BANDS = BANDS + ["unmeasured"]
MODES = ("all", "day", "night")   # which vehicles: all, timed by day (car shapes), by night (lights)
ROADS = ("any", "clear", "parked")  # all, only with no parked car on the road, only with one


def _only(cars: list[dict], mode: str, road: str = "any") -> list[dict]:
    if mode not in MODES:
        raise ValueError(mode)
    if road not in ROADS:
        raise ValueError(road)
    cars = cars if mode == "all" else [c for c in cars if c["mode"] == mode]
    if road == "clear":   # known clear: by day since the parked-car check
        cars = [c for c in cars if c.get("parked") == 0]
    elif road == "parked":
        cars = [c for c in cars if c.get("parked") == 1]
    return cars


def _empty() -> dict:
    return {b: 0 for b in ALL_BANDS}


def _summary(cars: list[dict]) -> dict:
    """Band counts, average and 85th-percentile speed of the measured cars."""
    counts = _empty()
    speeds = []
    for c in cars:
        counts[band_of(c["speed_mph"])] += 1
        if c["speed_mph"] is not None:
            speeds.append(c["speed_mph"])
    speeds.sort()
    motion = {m: 0 for m in MOTIONS}
    linkway = {"into Linkway": 0, "from Linkway": 0}
    for c in cars:
        if c.get("motion") in motion:
            motion[c["motion"]] += 1
        if c.get("linkway") in linkway:
            linkway[c["linkway"]] += 1
    out = {"counts": counts, "measured": len(speeds), "average": None, "p85": None,
           "motion": motion, "linkway": linkway,
           "parked": sum(1 for c in cars if c.get("parked") == 1)}
    if speeds:
        out["average"] = round(sum(speeds) / len(speeds), 1)
        # Nearest-rank 85th percentile: the speed 85 % of measured drivers are at or below
        out["p85"] = speeds[max(0, math.ceil(0.85 * len(speeds)) - 1)]
    return out


def _by_key(cars: list[dict]) -> dict[str, list[dict]]:
    return {"total": cars, RIGHT: [c for c in cars if c["direction"] == RIGHT],
            LEFT: [c for c in cars if c["direction"] == LEFT]}


def _build(buckets: list[list[dict] | None], cars: list[dict]) -> tuple[dict, dict]:
    series = {k: {b: [] for b in ALL_BANDS} for k in KEYS}
    for bucket in buckets:
        groups = _by_key(bucket) if bucket is not None else None
        for k in KEYS:
            counts = None
            if groups is not None:
                counts = _empty()
                for c in groups[k]:
                    counts[band_of(c["speed_mph"])] += 1
            for b in ALL_BANDS:
                series[k][b].append(None if counts is None else counts[b])
    summary = {k: _summary(v) for k, v in _by_key(cars).items()}
    return series, summary


def _day_of(c: dict) -> date:
    return datetime.strptime(c["period"][:6], "%y%m%d").date()


def _spells(store: Store, first: date, last: date) -> list[str]:
    """When a parked car stood on the road, as "14:05–14:40" (with the day if it spans days)."""
    out = []
    for a, b in store.blocked(f"{first:%y%m%d}", f"{last:%y%m%d}"):
        fa, fb = datetime.fromtimestamp(a), datetime.fromtimestamp(b)
        fmt = "%H:%M" if first == last and fa.date() == fb.date() else "%a %H:%M"
        out.append(f"{fa:{fmt}}–{fb:{fmt}}")
    return out


def _cars(cars: list[dict], d: date) -> list[dict]:
    """Each timed vehicle of the day for the car-by-car graph: seconds since midnight, speed,
    speed into and out of the view, slowing / steady / speeding up label and Linkway guess."""
    midnight = datetime.combine(d, datetime.min.time()).timestamp()
    out = []
    for c in cars:
        if c["speed_mph"] is None:
            continue
        out.append({"t": round(c["ts"] - midnight), "mph": c["speed_mph"], "dir": c["direction"],
                    "mode": c["mode"], "motion": c.get("motion"), "linkway": c.get("linkway"),
                    "entry": c.get("entry_mph"), "exit": c.get("exit_mph"),
                    "change": c.get("change_mph_s"), "parked": c.get("parked")})
    return out


def _spans(store: Store, d: date) -> list[list[int]]:
    """Parked-car spells of the day as [start, end] seconds since midnight, clipped to the day."""
    midnight = datetime.combine(d, datetime.min.time()).timestamp()
    day_s = 86400
    return [[max(0, round(a - midnight)), min(day_s, round(b - midnight))]
            for a, b in store.blocked(f"{d:%y%m%d}", f"{d:%y%m%d}")]


def day(store: Store, d: date, calibrated: bool, mode: str = "all", road: str = "any") -> dict:
    cars = _only(store.vehicles(f"{d:%y%m%d}", f"{d:%y%m%d}"), mode, road)
    hours = _hours(store, d, d)
    buckets: list[list[dict] | None] = []
    for h in range(24):
        if (d, h) not in hours:
            buckets.append(None)
        else:
            buckets.append([c for c in cars if int(c["period"][7:9]) == h])
    series, summary = _build(buckets, cars)
    return {
        "title": f"{d:%A %d %B %Y}",
        "date": f"{d:%Y-%m-%d}",
        "prev": f"{d - timedelta(days=1):%Y-%m-%d}",
        "next": f"{d + timedelta(days=1):%Y-%m-%d}",
        "labels": [f"{h:02d}" for h in range(24)],
        "tips": [f"{h:02d}:00–{(h + 1) % 24:02d}:00" for h in range(24)],
        "bands": ALL_BANDS,
        "band_names": BAND_NAMES,
        "series": series,
        "summary": summary,
        "calibrated": calibrated,
        "mode": mode,
        "road": road,
        "motion_names": MOTION_NAMES,
        "blocked": _spells(store, d, d),
        "cars": _cars(cars, d),
        "blocked_spans": _spans(store, d),
    }


def week(store: Store, d: date, calibrated: bool, mode: str = "all", road: str = "any") -> dict:
    monday = d - timedelta(days=d.weekday())
    sunday = monday + timedelta(days=6)
    cars = _only(store.vehicles(f"{monday:%y%m%d}", f"{sunday:%y%m%d}"), mode, road)
    hours = _hours(store, monday, sunday)
    buckets: list[list[dict] | None] = []
    tips = []
    for i in range(7):
        day_ = monday + timedelta(days=i)
        ran = any((day_, h) in hours for h in range(24))
        buckets.append([c for c in cars if _day_of(c) == day_] if ran else None)
        tips.append(f"{DAYS[i]} {day_:%d %B}")
    series, summary = _build(buckets, cars)
    return {
        "title": f"Week of Monday {monday:%d %B %Y}",
        "date": f"{monday:%Y-%m-%d}",
        "prev": f"{monday - timedelta(days=7):%Y-%m-%d}",
        "next": f"{monday + timedelta(days=7):%Y-%m-%d}",
        "labels": list(DAYS),
        "tips": tips,
        "bands": ALL_BANDS,
        "band_names": BAND_NAMES,
        "series": series,
        "summary": summary,
        "calibrated": calibrated,
        "mode": mode,
        "road": road,
        "motion_names": MOTION_NAMES,
        "blocked": _spells(store, monday, sunday),
    }
