"""Data for the Validation page: how big the counter measures cars to be.

The main check is the wheelbase: the distance along the road between where a car's front
and back wheels touch it (wheels.py), a true ground distance. Over many cars its middle
value should be close to a typical car's (speed.TYPICAL_WHEELBASE_M); if it isn't, the
calibration, and so every speed, is off by the same share. Each car's length (from its
box, measured along the road) is shown too: rougher, since it includes bumpers and body
above the road, but available for every timed car. Splitting by direction shows whether
one lane (nearer or further from the camera) is measured differently from the other.

Only vehicles the detector called a car are used: vans, lorries and buses would pull the
average up. Vehicles from before the type was recorded have none and are left out.
"""

from __future__ import annotations

import math
import statistics
from datetime import date, datetime, timedelta

from .speed import REFERENCE_CAR_M, TYPICAL_WHEELBASE_M
from .store import LEFT, RIGHT, Store

PERIODS = {"since": None, "today": 1, "7d": 7, "30d": 30, "all": None}
BIN_M = 0.1          # histogram bar width (m)
BIN_MIN, BIN_MAX = 1.8, 3.6   # wheelbases outside go in the first or last bar
RECENT = 40          # vehicles listed


def _pct(values: list[float], p: float) -> float:
    v = sorted(values)
    return v[max(0, math.ceil(p * len(v)) - 1)]


def _stats(values: list[float], reference: float) -> dict:
    if not values:
        return {"count": 0}
    median = statistics.median(values)
    return {
        "count": len(values),
        "mean_m": round(sum(values) / len(values), 2),
        "median_m": round(median, 2),
        "p10_m": round(_pct(values, 0.1), 2),
        "p90_m": round(_pct(values, 0.9), 2),
        # how far the median is from a typical car: + means measured too short
        "off_pct": round((reference / median - 1) * 100, 1),
    }


def _summary(cars: list[dict]) -> dict:
    widths = [c["px_width"] for c in cars if c["px_width"] is not None]
    return {
        "wheelbase": _stats([c["wheelbase_m"] for c in cars if c["wheelbase_m"] is not None],
                            TYPICAL_WHEELBASE_M),
        "length": _stats([c["length_m"] for c in cars if c["length_m"] is not None], REFERENCE_CAR_M),
        "mean_px": round(sum(widths) / len(widths), 1) if widths else None,
    }


def period_days(period: str, today: date | None = None) -> tuple[str | None, str | None, str]:
    """(first yymmdd, last yymmdd, label) for a period name."""
    if period not in PERIODS:
        raise ValueError(period)
    today = today or date.today()
    n = PERIODS[period]
    if period == "since":
        return None, None, "Since the calibration"
    if n is None:
        return None, None, "All time"
    first = today - timedelta(days=n - 1)
    label = "Today" if n == 1 else f"Last {n} days"
    return f"{first:%y%m%d}", f"{today:%y%m%d}", label


def build(store: Store, period: str = "7d", today: date | None = None, since: float | None = None) -> dict:
    """since: when the size check started (epoch s), for the "since" period."""
    first, last, label = period_days(period, today)
    measured = [r for r in store.vehicles(first, last)
                if r["length_m"] is not None or r["wheelbase_m"] is not None]
    if period == "since" and since:
        measured = [r for r in measured if r["ts"] >= since]
        label = f"Since {datetime.fromtimestamp(since):%d %b %H:%M}"
    rows = [r for r in measured if r["kind"] == "car"]
    others = {"van/lorry": 0, "bus": 0, "no type": 0}
    for r in measured:
        if r["kind"] != "car":
            others[r["kind"] if r["kind"] in others else "no type"] += 1
    groups = {"total": rows, RIGHT: [r for r in rows if r["direction"] == RIGHT],
              LEFT: [r for r in rows if r["direction"] == LEFT]}
    nbins = round((BIN_MAX - BIN_MIN) / BIN_M)
    edges = [round(BIN_MIN + i * BIN_M, 2) for i in range(nbins + 1)]
    hist = {k: [0] * nbins for k in (RIGHT, LEFT)}
    for r in rows:
        if r["wheelbase_m"] is not None:
            i = max(0, min(nbins - 1, int((r["wheelbase_m"] - BIN_MIN) / BIN_M + 1e-9)))
            hist[r["direction"]][i] += 1
    recent = [{
        "time": datetime.fromtimestamp(r["ts"]).strftime("%d %b %H:%M:%S"),
        "direction": r["direction"],
        "kind": r["kind"],
        "px_width": r["px_width"],
        "length_m": r["length_m"],
        "wheelbase_m": r["wheelbase_m"],
        "speed_mph": r["speed_mph"],
        "quality": r["quality"],
    } for r in reversed(measured[-RECENT:])]
    return {
        "period": period,
        "label": label,
        "reference_m": TYPICAL_WHEELBASE_M,
        "reference_length_m": REFERENCE_CAR_M,
        "summary": {k: _summary(v) for k, v in groups.items()},
        "bins": edges,
        "histogram": hist,
        "left_out": others,
        "recent": recent,
    }


# ------------------------------------------------------------------ dusk and dawn check
SWITCH_WINDOW = 45 * 60   # s either side of the camera's day/night switch
SWITCH_MIN_CARS = 5       # timed vehicles needed on each side
SWITCH_DAYS = 14


def _median_speed(rows: list[dict]) -> float | None:
    v = [r["speed_mph"] for r in rows if r["speed_mph"] is not None]
    return round(statistics.median(v), 1) if len(v) >= SWITCH_MIN_CARS else None


def switches(store: Store, night_correction: float = 1.0, today: date | None = None) -> dict:
    """Night (headlight) speeds against day speeds either side of each switch.

    Around dusk and dawn the traffic is much the same just before and just after the
    camera switches between colour and infrared, so the middle speed timed by day just
    before should match the middle speed timed by lights just after (and the other way at
    dawn). If night reads consistently lower or higher, the night correction (applied on
    top of the speed calibration) should change by that share."""
    today = today or date.today()
    first = today - timedelta(days=SWITCH_DAYS - 1)
    rows = [r for r in store.vehicles(f"{first:%y%m%d}", f"{today:%y%m%d}")]
    out, ratios = [], []
    for i in range(1, len(rows)):
        a, b = rows[i - 1], rows[i]
        if a["mode"] == b["mode"]:
            continue
        at = b["ts"]
        kind = "dusk" if b["mode"] == "night" else "dawn"
        before = [r for r in rows if at - SWITCH_WINDOW <= r["ts"] < at and r["mode"] == a["mode"]]
        after = [r for r in rows if at <= r["ts"] < at + SWITCH_WINDOW and r["mode"] == b["mode"]]
        day_rows, night_rows = (before, after) if kind == "dusk" else (after, before)
        d, n = _median_speed(day_rows), _median_speed(night_rows)
        diff = round((n / d - 1) * 100, 1) if d and n else None
        if diff is not None:
            ratios.append(d / n)
        out.append({"date": datetime.fromtimestamp(at).strftime("%a %d %b"),
                    "time": datetime.fromtimestamp(at).strftime("%H:%M"), "kind": kind,
                    "day_mph": d, "day_cars": len([r for r in day_rows if r["speed_mph"] is not None]),
                    "night_mph": n, "night_cars": len([r for r in night_rows if r["speed_mph"] is not None]),
                    "night_off_pct": diff})
    suggested = None
    if len(ratios) >= 2:
        r = statistics.median(ratios)
        suggested = round(max(-30.0, min(30.0, (night_correction * r - 1) * 100)), 1)
    return {"switches": list(reversed(out)), "compared": len(ratios), "suggested_night_pct": suggested,
            "night_correction_pct": round((night_correction - 1) * 100, 1)}
